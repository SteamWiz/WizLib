"""A drop-in replacement for ArgumentParser that always raises exceptions
for argument errors (including unrecognized arguments) and returns help
messages in a 'help' item in the resulting namespace. Useful especially for
REPLs.

A positional with nargs=REMAINDER (a rest input, see wizlib/inputs.py) takes
every argument from where it starts, unchanged, '--' included. argparse lets
the positionals before it take a '--' that follows them (and drops it), so
WizParser doesn't let them. A '--' before the remainder starts ends the
options, as usual, and isn't part of it (RestAction). The usage line shows it
as [name ...]."""


from argparse import ArgumentParser
from argparse import ArgumentError
from argparse import Action
from argparse import HelpFormatter
from argparse import REMAINDER
from argparse import SUPPRESS
from contextlib import redirect_stdout
from io import StringIO
import sys
import os


# We found the help process a little clumsy

class WizHelpAction(Action):

    def __init__(self,
                 option_strings,
                 dest=SUPPRESS,
                 default=SUPPRESS,
                 help=None):
        super(WizHelpAction, self).__init__(
            option_strings=option_strings,
            dest=dest,
            default=default,
            nargs=0,
            help=help)

    def __call__(self, parser, namespace, values, option_string=None):
        with redirect_stdout(output := StringIO()):
            parser.print_help()
        output.seek(0)
        setattr(namespace, self.dest, output.read())


class RestAction(Action):
    """Stores the remainder of the command line (nargs=REMAINDER), as a
    list. If it's the parser's first positional, a '--' it starts with came
    before any positional, so it ends the options and is dropped. (A later
    positional doesn't take the '--' that follows it, see WizParser, so a
    '--' right after one is part of the remainder.)

    Reads the private parser._actions. Checked against Python 3.11, 3.13
    and 3.14, see WizParser._get_nargs_pattern."""

    def __call__(self, parser, namespace, values, option_string=None):
        values = list(values)
        positionals = [a for a in parser._actions if not a.option_strings]
        if values[:1] == ['--'] and positionals[0] is self:
            values = values[1:]
        setattr(namespace, self.dest, values)


class WizArgumentError(ArgumentError):

    def __init__(self, message):
        self.argument_name = None
        self.message = message


class WizHelpFormatter(HelpFormatter):
    """Shows a REMAINDER positional with its name in the usage line"""

    def _format_args(self, action, default_metavar):
        if action.nargs == REMAINDER:
            metavar, = self._metavar_formatter(action, default_metavar)(1)
            return f"[{metavar} ...]"
        return super()._format_args(action, default_metavar)


class WizParser(ArgumentParser):

    def __init__(self, **vals):
        vals['exit_on_error'] = False
        vals['add_help'] = False
        vals.setdefault('formatter_class', WizHelpFormatter)
        super().__init__(**vals)
        self.add_argument('--help', '-h', action=WizHelpAction)

    def error(self, *args, **vals):
        raise WizArgumentError(str(args[0]))

    def _get_nargs_pattern(self, action):
        """In a parser with a REMAINDER positional, the other positionals
        don't take a '--' that follows them, so it starts the remainder.

        Overrides a private argparse method and relies on the pattern it
        returns ending in '-*)' for a positional. Checked against Python
        3.11, 3.13 and 3.14; CI runs only 3.11, so recheck with
        test/test_parser.py and test/test_cli.py on a new Python version."""
        pattern = super()._get_nargs_pattern(action)
        if not action.option_strings and \
                action.nargs not in (REMAINDER, SUPPRESS) and \
                pattern.endswith('-*)') and \
                any(a.nargs == REMAINDER and not a.option_strings
                    for a in self._actions):
            pattern = pattern[:-3] + ')'
        return pattern
