from wizlib.command import CommandCancellation
from wizlib.inputs import check_inputs
from wizlib.outcome import Cancelled
from wizlib.outcome import Failed
from wizlib.outcome import Incomplete
from wizlib.outcome import Interactive
from wizlib.outcome import InvalidParams
from wizlib.outcome import Needs
from wizlib.outcome import Ok
from wizlib.outcome import PerformError
from wizlib.ui import UI


class AppCancellation(BaseException):
    pass


class WizApp:
    """Root of all WizLib-based CLI applications. Subclass it. Can be
    instantiated and then run multiple commands."""

    # Name of this app, used in argparse (override)
    name = ''

    # Version and description of this app, as the app protocol's describe
    # reports them (override). If empty, describe uses the version of the
    # installed distribution that provides the app's package, and the app
    # class's own docstring.
    version = ''
    description = ''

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

    def perform(self, command, inputs=None, confirm=False, stream=None,
                cli=False, fulfil=None):
        """Run one command in two phases and return its outcome: Ok or
        Needs, or raise InvalidParams, Incomplete, Failed, Cancelled or
        Interactive (wizlib/outcome.py).

        command is the command's name (not an alias). inputs is a dict keyed
        by the inputs' external names. confirm=True confirms a command that
        asks for confirmation. stream, if given, is the text the command
        reads as app.stream.text for this run.

        cli=True is for the command line client, which has a person at hand
        and fulfils needs within the same run: interactive commands may run,
        and the position rule doesn't apply. A SystemExit from the command
        propagates only with cli=True; otherwise it's Failed, like any other
        exception, with the phase it was raised in.

        The declared constraints are checked first; if any fail, prepare()
        doesn't run, and the outcome is Needs with those issues. Otherwise
        prepare() runs, and execute() only if it recorded no issues. Messages
        sent with ui.send() are collected (and still sent). cleanup() runs at
        the end, whatever the outcome.

        fulfil, if given, is called with the issues instead of returning
        Needs (the CLI asks a person for them). It returns (inputs, confirm):
        more inputs, keyed by external name, that replace the ones given,
        and whether the person confirmed; or None if it can't fulfil them,
        and the outcome is Needs. The inputs are checked again, set on the
        same command, and prepare() runs again, until there are no issues.
        Messages sent from fulfil aren't collected."""
        ccls = self.base.family_member('name', command) \
            if isinstance(command, str) else None
        if not ccls:
            raise InvalidParams(f"Unknown command: {command}")
        inputs = {} if inputs is None else inputs
        if not isinstance(inputs, dict):
            raise InvalidParams("Inputs must be an object")
        if ccls.interactive and not cli:
            raise Interactive(f"{command} needs a person at a terminal")
        messages = []
        restore = self._start_run(messages, stream)
        try:
            return self._perform(ccls, inputs, confirm, cli, messages,
                                 fulfil)
        finally:
            restore()
            self.cleanup()

    def _perform(self, ccls, inputs, confirm, cli, messages, fulfil=None):
        phase = 'prepare'
        try:
            attrs, issues = self._check(ccls, inputs)
            command = ccls(self, **attrs)
            command.confirmed = bool(confirm)
            while True:
                if not issues:
                    command._issues = []
                    command._by_position = None
                    command.prepare()
                    # The private list: never a value an input could stand
                    # in for
                    issues = list(command._issues)
                if not issues:
                    break
                answers = None
                if fulfil is not None:
                    count = len(messages)
                    try:
                        answers = fulfil(issues)
                    finally:
                        del messages[count:]
                if answers is None:
                    if command._by_position and not cli:
                        raise Incomplete(command._by_position, issues,
                                         messages)
                    return Needs(issues, messages)
                more, confirmed = answers
                inputs = {**inputs, **more}
                attrs, issues = self._check(ccls, inputs)
                for attr, value in attrs.items():
                    setattr(command, attr, value)
                command.confirmed = command.confirmed or bool(confirmed)
            phase = 'execute'
            result = command.execute()
        except PerformError:
            raise
        except (CommandCancellation, AppCancellation) as cancellation:
            raise Cancelled(str(cancellation), messages) from cancellation
        except Exception as error:
            raise Failed(str(error), phase, type(error).__name__,
                         messages) from error
        except SystemExit as error:
            # The CLI exits as asked; any other caller gets an outcome
            if cli:
                raise
            raise Failed(str(error), phase, 'SystemExit',
                         messages) from error
        return Ok(None if result is None else str(result),
                  command.status or None, messages)

    def _check(self, ccls, inputs):
        """check_inputs(), with an unknown input as InvalidParams"""
        try:
            return check_inputs(ccls, inputs, self)
        except KeyError as error:
            raise InvalidParams(
                f"Unknown input for {ccls.name}: {error.args[0]}") from None

    def _start_run(self, messages, stream):
        """Collect ui.send() messages, and set the stream, for one run.
        Returns a function that undoes both."""
        saved = dict(vars(self))
        if stream is not None:
            from wizlib.stream_handler import StreamHandler
            self.stream = StreamHandler.from_text(stream)
            self.stream.app = self
        ui = getattr(self, 'ui', None)
        ui_saved = dict(vars(ui)) if ui is not None else None
        if ui is not None:
            send = ui.send

            def recording_send(*args, **kwargs):
                messages.append(str(args[0] if args else
                                    kwargs.get('value', '')))
                return send(*args, **kwargs)
            ui.send = recording_send

        def restore():
            if ui is not None:
                if 'send' in ui_saved:
                    ui.send = ui_saved['send']
                else:
                    del ui.send
            if 'stream' in saved:
                self.stream = saved['stream']
            elif 'stream' in vars(self):
                del self.stream
        return restore

    def cleanup(self):
        """Per-run cleanup, such as releasing a lock on storage. Called at
        the end of every perform(), whatever the outcome. Override it."""
        pass

    def run(self, **vals):
        """Perform a command from parsed command line values and print its
        outcome as the CLI does. May be called more than once. With a person
        at the terminal, it asks for what the command needs. Returns the exit
        status: 0, or 2 if the command needs more and there's no terminal
        (the issues are printed to stderr) or no command is given (protocol
        mode is only for start()). Errors are raised (see perform())."""
        from wizlib import cli
        return cli.run(self, vals)

    def parse_run(self, *args):
        """For testing, parse just the command part and run"""
        ns = self.parser.parse_args(args)
        return self.run(**vars(ns))
