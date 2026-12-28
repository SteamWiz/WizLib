# WizApp.perform(): two-phase commands and their outcomes
# (docs/design/app-protocol.md, sections 3 and 4)

from unittest.mock import patch

from jsonschema import Draft202012Validator

from test.dummy import DummyApp
from test.dummy.command import DummyCommand
from test.dummy.command.edit_command import EditCommand
from test.dummy.command.paint_command import PaintCommand
from test.dummy.command.pick_command import PickCommand
from test.dummy.command.sing_command import SingCommand
from test.test_protocol_spec import BASE
from test.test_protocol_spec import REGISTRY
from wizlib.cli import command_class
from wizlib.cli import command_inputs
from wizlib.command import WizCommand
from wizlib.inputs import Input
from wizlib.inputs import check_inputs
from wizlib.outcome import Cancelled
from wizlib.outcome import Failed
from wizlib.outcome import Incomplete
from wizlib.outcome import Interactive
from wizlib.outcome import InvalidParams
from wizlib.outcome import Needs
from wizlib.outcome import Ok
from wizlib.test_case import WizLibTestCase


def assert_valid(test, schema, instance):
    validator = Draft202012Validator({'$ref': BASE + schema},
                                     registry=REGISTRY)
    errors = [e.message for e in validator.iter_errors(instance)]
    test.assertEqual([], errors)


class PerformTestCase(WizLibTestCase):

    def setUp(self):
        super().setUp()
        self.err = self.patcherr()
        self.err.start()
        self.app = DummyApp()

    def tearDown(self):
        self.err.stop()
        super().tearDown()

    def perform(self, *args, **kwargs):
        return self.app.perform(*args, **kwargs)


class TestOk(PerformTestCase):

    def test_ok_fields(self):
        outcome = self.perform('paint', {'colour': 'red'}, confirm=True)
        self.assertEqual(Ok('The wall is red', 'Painted', ['Painting red']),
                         outcome)
        assert_valid(self, 'outcome-ok.json', outcome.as_dict())

    def test_ok_without_result_or_status(self):
        with patch.object(SingCommand, 'execute', return_value=None):
            outcome = self.perform('sing')
        self.assertEqual(Ok(None, None, []), outcome)
        assert_valid(self, 'outcome-ok.json', outcome.as_dict())

    def test_result_is_text(self):
        outcome = self.perform('math', {'value': 10})
        self.assertEqual('6.0', outcome.result)

    def test_default_input(self):
        self.assertEqual('Singing yum', self.perform('sing').result)

    def test_stream(self):
        with self.patch_ttyin():
            outcome = self.perform('dance', stream='tango')
        self.assertEqual(['Dancing tango'], outcome.messages)

    def test_stream_restored(self):
        stream = self.app.stream
        with self.patch_ttyin():
            self.perform('dance', stream='tango')
        self.assertIs(stream, self.app.stream)

    def test_stream_without_handler(self):
        app = DummyApp()
        del app.stream
        with self.patch_ttyin():
            outcome = app.perform('dance', stream='tango')
        self.assertEqual(['Dancing tango'], outcome.messages)
        self.assertFalse(hasattr(app, 'stream'))

    def test_messages_still_sent(self):
        with self.patcherr() as e:
            self.perform('paint', {'colour': 'red'}, confirm=True)
        e.seek(0)
        self.assertIn('Painting red', e.read())

    def test_send_restored(self):
        self.perform('paint', {'colour': 'red'}, confirm=True)
        self.assertNotIn('send', vars(self.app.ui))

    def test_instance_send_restored(self):
        sent = []

        def send(value='', **kwargs):
            sent.append(value)
        self.app.ui.send = send
        outcome = self.perform('paint', {'colour': 'red'}, confirm=True)
        self.assertIs(send, self.app.ui.send)
        self.assertEqual(['Painting red'], sent)
        self.assertEqual(['Painting red'], outcome.messages)

    def test_cleanup(self):
        with patch.object(DummyApp, 'cleanup') as cleanup:
            self.perform('sing')
            with self.assertRaises(Failed):
                self.perform('error')
            self.perform('talk')
        self.assertEqual(3, cleanup.call_count)


class TestNeeds(PerformTestCase):

    def test_missing(self):
        outcome = self.perform('talk')
        self.assertEqual(Needs([{'input': 'topic', 'problem': 'missing',
                                 'message': 'Topic'}], []), outcome)
        assert_valid(self, 'outcome-needs.json', outcome.as_dict())

    def test_missing_with_choices(self):
        outcome = self.perform('paint')
        self.assertEqual([{'input': 'colour', 'problem': 'missing',
                           'message': 'Colour',
                           'choices': ['red', 'green', 'blue']}],
                         outcome.issues)

    def test_invalid_type(self):
        outcome = self.perform('math', {'value': 'x'})
        self.assertEqual([{'input': 'value', 'problem': 'invalid',
                           'message': "'x' is not a number"}],
                         outcome.issues)

    def test_invalid_choice(self):
        outcome = self.perform('paint', {'colour': 'pink'})
        self.assertEqual([{'input': 'colour', 'problem': 'invalid',
                           'message': "'pink' is not one of red, green, blue",
                           'choices': ['red', 'green', 'blue']}],
                         outcome.issues)
        assert_valid(self, 'outcome-needs.json', outcome.as_dict())

    def test_exclusive(self):
        outcome = self.perform(
            'paint', {'colour': 'red', 'gloss': True, 'matte': True})
        self.assertEqual([{'input': 'matte', 'problem': 'invalid',
                           'message': "matte can't be given with gloss"}],
                         outcome.issues)

    def test_exclusive_false_not_given(self):
        outcome = self.perform(
            'paint', {'colour': 'red', 'gloss': True, 'matte': False},
            confirm=True)
        self.assertIsInstance(outcome, Ok)

    def test_confirm(self):
        outcome = self.perform('paint', {'colour': 'green'})
        self.assertEqual([{'input': None, 'problem': 'confirm',
                           'message': 'Paint the wall green?',
                           'preview': '1 coat(s) of green'}],
                         outcome.issues)
        assert_valid(self, 'outcome-needs.json', outcome.as_dict())

    def test_constraint_issues_together(self):
        outcome = self.perform(
            'paint', {'colour': 'pink', 'coats': 'two', 'gloss': True,
                      'matte': True})
        self.assertEqual(['colour', 'coats', 'matte'],
                         [i['input'] for i in outcome.issues])

    def test_prepare_issues_together(self):
        outcome = self.perform('paint', {'colour': 'red', 'coats': 0})
        self.assertEqual([
            {'input': 'coats', 'problem': 'invalid',
             'message': 'At least one coat', 'default': 1},
            {'input': None, 'problem': 'confirm',
             'message': 'Paint the wall red?',
             'preview': '0 coat(s) of red'}], outcome.issues)

    def test_constraints_before_prepare(self):
        with patch.object(PaintCommand, 'prepare') as prepare:
            self.perform('paint', {'colour': 'pink'})
        prepare.assert_not_called()

    def test_by_name(self):
        outcome = self.perform('pick', {'fruit': 'bananas'})
        self.assertEqual('confirm', outcome.issues[0]['problem'])

    def test_by_name_confirmed(self):
        outcome = self.perform('pick', {'fruit': 'bananas'}, confirm=True)
        self.assertEqual(Ok('Yummy bananas', 'Took bananas', []), outcome)

    def test_prepare_invalid(self):
        outcome = self.perform('pick', {'fruit': 'kiwis'})
        self.assertEqual([{'input': 'fruit', 'problem': 'invalid',
                           'message': 'No kiwis in the basket',
                           'choices': ['apples', 'bananas', 'cherries']}],
                         outcome.issues)

    def test_out_of_range_position_is_needs(self):
        # No selection was made by position, so the issue is plain needs
        outcome = self.perform('pick', {'fruit': '9'})
        self.assertEqual('invalid', outcome.issues[0]['problem'])


class TestNoSideEffects(PerformTestCase):

    def test_needs_doesnt_execute(self):
        with patch.object(PaintCommand, 'execute') as execute:
            outcome = self.perform('paint', {'colour': 'red'})
        execute.assert_not_called()
        self.assertEqual([], outcome.messages)

    def test_constraint_needs_doesnt_execute(self):
        with patch.object(PaintCommand, 'execute') as execute:
            self.perform('paint', {'colour': 'pink'})
        execute.assert_not_called()

    def test_incomplete_doesnt_execute(self):
        with patch.object(PickCommand, 'execute') as execute:
            with self.assertRaises(Incomplete):
                self.perform('pick')
        execute.assert_not_called()

    def test_hidden_issues_doesnt_execute(self):
        # perform() reads the recorded issues, not the public property, so
        # a subclass attribute named issues can't make it run execute()
        with patch.object(PaintCommand, 'issues', [], create=True), \
                patch.object(PaintCommand, 'execute') as execute:
            outcome = self.perform('paint', {'colour': 'red'})
        execute.assert_not_called()
        self.assertEqual('confirm', outcome.issues[0]['problem'])

    def test_nothing_printed(self):
        with self.patchout() as o, self.patcherr() as e:
            self.perform('paint', {'colour': 'red'})
        o.seek(0)
        e.seek(0)
        self.assertEqual('', o.read() + e.read())


class TestPositionRule(PerformTestCase):

    def test_default_position(self):
        with self.assertRaises(Incomplete) as context:
            self.perform('pick')
        error = context.exception
        self.assertEqual(-32001, error.code)
        self.assertEqual(
            "Selected by position; resubmit with fruit 'apples'",
            error.message)
        self.assertEqual([{'input': None, 'problem': 'confirm',
                           'message': 'Take the apples?',
                           'preview': 'apples'}], error.data['issues'])
        assert_valid(self, 'error-incomplete.json', error.data)

    def test_number(self):
        with self.assertRaises(Incomplete) as context:
            self.perform('pick', {'fruit': '2'})
        self.assertIn('bananas', context.exception.message)

    def test_positional_with_everything_runs(self):
        outcome = self.perform('pick', {'fruit': '2'}, confirm=True)
        self.assertEqual('Yummy bananas', outcome.result)

    def test_default_message(self):
        class Command(WizCommand):
            pass
        command = Command()
        command.by_position()
        self.assertIn('stable', command._by_position)

    def test_cli_gets_needs(self):
        outcome = self.perform('pick', cli=True)
        self.assertIsInstance(outcome, Needs)


class TestErrors(PerformTestCase):

    def test_failed_execute(self):
        with self.assertRaises(Failed) as context:
            self.perform('error')
        error = context.exception
        self.assertEqual(-32002, error.code)
        self.assertEqual({'phase': 'execute', 'type': 'ZeroDivisionError',
                          'messages': ['About to divide']}, error.data)
        self.assertIsInstance(error.__cause__, ZeroDivisionError)
        assert_valid(self, 'error-failed.json', error.data)

    def test_failed_prepare(self):
        with patch.object(PaintCommand, 'prepare',
                          side_effect=KeyError('wall')):
            with self.assertRaises(Failed) as context:
                self.perform('paint', {'colour': 'red'})
        self.assertEqual('prepare', context.exception.phase)
        self.assertEqual('KeyError', context.exception.type)

    def test_failed_from_system_exit(self):
        with patch.object(PaintCommand, 'prepare',
                          side_effect=SystemExit(3)):
            with self.assertRaises(Failed) as context:
                self.perform('paint', {'colour': 'red'})
        self.assertEqual('prepare', context.exception.phase)
        self.assertEqual('SystemExit', context.exception.type)
        self.assertIsInstance(context.exception.__cause__, SystemExit)

    def test_system_exit_on_cli(self):
        with patch.object(SingCommand, 'execute', side_effect=SystemExit(3)):
            with self.assertRaises(SystemExit) as context:
                self.perform('sing', cli=True)
        self.assertEqual(3, context.exception.code)

    def test_cancelled_command(self):
        with self.assertRaises(Cancelled) as context:
            self.perform('eat', {'fruit': 'nothing'})
        self.assertEqual(-32003, context.exception.code)
        self.assertEqual('Sad', context.exception.message)
        assert_valid(self, 'error-cancelled.json', context.exception.data)

    def test_cancelled_app(self):
        with self.assertRaises(Cancelled) as context:
            self.perform('eat', {'fruit': 'everything'})
        self.assertEqual('Disappointed', context.exception.message)

    def test_interactive(self):
        with patch.object(EditCommand, 'execute') as execute:
            with self.assertRaises(Interactive) as context:
                self.perform('edit')
        execute.assert_not_called()
        self.assertEqual(-32004, context.exception.code)
        assert_valid(self, 'error-interactive.json',
                     context.exception.data)
        self.assertEqual({'code': -32004,
                          'message': 'edit needs a person at a terminal',
                          'data': {'messages': []}},
                         context.exception.as_dict())

    def test_interactive_on_cli(self):
        self.assertEqual('Edited', self.perform('edit', cli=True).result)

    def test_interactive_inherited(self):
        class Subclass(EditCommand):
            pass
        self.assertTrue(Subclass.interactive)
        self.assertFalse(SingCommand.interactive)

    def test_unknown_command(self):
        with self.assertRaises(InvalidParams) as context:
            self.perform('frobnicate')
        self.assertEqual({'code': -32602,
                          'message': 'Unknown command: frobnicate'},
                         context.exception.as_dict())

    def test_inputs_not_object(self):
        with self.assertRaises(InvalidParams):
            self.perform('sing', ['yo'])

    def test_unknown_input(self):
        with self.assertRaises(InvalidParams) as context:
            self.perform('sing', {'tune': 'yo'})
        self.assertIn('tune', context.exception.message)


class TestCommandMethods(WizLibTestCase):

    class Command(WizCommand):
        confirms = True
        queue_name: str = Input(name='queue')

    def test_need_maps_attr_to_name(self):
        command = self.Command()
        command.need('queue_name', 'missing', 'Queue')
        self.assertEqual('queue', command.issues[0]['input'])

    def test_need_other_name(self):
        command = self.Command()
        command.need('queue', 'invalid', 'Nope', choices=('a',))
        self.assertEqual({'input': 'queue', 'problem': 'invalid',
                          'message': 'Nope', 'choices': ['a']},
                         command.issues[0])

    def test_need_bad_problem(self):
        for problem in ['confirm', 'wrong']:
            with self.assertRaises(ValueError):
                self.Command().need('queue', problem, 'x')

    def test_confirm_returns(self):
        command = self.Command()
        self.assertFalse(command.confirm('Sure?'))
        self.assertEqual([{'input': None, 'problem': 'confirm',
                           'message': 'Sure?'}], command.issues)
        command = self.Command()
        command.confirmed = True
        self.assertTrue(command.confirm('Sure?', preview='x'))
        self.assertEqual([], command.issues)

    def test_confirm_needs_confirms(self):
        class Command(WizCommand):
            pass
        with self.assertRaisesRegex(TypeError, 'confirms = True'):
            Command().confirm('Sure?')

    def test_confirms_inherited(self):
        class Subclass(PaintCommand):
            pass
        self.assertTrue(Subclass.confirms)
        self.assertFalse(SingCommand.confirms)


class TestReservedNames(WizLibTestCase):

    def test_input_hiding_member(self):
        for attr in ['issues', 'confirm', 'confirmed', 'need', 'prepare',
                     'by_position', 'execute', 'provided', 'app', 'status',
                     'interactive', 'confirms', 'name']:
            with self.subTest(attr), \
                    self.assertRaisesRegex(TypeError, f"hides.*'{attr}'"):
                type('Command', (WizCommand,),
                     {attr: Input(), '__annotations__': {attr: str}})

    def test_inherited_input_hiding_member(self):
        with self.assertRaises(TypeError):
            class Command(SingCommand):
                issues: list[str] = Input()

    def test_external_name_allowed(self):
        class Command(WizCommand):
            confirms = True
            issue_list: list[str] = Input(name='issues')
            confirm_text: str = Input(name='confirm')
        attrs, issues = check_inputs(Command, {'issues': ['a']})
        command = Command(**attrs)
        command.confirm('Sure?')
        self.assertEqual(['a'], command.issue_list)
        self.assertEqual('confirm', command.issues[0]['problem'])

    def test_handle_vals_refused(self):
        with self.assertRaisesRegex(TypeError, 'prepare'):
            class Command(WizCommand):
                def handle_vals(self):
                    pass


class TestCheckInputs(WizLibTestCase):

    class Command(WizCommand):
        count: int = Input()
        ratio: float = Input()
        flag: bool = Input()
        tags: list[str] = Input(choices=['a', 'b'])
        numbers: list[int] = Input()
        items: list[str] = Input(required=True, default=['x'])
        source: str = Input(choices=lambda app: app.sources)

    def check(self, values, app=None):
        return check_inputs(self.Command, {'items': ['i'], **values}, app)

    def test_types(self):
        attrs, issues = self.check(
            {'count': 2, 'ratio': 1, 'flag': False, 'numbers': [1, 2]})
        self.assertEqual([], issues)
        self.assertEqual(1.0, attrs['ratio'])
        self.assertIsInstance(attrs['ratio'], float)
        self.assertIs(False, attrs['flag'])

    def test_bool_is_not_int(self):
        _, issues = self.check({'count': True})
        self.assertEqual("True is not an integer", issues[0]['message'])

    def test_int_is_not_bool(self):
        _, issues = self.check({'flag': 1})
        self.assertEqual("1 is not true or false", issues[0]['message'])

    def test_not_a_list(self):
        _, issues = self.check({'numbers': 3})
        self.assertEqual("3 is not a list", issues[0]['message'])

    def test_list_item(self):
        _, issues = self.check({'numbers': [1, 'two']})
        self.assertEqual("'two' is not an integer", issues[0]['message'])

    def test_list_choices(self):
        _, issues = self.check({'tags': ['a', 'c']})
        self.assertEqual("'c' is not one of a, b", issues[0]['message'])

    def test_callable_choices(self):
        class App:
            sources = ['web']
        self.assertEqual([], self.check({'source': 'web'}, App())[1])
        self.assertEqual('invalid',
                         self.check({'source': 'tv'}, App())[1][0]['problem'])

    def test_required_empty_list(self):
        _, issues = check_inputs(self.Command, {'items': []})
        self.assertEqual({'input': 'items', 'problem': 'missing',
                          'message': 'items', 'default': ['x']}, issues[0])

    def test_unknown(self):
        with self.assertRaises(KeyError):
            self.check({'nope': 1})


class TestCLI(WizLibTestCase):

    def test_needs_exits_2(self):
        with self.patchout() as o, self.patcherr() as e, \
                self.assertRaises(SystemExit) as context:
            DummyApp.start('paint', 'red', '-n', '0')
        self.assertEqual(2, context.exception.code)
        o.seek(0)
        e.seek(0)
        self.assertEqual('', o.read())
        self.assertEqual('invalid coats: At least one coat\n' +
                         'confirm: Paint the wall red?\n' +
                         '  0 coat(s) of red\n', e.read())

    def test_needs_choices(self):
        with self.patcherr() as e, self.assertRaises(SystemExit):
            DummyApp.start('pick', 'kiwis')
        e.seek(0)
        self.assertIn('invalid fruit: No kiwis in the basket ' +
                      '(choices: apples, bananas, cherries)', e.read())

    def test_position_on_cli_exits_2(self):
        with self.patcherr() as e, self.assertRaises(SystemExit) as context:
            DummyApp.start('pick')
        self.assertEqual(2, context.exception.code)
        e.seek(0)
        self.assertIn('confirm: Take the apples?', e.read())

    def test_interactive_runs(self):
        with self.patchout() as o:
            DummyApp.start('edit', debug=True)
        o.seek(0)
        self.assertEqual('Edited', o.read())

    def test_status(self):
        with self.patchout(), self.patcherr() as e, \
                patch.object(PickCommand, 'confirm'):
            DummyApp.start('pick', 'cherries', debug=True)
        e.seek(0)
        self.assertIn('Took cherries', e.read())

    def test_run_returns_status(self):
        with self.patcherr():
            self.assertEqual(2, DummyApp().parse_run('talk'))
        with self.patchout():
            self.assertEqual(0, DummyApp().parse_run('talk', 'cheese'))

    def test_failed_not_debug(self):
        with self.patcherr() as e, self.assertRaises(SystemExit) as context:
            DummyApp.start('error')
        self.assertEqual(1, context.exception.code)
        e.seek(0)
        self.assertIn('ZeroDivisionError: division by zero', e.read())

    def test_command_inputs(self):
        vals = vars(DummyApp.parser.parse_args(['paint', 'red']))
        self.assertEqual({'colour': 'red'},
                         command_inputs(PaintCommand, vals))

    def test_command_inputs_required_default(self):
        class Command(WizCommand):
            thing: str = Input('x', required=True)
        self.assertEqual({'thing': 'x'},
                         command_inputs(Command, {'thing': 'x'}))

    def test_command_class_by_key(self):
        with patch.object(SingCommand, 'key', 's', create=True):
            self.assertIs(SingCommand, command_class(DummyCommand, 's'))
        self.assertIsNone(command_class(DummyCommand, 'zzz'))

    def test_unknown_command(self):
        with self.assertRaises(Exception) as context:
            DummyApp().run(command='zzz')
        self.assertIn('Unknown command zzz', str(context.exception))
