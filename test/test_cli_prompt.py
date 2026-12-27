# The CLI client: asking a person at the terminal for what a command needs,
# --yes, and exit 2 without a terminal (docs/design/app-protocol.md,
# section 6)

from unittest.mock import patch

from test.dummy import DummyApp
from test.dummy.command.math_command import MathCommand
from test.dummy.command.paint_command import PaintCommand
from test.dummy.command.pick_command import PickCommand
from test.dummy.command.thank_command import ThankCommand
from wizlib.cli import add_yes
from wizlib.cli import ask
from wizlib.cli import convert
from wizlib.command import WizCommand
from wizlib.inputs import Input
from wizlib.outcome import Cancelled
from wizlib.outcome import Ok
from wizlib.parser import WizParser
from wizlib.test_case import WizLibTestCase
from wizlib.ui import UI
from wizlib.ui import Emphasis


class FakeUI(UI):
    """Answers from lists, and records what was asked and sent, in order"""

    def __init__(self, texts=(), options=()):
        self.texts = list(texts)
        self.options = list(options)
        self.calls = []

    def send(self, value='', emphasis=Emphasis.GENERAL):
        self.calls.append(('send', value, emphasis))

    def get_text(self, prompt='', choices=[], default=''):
        self.calls.append(('get_text', prompt, choices, default))
        return self.texts.pop(0)

    def get_option(self, chooser):
        self.calls.append(('get_option', chooser.intro,
                           [c.text for c in chooser.choices],
                           chooser.default))
        return self.options.pop(0)


class ConversionCommand(WizCommand):
    count: int = Input()
    ratio: float = Input()
    flag: bool = Input()
    tags: list[str] = Input()
    numbers: list[int] = Input()
    word: str = Input()


def declared(attr):
    return getattr(ConversionCommand, attr)


class CLITestCase(WizLibTestCase):

    def start(self, *args, keys=None, status=0):
        """Start the dummy app at a (patched) terminal, typing keys; return
        (stdout, stderr)"""
        with self.patch_terminal(), self.patch_ttyin(keys or ''), \
                self.patchout() as o, self.patcherr() as e:
            if status:
                with self.assertRaises(SystemExit) as context:
                    DummyApp.start(*args)
                self.assertEqual(status, context.exception.code)
            else:
                DummyApp.start(*args, debug=True)
        o.seek(0)
        e.seek(0)
        return o.read(), e.read()

    def run_fake(self, *args, texts=(), options=()):
        """Run the dummy app with a FakeUI at a terminal; return (status,
        ui)"""
        DummyApp.initialize()
        app = DummyApp()
        app.ui = FakeUI(texts, options)
        with self.patch_terminal(), self.patchout(), self.patcherr():
            status = app.parse_run(*args)
        return status, app.ui


class TestTerminal(CLITestCase):

    def test_missing(self):
        out, _ = self.start('talk', keys='weather\n')
        self.assertEqual('You said "weather"', out)

    def test_missing_asks_with_label(self):
        status, ui = self.run_fake('talk', texts=['weather'])
        self.assertEqual(0, status)
        self.assertEqual([('get_text', 'Topic: ', [], '')], ui.calls)

    def test_missing_with_choices_then_confirm(self):
        out, err = self.start('paint', keys='green\ny')
        self.assertEqual('The wall is green', out)
        self.assertIn('Paint the wall green?', err)
        self.assertIn('1 coat(s) of green', err)

    def test_missing_offers_choices(self):
        status, ui = self.run_fake('paint', texts=['blue'],
                                   options=['yes'])
        self.assertEqual(0, status)
        self.assertEqual(('get_text', 'Colour: ', ['red', 'green', 'blue'],
                          ''), ui.calls[0])

    def test_blank_answer_asks_again(self):
        status, ui = self.run_fake('talk', texts=['', 'cheese'])
        self.assertEqual(0, status)
        self.assertEqual(2, len([c for c in ui.calls if c[0] == 'get_text']))

    def test_invalid_from_prepare(self):
        # The default is filled in; return accepts it, and return again
        # confirms
        out, err = self.start('paint', 'red', '-n', '0', keys='\n\n')
        self.assertEqual('The wall is red', out)
        self.assertIn('At least one coat', err)
        self.assertIn('1 coat(s) of red', err)

    def test_invalid_shows_message_then_asks(self):
        status, ui = self.run_fake('paint', 'red', '-n', '0', texts=['2'],
                                   options=['yes'])
        self.assertEqual(0, status)
        self.assertEqual([
            ('send', 'At least one coat', Emphasis.ERROR),
            ('get_text', 'coats: ', [], '1'),
            ('send', '2 coat(s) of red', Emphasis.GENERAL),
            ('get_option', 'Paint the wall red?', ['yes', 'no'], 'yes'),
            ('send', 'Painting red', Emphasis.GENERAL),
        ], ui.calls)

    def test_invalid_from_constraints(self):
        # Both finishes given (argparse refuses that, other callers may
        # not): the second is asked for again, and "no" clears it
        app = DummyApp()
        app.ui = FakeUI(['no'], ['yes'])
        with self.patcherr():
            outcome = app.perform(
                'paint', {'colour': 'red', 'gloss': True, 'matte': True},
                cli=True, fulfil=lambda issues: ask(app, PaintCommand, issues))
        self.assertEqual('The wall is red', outcome.result)
        self.assertEqual(('send', "matte can't be given with gloss",
                          Emphasis.ERROR), app.ui.calls[0])
        self.assertEqual(('get_text', 'matte: ', [], ''), app.ui.calls[1])

    def test_invalid_answer_asks_again(self):
        status, ui = self.run_fake('pick', 'kiwis',
                                   texts=['plums', 'cherries'],
                                   options=['yes'])
        self.assertEqual(0, status)
        self.assertEqual(('send', 'No plums in the basket', Emphasis.ERROR),
                         ui.calls[2])
        self.assertEqual(('get_text', 'fruit: ',
                          ['apples', 'bananas', 'cherries'], ''),
                         ui.calls[3])

    def test_input_issues_before_confirm(self):
        # The confirmation is asked for once the inputs are right, so its
        # preview is up to date
        status, ui = self.run_fake('paint', 'red', '-n', '0', texts=['3'],
                                   options=['yes'])
        self.assertEqual(['send', 'get_text', 'send', 'get_option', 'send'],
                         [c[0] for c in ui.calls])
        self.assertEqual('3 coat(s) of red', ui.calls[2][1])

    def test_confirm(self):
        out, err = self.start('thank', keys='y')
        self.assertEqual('You said yes', out)
        self.assertIn('Feeling grateful?', err)

    def test_confirm_default_yes(self):
        out, _ = self.start('thank', keys='\n')
        self.assertEqual('You said yes', out)

    def test_confirm_shows_preview_first(self):
        status, ui = self.run_fake('pick', 'bananas', options=['yes'])
        self.assertEqual(0, status)
        self.assertEqual([
            ('send', 'bananas', Emphasis.GENERAL),
            ('get_option', 'Take the bananas?', ['yes', 'no'], 'yes'),
        ], ui.calls)

    def test_confirm_by_position(self):
        # The position rule doesn't apply: the person sees what's selected
        out, _ = self.start('pick', keys='y')
        self.assertEqual('Yummy apples', out)

    def test_cancel(self):
        with patch.object(ThankCommand, 'execute') as execute:
            out, err = self.start('thank', keys='n')
        execute.assert_not_called()
        self.assertEqual('', out)
        self.assertIn('Cancelled', err)

    def test_cancel_exits_0(self):
        with self.patch_terminal(), self.patch_ttyin('n'), self.patchout(), \
                self.patcherr():
            DummyApp.start('thank')

    def test_same_command_and_app(self):
        prepared = []
        original = PaintCommand.prepare

        def prepare(command):
            prepared.append(command)
            original(command)
        DummyApp.initialize()
        app = DummyApp()
        app.ui = FakeUI(['2'], ['yes'])
        with patch.object(PaintCommand, 'prepare', prepare), \
                patch.object(DummyApp, 'cleanup') as cleanup, \
                self.patch_terminal(), self.patchout(), self.patcherr():
            self.assertEqual(0, app.parse_run('paint', 'red', '-n', '0'))
        self.assertEqual(3, len(prepared))
        self.assertTrue(all(c is prepared[0] for c in prepared))
        self.assertIs(app, prepared[0].app)
        self.assertEqual(2, prepared[0].coats)
        self.assertTrue(prepared[0].confirmed)
        cleanup.assert_called_once()

    def test_prompts_not_in_messages(self):
        app = DummyApp()
        app.ui = FakeUI()
        outcome = app.perform(
            'paint', {'colour': 'red'}, cli=True,
            fulfil=lambda issues: (app.ui.send('asked'), ({}, True))[1])
        self.assertEqual(Ok('The wall is red', 'Painted', ['Painting red']),
                         outcome)

    def test_cancelled_without_prompt_messages(self):
        app = DummyApp()
        app.ui = FakeUI(options=['no'])
        with self.assertRaises(Cancelled) as context:
            app.perform('pick', {'fruit': 'apples'}, cli=True,
                        fulfil=lambda issues: ask(app, PickCommand, issues))
        self.assertEqual('Cancelled', context.exception.message)
        self.assertEqual([], context.exception.messages)
        self.assertEqual('apples', app.ui.calls[0][1])

    def test_cannot_fulfil(self):
        # An issue about something that isn't a declared input can't be
        # asked for: the issues are printed and the exit status is 2
        def prepare(command):
            command.need('wall', 'missing', 'Which wall?')
        with patch.object(PaintCommand, 'prepare', prepare):
            status, ui = self.run_fake('paint', 'red')
        self.assertEqual(2, status)
        self.assertEqual([], ui.calls)

    def test_ask_unknown_input(self):
        issues = [{'input': 'wall', 'problem': 'missing', 'message': 'Wall'}]
        self.assertIsNone(ask(DummyApp(), PaintCommand, issues))

    def test_ask_same_input_once(self):
        app = DummyApp()
        app.ui = FakeUI(['blue'])
        issues = [
            {'input': 'colour', 'problem': 'invalid', 'message': 'One'},
            {'input': 'colour', 'problem': 'invalid', 'message': 'Two'}]
        self.assertEqual(({'colour': 'blue'}, False),
                         ask(app, PaintCommand, issues))


class TestNoTerminal(CLITestCase):

    def test_needs_exits_2(self):
        with self.patch_terminal(False), self.patchout() as o, \
                self.patcherr() as e, \
                self.assertRaises(SystemExit) as context:
            DummyApp.start('thank')
        self.assertEqual(2, context.exception.code)
        o.seek(0)
        e.seek(0)
        self.assertEqual('', o.read())
        self.assertEqual('confirm: Feeling grateful?\n', e.read())

    def test_not_asked(self):
        DummyApp.initialize()
        app = DummyApp()
        app.ui = FakeUI()
        with self.patch_terminal(False), self.patcherr():
            self.assertEqual(2, app.parse_run('talk'))
        self.assertEqual([], app.ui.calls)

    def test_tty_input_not_ok(self):
        # WizLibTestCase turns tty input off, so there's no terminal even if
        # stdin is one
        with patch('sys.stdin.isatty', return_value=True):
            from wizlib.io import isatty
            self.assertFalse(isatty())

    def test_stdin_terminal(self):
        with patch('wizlib.io.TTY_OK', True), \
                patch('sys.stdin.isatty', return_value=True):
            from wizlib.io import isatty
            self.assertTrue(isatty())


class TestYes(CLITestCase):

    def test_yes_runs_without_asking(self):
        # No keys typed: asking would fail
        out, _ = self.start('thank', '--yes')
        self.assertEqual('You said yes', out)

    def test_yes_short(self):
        out, _ = self.start('pick', '-y', 'cherries')
        self.assertEqual('Yummy cherries', out)

    def test_yes_without_terminal(self):
        with self.patch_terminal(False), self.patchout() as o:
            DummyApp.start('paint', 'red', '--yes', debug=True)
        o.seek(0)
        self.assertEqual('The wall is red', o.read())

    def test_yes_still_asks_for_inputs(self):
        status, ui = self.run_fake('paint', '-y', texts=['red'])
        self.assertEqual(0, status)
        self.assertEqual(['get_text', 'send'], [c[0] for c in ui.calls])
        self.assertEqual('Painting red', ui.calls[1][1])

    def test_yes_in_help(self):
        DummyApp.initialize()
        text = DummyApp.parser.parse_args(['paint', '--help']).help
        self.assertIn('Confirm without asking', text)
        self.assertRegex(text, r'--yes, -y')

    def test_no_yes_on_commands_that_dont_confirm(self):
        DummyApp.initialize()
        text = DummyApp.parser.parse_args(['sing', '--help']).help
        self.assertNotIn('--yes', text)
        with self.patcherr(), self.assertRaises(SystemExit) as exit:
            DummyApp.start('sing', '--yes', debug=True)
        self.assertEqual(2, exit.exception.code)

    def test_yes_not_an_input(self):
        DummyApp.initialize()
        vals = vars(DummyApp.parser.parse_args(['thank', '-y']))
        self.assertIs(True, vals['_yes'])

    def test_clash_with_input_name(self):
        class Command(WizCommand):
            confirms = True
            sure: bool = Input(name='yes')
        with self.assertRaisesRegex(TypeError, '--yes'):
            add_yes(WizParser(), Command)

    def test_clash_with_short(self):
        class Command(WizCommand):
            confirms = True
            year: int = Input(short='y')
        with self.assertRaisesRegex(TypeError, '--yes'):
            add_yes(WizParser(), Command)


class TestConvert(WizLibTestCase):

    def test_scalars(self):
        self.assertEqual(3, convert(declared('count'), '3'))
        self.assertEqual(1.5, convert(declared('ratio'), '1.5'))
        self.assertIs(True, convert(declared('flag'), 'yes'))
        self.assertIs(False, convert(declared('flag'), 'off'))
        self.assertEqual('a b', convert(declared('word'), 'a b'))

    def test_left_as_text(self):
        self.assertEqual('x', convert(declared('count'), 'x'))
        self.assertEqual('maybe', convert(declared('flag'), 'maybe'))

    def test_lists(self):
        self.assertEqual(['a', 'b c'], convert(declared('tags'),
                                               'a "b c"'))
        self.assertEqual([1, 'x'], convert(declared('numbers'), '1 x'))
        self.assertEqual(['"a', 'b'], convert(declared('tags'), '"a b'))

    def test_invalid_answer_is_an_issue(self):
        app = DummyApp()
        answers = iter([({'value': 'x'}, False), ({'value': 2.0}, False)])
        seen = []

        def fulfil(issues):
            seen.append(issues)
            return next(answers)
        with patch.object(MathCommand, 'prepare',
                          lambda self: self.need('value', 'missing', 'V')
                          if self.value is None else None):
            outcome = app.perform('math', cli=True, fulfil=fulfil)
        self.assertEqual("'x' is not a number", seen[1][0]['message'])
        self.assertEqual('1.2', outcome.result)


class TestBaseUI(WizLibTestCase):

    def test_get_text_declared(self):
        with self.assertRaises(NotImplementedError):
            UI().get_text('Name: ')

    def test_get_option_declared(self):
        with self.assertRaises(NotImplementedError):
            UI().get_option(None)

    def test_send_declared(self):
        self.assertIsNone(UI().send('x'))
