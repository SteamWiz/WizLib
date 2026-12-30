# The command line interface of a WizLib app. Parsers are rendered from the
# declared inputs of the commands and handlers (wizlib/inputs.py), following
# the CLI column of the rendering table in docs/design/app-protocol.md,
# section 5:
#
#     str, int, float  type= as needed (none for str)
#     bool             action='store_true'
#     list[T]          nargs='*' (positional) or action='append' (option)
#     rest=True        nargs=REMAINDER: the rest of the command line, as is
#                      (see wizlib/parser.py for '--' and the usage line)
#     choices=         choices= (a list; callable choices are left out)
#     default=         default=
#     help=            help=
#     required=True    positional nargs=None/'+', or required=True; but a
#                      required input with a label is optional ('?'/'*'),
#                      so a person can be asked for it later
#     group=           a mutually exclusive group
#
# A command's docstring is its description in `<app> <command> --help`, and
# its first paragraph is its summary in `<app> --help`. A command with
# confirms = True also gets --yes/-y.
#
# run() calls WizApp.perform(). If the command needs more and a person is at
# the terminal (stdin is a terminal), ask() asks for each issue through the
# app's UI, and the same command prepares again, in the same run; without a
# terminal, the issues go to stderr and the exit status is 2. Only the CLI
# calls the UI's get_text() and get_option(); commands only call send().

from argparse import ArgumentError
from argparse import REMAINDER
import inspect
import os
import shlex
import sys
import typing

from wizlib.app import AppCancellation
from wizlib.command import CommandCancellation
from wizlib.inputs import inputs
from wizlib.outcome import Cancelled
from wizlib.outcome import Failed
from wizlib.outcome import Needs
from wizlib.parser import RestAction
from wizlib.parser import WizParser
from wizlib.ui import Choice
from wizlib.ui import Chooser
from wizlib.ui import Emphasis
import wizlib.io


RED = '\033[91m'
RESET = '\033[0m'

TRUE_WORDS = {'true', 'yes', 'y', '1', 'on'}
FALSE_WORDS = {'false', 'no', 'n', '0', 'off'}

# Where the parsed --yes goes (an input can't have this attribute)
YES = '_yes'


def main(app_cls):  # pragma: nocover
    """Run the app with the process's arguments; call from __main__"""
    start(app_cls, *sys.argv[1:], debug=os.getenv('DEBUG'))


def start(app_cls, *args, debug=False):
    """Parse the arguments, create the app and run the command. With no
    command (app-level options at most), serve the app protocol on stdin and
    stdout until EOF instead (protocol mode, wizlib/protocol.py), and exit 0,
    or 1 if the app can't start. Exits 2 if the arguments are wrong (an
    unknown command, arguments left over, a bad value; one line to stderr,
    even with debug, and the command doesn't run) or if the command needs
    more; and 1 on an error (unless debug, which raises the original
    exception)."""
    status = 0
    try:
        initialize(app_cls)
        try:
            ns = app_cls.parser.parse_args(args)
        except ArgumentError as error:
            ns, status = None, usage_error(app_cls.parser, error)
        if ns is None:
            pass  # The command doesn't run
        elif ns.command is None and not hasattr(ns, 'help'):
            from wizlib import protocol
            status = protocol.main(app_cls, vars(ns))
        else:
            app = app_cls(**vars(ns))
            status = run(app, vars(ns))
    except (AppCancellation, Cancelled) as cancellation:
        if str(cancellation):
            print(str(cancellation), file=sys.stderr)
    except BaseException as error:
        if isinstance(error, Failed) and error.__cause__:
            error = error.__cause__
        if debug:
            raise error
        else:
            name = type(error).__name__
            print(f"\n{RED}{name}{': ' if str(error) else ''}" +
                  f"{error}{RESET}", file=sys.stderr)
            sys.exit(1)
    if status:
        sys.exit(status)


def usage_error(parser, error):
    """The arguments don't parse (such as an unknown command or arguments
    left over): print one line to stderr, in argparse's style, and return
    2. A usage error, not a bug, so no traceback."""
    message = ' '.join(str(error).split())
    print(f"{parser.prog}: error: {message}", file=sys.stderr)
    return 2


def no_command(parser):
    """No command was given to run(): print the usage to stderr and return
    2. (start() serves the app protocol when no command is given.)"""
    print(parser.format_usage(), end='', file=sys.stderr)
    print(f"{parser.prog}: a command is required; see {parser.prog} --help",
          file=sys.stderr)
    return 2


def run(app, vals):
    """Perform the command in parsed values (from the app's parser) with
    app.perform(), and print the outcome: for Ok, the result to stdout and
    the status to stderr. For Needs, with a person at the terminal, ask for
    the issues and carry on (see ask()); without one, print the issues to
    stderr. Returns the exit status: 0, or 2 for Needs or no command. Errors
    are raised."""
    vals = dict(vals)
    if 'help' in vals:
        print(vals['help'], end='')
        return 0
    cname = vals.pop('command', None)
    if not cname:
        return no_command(app.parser)
    ccls = command_class(app.base, cname)
    if not ccls:
        raise Exception(f"Unknown command {cname}")
    yes = bool(vals.pop(YES, False))
    fulfil = (lambda issues: ask(app, ccls, issues)) \
        if wizlib.io.isatty() else None
    outcome = app.perform(ccls.name, command_inputs(ccls, vals),
                          confirm=yes, cli=True, fulfil=fulfil)
    if isinstance(outcome, Needs):
        for issue in outcome.issues:
            print(issue_text(issue), file=sys.stderr)
        return 2
    if outcome.result:
        print(outcome.result, end='')
        if sys.stdout.isatty():  # pragma: nocover
            print()
    if outcome.status:
        print(outcome.status, file=sys.stderr)
    return 0


def ask(app, ccls, issues):
    """Ask the person at the terminal for the issues of a Needs outcome,
    through app.ui; the fulfil function of WizApp.perform(). Inputs that are
    missing or invalid come first, with get_text() (an invalid one shows
    what's wrong first). Once there are none, each confirmation shows its
    preview and asks with get_option(); 'no' cancels the command. Returns
    (inputs, confirmed), or None if an issue isn't about a declared input
    and can't be asked for."""
    declared = {i.name: i for i in inputs(ccls).values()}
    asked = [i for i in issues if i['problem'] != 'confirm']
    if any(i['input'] not in declared for i in asked):
        return None
    if asked:
        answers = {}
        for issue in asked:
            input = declared[issue['input']]
            if input.name in answers:
                continue
            if issue['problem'] == 'invalid':
                app.ui.send(issue['message'], Emphasis.ERROR)
                label = input.label or input.name
            else:
                label = issue['message']
            choices = [str(c) for c in issue.get('choices') or []]
            default = issue.get('default')
            text = app.ui.get_text(f"{label}: ", choices,
                                   '' if default is None else str(default))
            if text:
                answers[input.name] = convert(input, text)
        return answers, False
    for issue in issues:
        if issue.get('preview'):
            app.ui.send(issue['preview'])
        chooser = Chooser(issue['message'], 'yes',
                          [Choice('yes', 'Yy'), Choice('no', 'Nn')])
        if app.ui.get_option(chooser) != 'yes':
            raise CommandCancellation('Cancelled')
    return {}, True


def convert(input, text):
    """Text typed for an input, as a value of the input's type. A list is
    split like a shell line. What doesn't convert is left as text, so that
    the check reports it."""
    type_ = input.type
    is_list = typing.get_origin(type_) is list
    item = typing.get_args(type_)[0] if is_list else type_
    if is_list:
        try:
            parts = shlex.split(text)
        except ValueError:
            parts = text.split()
    else:
        parts = [text]
    values = []
    for part in parts:
        try:
            values.append(boolean(part) if item is bool else item(part))
        except ValueError:
            values.append(part)
    return values if is_list else values[0]


def command_class(base, cname):
    """The command class with this name or alias (key), or None"""
    return base.family_member('name', cname) or \
        next((c for c in base.family_members('name')
              if c.get_member_attr('key') == cname), None)


def command_inputs(ccls, vals):
    """The parsed values of the command's inputs, keyed by external name,
    leaving out those not given: None, [], or the input's default (argparse
    fills it in) unless the input is required"""
    result = {}
    for input in inputs(ccls).values():
        value = vals.get(input.attr)
        if value is None or value == [] or \
                (value == input.default and not input.required):
            continue
        result[input.name] = value
    return result


def issue_text(issue):
    """One issue of a Needs outcome, as text for stderr"""
    if issue['problem'] == 'confirm':
        text = f"confirm: {issue['message']}"
        if issue.get('preview'):
            text += '\n' + '\n'.join(
                '  ' + line for line in issue['preview'].splitlines())
        return text
    text = f"{issue['problem']} {issue['input']}: {issue['message']}"
    if issue.get('choices'):
        text += f" (choices: {', '.join(str(c) for c in issue['choices'])})"
    return text


def initialize(app_cls):
    """Set up the app class's parser, with a subparser per command"""
    base = app_cls.base
    app_cls.parser = WizParser(prog=app_cls.name)
    subparsers = app_cls.parser.add_subparsers(dest='command')
    for command in base.family_members('name'):
        key = command.get_member_attr('key')
        aliases = [key] if key else []
        doc = description(command)
        subparser = subparsers.add_parser(
            command.name, aliases=aliases, description=doc,
            help=summary(doc))
        add_inputs(subparser, command)
        if command.confirms:
            add_yes(subparser, command)
    for handler in app_cls.handlers:
        for input in inputs(handler).values():
            if input.rest:
                raise TypeError(
                    f"Input {input!r} takes the rest of the command line, " +
                    "which only a command's input can")
        add_inputs(app_cls.parser, handler)


def add_yes(parser, command):
    """Render --yes/-y, for a command that confirms. An input of the command
    named yes, or with the short option y, raises TypeError."""
    for input in inputs(command).values():
        if input.name == 'yes' or input.short == 'y' or input.attr == YES:
            raise TypeError(
                f"Input {input!r} clashes with --yes/-y, which WizLib adds " +
                f"to {command.__name__} because it confirms")
    parser.add_argument('--yes', '-y', action='store_true', dest=YES,
                        help='Confirm without asking')


def description(cls):
    """The class's own docstring, cleaned up, or None. Not inherited, so a
    command without a docstring doesn't show its base class's."""
    doc = vars(cls).get('__doc__') if cls else None
    return inspect.cleandoc(doc) if doc else None


def summary(doc):
    """The first paragraph of a docstring, on one line, or None"""
    return ' '.join(doc.split('\n\n')[0].split()) if doc else None


def add_inputs(parser, cls):
    """Render the declared inputs of a command or handler class to the
    parser. Inputs that share a group (with more than one member) go in a
    mutually exclusive group."""
    declared = list(inputs(cls).values())
    groups = {}
    for input in declared:
        if input.group is not None:
            groups.setdefault(input.group, []).append(input)
    targets = {}
    for members in groups.values():
        if len(members) > 1:
            group = parser.add_mutually_exclusive_group()
            for input in members:
                targets[input.attr] = group
    for input in declared:
        add_input(targets.get(input.attr, parser), input)


def add_input(parser, input):
    """Render one input as an argparse argument"""
    action = parser.add_argument(*argument_names(input),
                                 **argument_options(input))
    if input.rest:
        # argparse may count a REMAINDER positional as required; it isn't,
        # it's [] when nothing is left (required=True is checked later)
        action.required = False


def argument_names(input):
    if input.positional:
        return [input.attr]
    names = [f"--{input.name}"]
    if input.short:
        names.append(f"-{input.short}")
    return names


def argument_options(input):
    """The keyword arguments to add_argument() for one input"""
    type_ = input.type
    is_list = typing.get_origin(type_) is list
    item = typing.get_args(type_)[0] if is_list else type_
    flag = item is bool and not is_list
    # Required on the CLI only if a person can't be asked for it later
    required = input.required and not input.label
    options = {'default': input.default}
    if input.help:
        options['help'] = input.help
    if flag:
        if input.positional:
            raise TypeError(f"Input {input!r} is a bool, so it can't be " +
                            "positional")
        options['action'] = 'store_true'
    else:
        if item is not str:
            options['type'] = boolean if item is bool else item
        if isinstance(input.choices, (list, tuple)):
            options['choices'] = list(input.choices)
    if input.rest:
        options['metavar'] = input.name
        options['nargs'] = REMAINDER
        options['action'] = RestAction
    elif input.positional:
        options['metavar'] = input.name
        if is_list:
            options['nargs'] = '+' if required else '*'
        elif not required:
            options['nargs'] = '?'
    else:
        options['dest'] = input.attr
        if not flag:
            options['metavar'] = input.name.upper()
        if is_list:
            options['action'] = 'append'
        if required:
            options['required'] = True
    return options


def boolean(text):
    """Convert one item of a list[bool] input"""
    if text.lower() in TRUE_WORDS:
        return True
    if text.lower() in FALSE_WORDS:
        return False
    raise ValueError(text)
