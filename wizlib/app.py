import sys

from wizlib.command import WizHelpCommand
from wizlib.ui import UI


class AppCancellation(BaseException):
    pass


class WizApp:
    """Root of all WizLib-based CLI applications. Subclass it. Can be
    instantiated and then run multiple commands."""

    # Name of this app, used in argparse (override)
    name = ''

    # Base command class, typically defined in command/__init__.py (override)
    base = None

    # List of Handler classes used by this app (override)
    handlers = []

    # Separator for single-string ConfigHandler lookups (override). The
    # default '-' splits get('myapp-host') into a path. Any other value, such
    # as '.', splits on that instead and treats each part as a literal key, so
    # get('myapp.classify.auto-threshold') is the same as
    # get('myapp', 'classify', 'auto-threshold').
    config_separator = '-'

    # Set some default types so linting works
    ui: UI

    @classmethod
    def main(cls):  # pragma: nocover
        """Call this from a __main__ entrypoint"""
        from wizlib import cli
        cli.main(cls)

    @classmethod
    def start(cls, *args, debug=False):
        """Call this from a Python entrypoint"""
        from wizlib import cli
        cli.start(cls, *args, debug=debug)

    @classmethod
    def initialize(cls):
        """Set up the parser for the app class"""
        from wizlib import cli
        cli.initialize(cls)

    def __init__(self, **vals):
        """Create the app. Only interested in the handlers from the parsed
        values passed in"""
        for hcls in self.handlers:
            val = vals[hcls.name] if (hcls.name in vals) else \
                hcls.option_default()
            handler = hcls.setup(val)
            handler.app = self
            setattr(self, hcls.name, handler)

    def run(self, **vals):
        """Perform a command. May be called more than once. Only interested in
        the command itself and its specific arguments from the values passed
        in."""
        if 'help' in vals:
            ccls = WizHelpCommand
        else:
            c = 'command'
            cname = (vals.pop(c) if c in vals else None) or self.base.default
            ccls = self.base.family_member('name', cname)
            if not ccls:
                raise Exception(f"Unknown command {cname}")
        command = ccls(self, **vals)
        result = command.execute()
        if result:
            print(result, end='')
            if sys.stdout.isatty():  # pragma: nocover
                print()
        if command.status:
            print(command.status, file=sys.stderr)

    def parse_run(self, *args):
        """For testing, parse just the command part and tun"""
        ns = self.parser.parse_args(args)
        self.run(**vars(ns))
