# Patch inputs and outputs for easy testing

from io import StringIO
import json
from unittest import TestCase
from unittest.mock import Mock, patch


class WizLibTestCase(TestCase):
    """Wrap your test cases in this class to use the patches correctly"""

    def setUp(self):
        """Test cases should never use true interaction"""
        self.notty = patch('wizlib.io.TTY_OK', False)
        self.notty.start()

    def tearDown(self):
        self.notty.stop()

    @staticmethod
    def patch_stream(val: str):
        """Patch stream input such as pipes for stream handler"""
        # mock = Mock(return_value=val)
        # return patch('wizlib.io.stream', mock)
        # return patch('wizlib.stream_handler.StreamHandler.read', mock)
        return patch('wizlib.stream_handler.StreamHandler.text', val)

    @staticmethod
    def patch_ttyin(val: str = '\n'):
        """Patch input typed by a user in shell ui"""
        mock = Mock(side_effect=val)
        # mock = Mock(return_value = val)
        return patch('wizlib.io.ttyin', mock)

    @staticmethod
    def patch_terminal(val: bool = True):
        """Patch whether a person is at the terminal, for the CLI's prompts
        for what a command needs (combine with patch_ttyin)"""
        return patch('wizlib.io.isatty', Mock(return_value=val))

    @staticmethod
    def patcherr():  # pragma: nocover
        return patch('sys.stderr', StringIO())

    @staticmethod
    def patchout():  # pragma: nocover
        return patch('sys.stdout', StringIO())

    def protocol(self, app_cls, *requests, options=None):
        """Run a protocol session in-process (wizlib/protocol.py) and return
        the responses, parsed, in order. Each request is a dict (sent as
        one line of JSON) or a str (sent as the line itself, for parse errors
        and framing). options are the app-level options, keyed by name as
        describe lists them (such as {'config': 'test.yml'}; a dict for
        config injects the data). The streams aren't swapped, and stdin is
        never read by the app. Fails the test if the app doesn't start."""
        from wizlib import protocol
        vals = {}
        names = {}
        for hcls in app_cls.handlers:
            option = hcls.option()
            if option:
                names[option.name] = option.attr
        for name, value in (options or {}).items():
            if name not in names:
                raise KeyError(f"{app_cls.__name__} has no option {name!r}")
            vals[names[name]] = value
        lines = [r if isinstance(r, str) else json.dumps(r)
                 for r in requests]
        stdin = StringIO(''.join(line + '\n' for line in lines))
        stdout = StringIO()
        stderr = StringIO()
        status = protocol.serve(app_cls, vals, stdin, stdout, stderr)
        if status:
            self.fail(f"Protocol mode didn't start: {stderr.getvalue()}")
        # Strict: the output must encode as UTF-8, and be JSON without NaN
        # or Infinity
        text = stdout.getvalue()
        text.encode('utf-8')
        return [json.loads(x, parse_constant=_not_json)
                for x in text.splitlines()]


def _not_json(name):
    """NaN, Infinity and -Infinity aren't JSON, so they're never in a
    response"""
    raise ValueError(f"Not JSON in a response: {name}")
