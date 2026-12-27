# The command line interface of a WizLib app. Parsers are rendered from the
# declared inputs of the commands and handlers (wizlib/inputs.py), following
# the CLI column of the rendering table in docs/design/app-protocol.md,
# section 5:
#
#     str, int, float  type= as needed (none for str)
#     bool             action='store_true'
#     list[T]          nargs='*' (positional) or action='append' (option)
#     choices=         choices= (a list; callable choices are left out)
#     default=         default=
#     help=            help=
#     required=True    positional nargs=None/'+', or required=True; but a
#                      required input with a label is optional ('?'/'*'),
#                      so a person can be asked for it later
#     group=           a mutually exclusive group
#
# A command's docstring is its description in `<app> <command> --help`, and
# its first paragraph is its summary in `<app> --help`.

from argparse import ArgumentError
import inspect
import os
import sys
import typing

from wizlib.app import AppCancellation
from wizlib.inputs import inputs
from wizlib.outcome import Cancelled
from wizlib.outcome import Failed
from wizlib.outcome import Needs
from wizlib.parser import WizParser


RED = '\033[91m'
RESET = '\033[0m'

TRUE_WORDS = {'true', 'yes', 'y', '1', 'on'}
FALSE_WORDS = {'false', 'no', 'n', '0', 'off'}


def main(app_cls):  # pragma: nocover
    """Run the app with the process's arguments; call from __main__"""
    start(app_cls, *sys.argv[1:], debug=os.getenv('DEBUG'))


def start(app_cls, *args, debug=False):
    """Parse the arguments, create the app and run the command. Exits 2 if
    the command needs more, and 1 on an error (unless debug, which raises
    the original exception)."""
    status = 0
    try:
        initialize(app_cls)
        try:
            ns = app_cls.parser.parse_args(args)
            if (ns.command is None) and (not hasattr(ns, 'help')):
                ns = app_cls.dparser.parse_args(args)
        except ArgumentError:
            ns = app_cls.dparser.parse_args(args)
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


def run(app, vals):
    """Perform the command in parsed values (from the app's parser) with
    app.perform(), and print the outcome: for Ok, the result to stdout and
    the status to stderr; for Needs, the issues to stderr. Returns the exit
    status: 0, or 2 for Needs. Errors are raised."""
    vals = dict(vals)
    if 'help' in vals:
        print(vals['help'], end='')
        return 0
    cname = vals.pop('command', None) or app.base.default
    ccls = command_class(app.base, cname)
    if not ccls:
        raise Exception(f"Unknown command {cname}")
    outcome = app.perform(ccls.name, command_inputs(ccls, vals), cli=True)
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
    """Set up the app class's parser (with a subparser per command) and the
    parser for its default command (dparser)"""
    base = app_cls.base
    app_cls.parser = WizParser(prog=app_cls.name)
    subparsers = app_cls.parser.add_subparsers(dest='command')
    app_cls.dparser = WizParser(prog=f"{app_cls.name} {base.default}",
                                description=description(
                                    base.family_member('name', base.default)))
    for command in base.family_members('name'):
        key = command.get_member_attr('key')
        aliases = [key] if key else []
        doc = description(command)
        subparser = subparsers.add_parser(
            command.name, aliases=aliases, description=doc,
            help=summary(doc))
        if command.name == base.default:
            add_inputs(app_cls.dparser, command)
        add_inputs(subparser, command)
    for handler in app_cls.handlers:
        add_inputs(app_cls.parser, handler)
        # Throws ArgumentError if the default command includes an optional
        # argument that overlaps with one of the handlers
        add_inputs(app_cls.dparser, handler)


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
    parser.add_argument(*argument_names(input), **argument_options(input))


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
    if input.positional:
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
