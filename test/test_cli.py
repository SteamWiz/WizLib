from argparse import ArgumentError
import typing

from wizlib.cli import RED
from wizlib.cli import add_inputs
from wizlib.cli import description
from wizlib.command import WizCommand
from wizlib.config_handler import ConfigHandler
from wizlib.handler import Handler
from wizlib.inputs import NO_INPUT
from wizlib.inputs import Input
from wizlib.parser import WizParser
from wizlib.stream_handler import StreamHandler
from wizlib.test_case import WizLibTestCase
from wizlib.ui_handler import UIHandler

from test.dummy import DummyApp


def parser(cls):
    result = WizParser(prog='test', description=description(cls))
    add_inputs(result, cls)
    return result


def parse(cls, *args):
    return vars(parser(cls).parse_args(args))


def help_text(cls):
    return parser(cls).parse_args(['--help']).help


class TypesCommand(WizCommand):
    s: str = Input()
    i: int = Input()
    f: float = Input()
    b: bool = Input()


class ListCommand(WizCommand):
    tags: list[str] = Input(short='t')
    counts: list[int] = Input()
    flags: typing.List[bool] = Input()
    items: list[str] = Input(positional=True)


class ChoicesCommand(WizCommand):
    state: str = Input(choices=['todo', 'done'])
    tags: list[str] = Input(choices=['a', 'b'])
    source: str = Input(choices=lambda app: app.sources)
    which: str = Input(positional=True, choices=['x', 'y'])


class DefaultsCommand(WizCommand):
    s: str = Input('tasks')
    i: int = Input(3)
    b: bool = Input(True)
    p: str = Input('yum', positional=True)


class HelpCommand(WizCommand):
    """Do the thing

    At length."""

    queue_name: str = Input(name='queue', short='q', help='Queue to work on')
    item: str = Input(positional=True, help='The item to work on')


class RequiredCommand(WizCommand):
    queue: str = Input(required=True)
    markup: str = Input(positional=True, required=True)


class RequiredListCommand(WizCommand):
    items: list[str] = Input(positional=True, required=True)


class LabelCommand(WizCommand):
    queue: str = Input(required=True, label='Queue')
    markup: str = Input(positional=True, required=True, label='Item')


class LabelListCommand(WizCommand):
    items: list[str] = Input(positional=True, required=True, label='Items')


class GroupCommand(WizCommand):
    first: bool = Input(group='which')
    last: bool = Input(group='which')
    nth: int = Input(group='which')
    alone: bool = Input(group='lonely')


class DroppedCommand(HelpCommand):
    queue_name = NO_INPUT


class PositionalFlagCommand(WizCommand):
    b: bool = Input(positional=True)


class TestRendering(WizLibTestCase):

    # str, int, float: type= as needed

    def test_str(self):
        self.assertEqual('x', parse(TypesCommand, '--s', 'x')['s'])

    def test_int(self):
        self.assertEqual(3, parse(TypesCommand, '--i', '3')['i'])

    def test_int_invalid(self):
        with self.assertRaises(ArgumentError):
            parse(TypesCommand, '--i', 'x')

    def test_float(self):
        self.assertEqual(1.5, parse(TypesCommand, '--f', '1.5')['f'])

    def test_unset_values_are_none(self):
        self.assertEqual({'s': None, 'i': None, 'f': None, 'b': None},
                         parse(TypesCommand))

    # bool: store_true

    def test_bool_given(self):
        self.assertIs(True, parse(TypesCommand, '--b')['b'])

    def test_bool_takes_no_value(self):
        with self.assertRaises(ArgumentError):
            parse(TypesCommand, '--b', 'yes')

    def test_bool_positional_refused(self):
        with self.assertRaises(TypeError):
            parser(PositionalFlagCommand)

    # list[T]: nargs='*' (positional) or append (option)

    def test_list_positional(self):
        self.assertEqual(['a', 'b'], parse(ListCommand, 'a', 'b')['items'])

    def test_list_positional_empty(self):
        self.assertFalse(parse(ListCommand)['items'])

    def test_list_option_append(self):
        vals = parse(ListCommand, '-t', 'a', '--tags', 'b')
        self.assertEqual(['a', 'b'], vals['tags'])

    def test_list_option_typed(self):
        vals = parse(ListCommand, '--counts', '1', '--counts', '2')
        self.assertEqual([1, 2], vals['counts'])

    def test_list_of_bool(self):
        vals = parse(ListCommand, '--flags', 'yes', '--flags', 'False')
        self.assertEqual([True, False], vals['flags'])

    def test_list_of_bool_invalid(self):
        with self.assertRaises(ArgumentError):
            parse(ListCommand, '--flags', 'maybe')

    def test_list_option_unset(self):
        self.assertIsNone(parse(ListCommand)['tags'])

    # choices=

    def test_choices(self):
        self.assertEqual('done', parse(ChoicesCommand, '--state', 'done',
                                       'x')['state'])

    def test_choices_invalid(self):
        with self.assertRaises(ArgumentError):
            parse(ChoicesCommand, '--state', 'plan', 'x')

    def test_choices_list_items(self):
        with self.assertRaises(ArgumentError):
            parse(ChoicesCommand, '--tags', 'a', '--tags', 'c', 'x')

    def test_choices_positional(self):
        with self.assertRaises(ArgumentError):
            parse(ChoicesCommand, 'z')

    def test_callable_choices_not_checked(self):
        vals = parse(ChoicesCommand, '--source', 'anything', 'x')
        self.assertEqual('anything', vals['source'])

    # default=

    def test_defaults(self):
        self.assertEqual({'s': 'tasks', 'i': 3, 'b': True, 'p': 'yum'},
                         parse(DefaultsCommand))

    def test_defaults_overridden(self):
        vals = parse(DefaultsCommand, '--s', 'plans', '--i', '4', 'yo')
        self.assertEqual(('plans', 4, 'yo'), (vals['s'], vals['i'], vals['p']))

    # help=, names, and the docstring as description

    def test_help_shows_input_help(self):
        text = help_text(HelpCommand)
        self.assertIn('Queue to work on', text)
        self.assertIn('The item to work on', text)

    def test_help_shows_names(self):
        text = help_text(HelpCommand)
        # Python 3.13 argparse shows the metavar once ('--queue, -q QUEUE')
        self.assertRegex(text, r'--queue( QUEUE)?, -q QUEUE')
        self.assertIn('[item]', text)
        self.assertNotIn('queue_name', text)

    def test_help_shows_docstring(self):
        text = help_text(HelpCommand)
        self.assertIn('Do the thing', text)
        self.assertIn('At length.', text)

    def test_name_and_short(self):
        vals = parse(HelpCommand, '-q', 'plans')
        self.assertEqual('plans', vals['queue_name'])
        self.assertEqual('plans', parse(HelpCommand, '--queue',
                                        'plans')['queue_name'])

    def test_no_input_dropped(self):
        self.assertEqual({'item': None}, parse(DroppedCommand))
        with self.assertRaises(ArgumentError):
            parse(DroppedCommand, '--queue', 'plans')

    def test_description_not_inherited(self):
        self.assertIsNone(description(DroppedCommand))
        self.assertIsNone(description(None))

    # required=True

    def test_required_given(self):
        vals = parse(RequiredCommand, '--queue', 'q', 'm')
        self.assertEqual(('q', 'm'), (vals['queue'], vals['markup']))

    def test_required_option_missing(self):
        with self.assertRaises(ArgumentError):
            parse(RequiredCommand, 'm')

    def test_required_positional_missing(self):
        with self.assertRaises(ArgumentError):
            parse(RequiredCommand, '--queue', 'q')

    def test_required_list_missing(self):
        with self.assertRaises(ArgumentError):
            parse(RequiredListCommand)

    def test_required_list_given(self):
        self.assertEqual(['a'], parse(RequiredListCommand, 'a')['items'])

    # required=True with a label: optional, so a person can be asked

    def test_label_makes_optional(self):
        self.assertEqual({'queue': None, 'markup': None},
                         parse(LabelCommand))

    def test_label_given(self):
        vals = parse(LabelCommand, '--queue', 'q', 'm')
        self.assertEqual(('q', 'm'), (vals['queue'], vals['markup']))

    def test_label_list_optional(self):
        self.assertFalse(parse(LabelListCommand)['items'])
        self.assertEqual(['a', 'b'],
                         parse(LabelListCommand, 'a', 'b')['items'])

    # group=: mutually exclusive

    def test_group_one_given(self):
        self.assertEqual(2, parse(GroupCommand, '--nth', '2')['nth'])

    def test_group_exclusive(self):
        with self.assertRaises(ArgumentError):
            parse(GroupCommand, '--first', '--last')

    def test_group_of_one_excludes_nothing(self):
        vals = parse(GroupCommand, '--first', '--alone')
        self.assertTrue(vals['first'] and vals['alone'])


class TestApp(WizLibTestCase):

    def setUp(self):
        super().setUp()
        DummyApp.initialize()

    def test_command_help_shows_docstring(self):
        text = DummyApp.parser.parse_args(['draw', '--help']).help
        self.assertIn('Draw a curve', text)
        self.assertIn("overlaps with the app's -c", text)
        self.assertIn('Kind of curve to draw', text)

    def test_app_help_shows_summary(self):
        text = DummyApp.parser.parse_args(['--help']).help
        self.assertIn('Draw a curve', text)
        self.assertNotIn('overlaps', text)

    def test_help_command(self):
        with self.patchout() as o:
            DummyApp.start('sing', '--help', debug=True)
        o.seek(0)
        text = o.read()
        self.assertIn('Sing a song', text)
        self.assertIn('The song to sing', text)

    def test_handler_options(self):
        vals = vars(DummyApp.parser.parse_args(
            ['-c', 'x.yml', '-s', 'in.txt', '-u', 'shell', 'error']))
        self.assertEqual(('x.yml', 'in.txt', 'shell'),
                         (vals['config'], vals['stream'], vals['ui']))

    def test_handler_option_help(self):
        text = DummyApp.parser.parse_args(['--help']).help
        self.assertIn('Path to a YAML config file', text)
        self.assertRegex(text, r'--ui( UI)?, -u UI')

    def test_handler_defaults(self):
        vals = vars(DummyApp.parser.parse_args(['error']))
        self.assertEqual((None, None, 'shell'),
                         (vals['config'], vals['stream'], vals['ui']))

    def test_handler_option_declared(self):
        self.assertEqual('shell', UIHandler.option_default())
        self.assertEqual('c', ConfigHandler.option().short)
        self.assertEqual('s', StreamHandler.option().short)

    def test_handler_without_option(self):
        class PlainHandler(Handler):
            name = 'plain'
        self.assertIsNone(PlainHandler.option())
        self.assertIsNone(PlainHandler.option_default())

    def test_no_add_args(self):
        self.assertFalse(hasattr(WizCommand, 'add_args'))
        self.assertFalse(hasattr(Handler, 'add_args'))

    def test_required_labelled_given(self):
        with self.patchout() as o:
            DummyApp.start('talk', 'weather', debug=True)
        o.seek(0)
        self.assertIn('You said "weather"', o.read())


class TestUsageErrors(WizLibTestCase):
    """Arguments that don't parse: one line to stderr, exit status 2, no
    traceback (even with debug), and the command doesn't run"""

    def usage_error(self, *args, debug=False):
        with self.patchout() as o, self.patcherr() as e, \
                self.assertRaises(SystemExit) as exit:
            DummyApp.start(*args, debug=debug)
        self.assertEqual(2, exit.exception.code)
        o.seek(0)
        e.seek(0)
        out, err = o.read(), e.read()
        self.assertEqual('', out)
        self.assertEqual(1, len(err.splitlines()), err)
        self.assertTrue(err.startswith('dummy: error: '), err)
        self.assertNotIn('Traceback', err)
        self.assertNotIn(RED, err)
        return out, err

    def test_unknown_command(self):
        out, err = self.usage_error('frobnicate')
        self.assertIn("invalid choice: 'frobnicate'", err)

    def test_unknown_command_not_a_default_input(self):
        # Without a default command, 'slowly' isn't the drive command's speed
        out, err = self.usage_error('slowly')
        self.assertIn("'slowly'", err)

    def test_unknown_command_debug(self):
        out, err = self.usage_error('frobnicate', debug=True)
        self.assertIn("'frobnicate'", err)

    def test_unknown_command_after_app_option(self):
        out, err = self.usage_error('--ui', 'shell', 'frobnicate')
        self.assertIn("'frobnicate'", err)

    def test_extra_with_no_positionals(self):
        out, err = self.usage_error('error', 'extra')
        self.assertIn('unrecognized arguments: extra', err)

    def test_extra_after_positional(self):
        out, err = self.usage_error('sing', 'la', 'extra')
        self.assertIn('unrecognized arguments: extra', err)

    def test_extra_after_list_positional(self):
        # The list takes the positionals together; more after an option are
        # left over
        out, err = self.usage_error('count', 'apple', '-b', 'pantry',
                                    'pear')
        self.assertIn('unrecognized arguments: pear', err)

    def test_extra_repeated_command(self):
        # The command line repeated: the second 'sing' is the song, and the
        # rest is left over
        out, err = self.usage_error('sing', 'la', 'sing', 'la', debug=True)
        self.assertIn('unrecognized arguments: sing la', err)

    def test_unknown_option(self):
        out, err = self.usage_error('sing', '--loudly')
        self.assertIn('unrecognized arguments: --loudly', err)

    def test_invalid_value(self):
        out, err = self.usage_error('math', '--value', 'lots')
        self.assertIn('argument --value', err)

    def test_list_positional_takes_positionals(self):
        # Valid commands are unchanged: the list takes the positionals
        # before and after an option, as long as they're together
        with self.patchout() as o:
            DummyApp.start('count', '-b', 'pantry', 'apple', 'pear')
        o.seek(0)
        self.assertEqual('2 fruit(s) in the pantry basket', o.read())

    def test_parse_args_still_raises(self):
        DummyApp.initialize()
        with self.assertRaises(ArgumentError):
            DummyApp.parser.parse_args(['frobnicate'])
        with self.assertRaises(ArgumentError):
            DummyApp.parser.parse_args(['sing', 'la', 'extra'])


class RestCommand(WizCommand):
    """Run another program"""

    opt: str = Input(short='o', help='An option of the command')
    program: str = Input(name='app', positional=True, help='The program')
    args: list[str] = Input(rest=True, help='Arguments for the program')


class OnlyRestCommand(WizCommand):
    opt: str = Input(short='o')
    args: list[str] = Input(rest=True)


class RequiredRestCommand(WizCommand):
    program: str = Input(name='app', positional=True, required=True)
    args: list[str] = Input(rest=True, required=True)


class TestRestRendering(WizLibTestCase):
    """A rest input (rest=True) takes the rest of the command line as is"""

    def rest(self, cls, *args):
        vals = parse(cls, *args)
        return vals.get('program'), vals['args'], vals.get('opt')

    def test_options_after_app(self):
        self.assertEqual(('busy', ['--config', 'x', '-v'], None),
                         self.rest(RestCommand, 'busy', '--config', 'x',
                                   '-v'))

    def test_nothing_after_app(self):
        self.assertEqual(('busy', [], None), self.rest(RestCommand, 'busy'))

    def test_nothing_at_all(self):
        self.assertEqual((None, [], None), self.rest(RestCommand))

    def test_own_options_before_app(self):
        self.assertEqual(('busy', ['--config', 'x'], '1'),
                         self.rest(RestCommand, '--opt', '1', 'busy',
                                   '--config', 'x'))

    def test_own_option_after_app_goes_to_rest(self):
        self.assertEqual(('busy', ['--opt', '2', '-o', '3'], '1'),
                         self.rest(RestCommand, '-o', '1', 'busy', '--opt',
                                   '2', '-o', '3'))

    def test_help_after_app_goes_to_rest(self):
        self.assertEqual(('busy', ['--help'], None),
                         self.rest(RestCommand, 'busy', '--help'))

    def test_double_dash_after_app_kept(self):
        self.assertEqual(('busy', ['--', 'x'], None),
                         self.rest(RestCommand, 'busy', '--', 'x'))
        self.assertEqual(('busy', ['--'], None),
                         self.rest(RestCommand, 'busy', '--'))
        self.assertEqual(('busy', ['x', '--', '-y'], None),
                         self.rest(RestCommand, 'busy', 'x', '--', '-y'))
        self.assertEqual(('busy', ['-o', '3', '--', '--', 'z'], None),
                         self.rest(RestCommand, 'busy', '-o', '3', '--',
                                   '--', 'z'))

    def test_double_dash_before_app_ends_options(self):
        self.assertEqual(('-o', ['x'], '1'),
                         self.rest(RestCommand, '-o', '1', '--', '-o', 'x'))
        self.assertEqual((None, [], None), self.rest(RestCommand, '--'))

    def test_only_rest(self):
        self.assertEqual((None, ['x', '-o', '2'], '1'),
                         self.rest(OnlyRestCommand, '-o', '1', 'x', '-o',
                                   '2'))
        self.assertEqual((None, [], None), self.rest(OnlyRestCommand))

    def test_only_rest_double_dash_ends_options(self):
        self.assertEqual((None, ['--config', 'x'], None),
                         self.rest(OnlyRestCommand, '--', '--config', 'x'))
        self.assertEqual((None, ['--', 'x'], None),
                         self.rest(OnlyRestCommand, '--', '--', 'x'))
        self.assertEqual((None, ['x', '--'], None),
                         self.rest(OnlyRestCommand, 'x', '--'))

    def test_only_rest_unknown_option_first(self):
        # The rest starts at the first argument that isn't the command's
        # own option; an unknown option before it is an error, as usual
        with self.assertRaises(ArgumentError):
            parse(OnlyRestCommand, '--config', 'x')

    def test_required_rest_not_required_by_parser(self):
        # Missing is reported by the declared constraints, not argparse
        self.assertEqual(('busy', [], None),
                         self.rest(RequiredRestCommand, 'busy'))

    def test_help_usage_and_listing(self):
        text = help_text(RestCommand)
        usage = text.split('\n\n')[0]
        self.assertTrue(usage.rstrip().endswith('[app] [args ...]'), usage)
        self.assertRegex(text, r'\n  args +Arguments for the program')
        self.assertRegex(text, r'\n  app +The program')

    def test_usage_required_app(self):
        usage = parser(RequiredRestCommand).format_usage()
        self.assertTrue(usage.rstrip().endswith('app [args ...]'), usage)

    def test_missing_required_app_names_only_app(self):
        with self.assertRaisesRegex(ArgumentError, r'required: app$'):
            parse(RequiredRestCommand)


class LocalCommand(WizCommand):
    _family_imported = True


class TwoRestCommand(LocalCommand):
    name = 'tworest'
    a: list[str] = Input(rest=True)
    b: list[str] = Input(rest=True)


class LocalApp(DummyApp):
    base = LocalCommand
    name = 'local'


class RestHandler(Handler):
    name = 'rest'
    rest: list[str] = Input(rest=True)


class TestRestErrors(WizLibTestCase):
    """A misplaced rest input fails when the app starts, whatever the
    command line"""

    def test_initialize(self):
        with self.assertRaisesRegex(TypeError, 'two rest inputs'):
            from wizlib.cli import initialize
            initialize(LocalApp)

    def test_start(self):
        for args in [(), ('--help',), ('tworest',)]:
            with self.subTest(args=args):
                with self.patcherr() as e, \
                        self.assertRaises(SystemExit) as exit:
                    LocalApp.start(*args)
                self.assertEqual(1, exit.exception.code)
                e.seek(0)
                self.assertIn('TypeError', e.read())

    def test_handler_rest_refused(self):
        class RestApp(DummyApp):
            handlers = DummyApp.handlers + [RestHandler]
        with self.assertRaisesRegex(TypeError, "only a command's"):
            RestApp.initialize()


class TestRestApp(WizLibTestCase):
    """The rest of the command line, through the whole app"""

    def start(self, *args):
        with self.patchout() as o:
            DummyApp.start(*args, debug=True)
        o.seek(0)
        return o.read()

    def test_options_after_app(self):
        self.assertEqual("busy ['--config', 'x', '-v'] x1",
                         self.start('wrap', 'busy', '--config', 'x', '-v'))

    def test_nothing_after_app(self):
        self.assertEqual("busy [] x1", self.start('wrap', 'busy'))

    def test_own_option_before_app(self):
        self.assertEqual("busy ['--config', 'x', '-t', '3'] x2",
                         self.start('wrap', '--times', '2', 'busy',
                                    '--config', 'x', '-t', '3'))

    def test_app_options_before_command(self):
        self.assertEqual("busy ['-u', 'x'] x1",
                         self.start('-u', 'shell', 'wrap', 'busy', '-u', 'x'))

    def test_double_dash(self):
        self.assertEqual("busy ['--', '-v'] x1",
                         self.start('wrap', 'busy', '--', '-v'))

    def test_help(self):
        text = self.start('wrap', '--help')
        self.assertIn('[--times TIMES] [app] [args ...]', text)
        self.assertIn('Arguments for the program', text)
