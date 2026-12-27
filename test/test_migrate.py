from argparse import Action
from io import StringIO
from pathlib import Path
import subprocess
import sys
import typing
from unittest import TestCase
from unittest.mock import patch

from wizlib.cli import add_inputs
from wizlib.command import WizCommand
from wizlib.handler import Handler
from wizlib.inputs import Input
from wizlib.inputs import inputs
from wizlib.migrate import LegacyCommands
from wizlib.migrate import Migration
from wizlib.migrate import Spec
from wizlib.migrate import load
from wizlib.migrate import main
from wizlib.migrate import migrate
from wizlib.migrate import parse
from wizlib.migrate import same
from wizlib.migrate import samples
from wizlib.migrate import wrap
from wizlib.parser import WizParser
from wizlib.ui_handler import UIHandler

from test.migrate_app import LevelHandler
from test.migrate_app import MoodHandler
from test.migrate_app import OldApp
from test.migrate_app.command import CollectionCommand
from test.migrate_app.command import OldCommand
from test.migrate_app.command import QueueCommand
from test.migrate_app.command.add_command import AddCommand
from test.migrate_app.command.drive_command import DriveCommand
from test.migrate_app.command.math_command import MathCommand
from test.migrate_app.command.show_command import ArchiveCommand
from test.migrate_app.command.show_command import ShowCommand
from test.migrate_app.command.view_command import ViewCommand

ROOT = Path(__file__).parent.parent


# Classes the declarations can't fully express, for the warnings

class LoudAction(Action):

    def __call__(self, parser, namespace, values, option_string=None):
        setattr(namespace, self.dest, 'LOUD')


class OddCommand(WizCommand):

    @classmethod
    def add_args(cls, parser):
        parser.add_argument('--queue', '-q', nargs='?', default='tasks')
        parser.add_argument('--loud', action=LoudAction, nargs=0)


class OddChildCommand(OddCommand):
    """Inherits the odd arguments without changing them"""


class OddGrandchildCommand(OddChildCommand):

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        parser.add_argument('--more', action='store_true')


class AllOddCommand(WizCommand):

    @classmethod
    def add_args(cls, parser):
        parser.add_argument('--off', action='store_false')
        parser.add_argument('--const', action='store_const', const=1)
        parser.add_argument('--more', action='append_const', const=1)
        parser.add_argument('--many', action='count')
        parser.add_argument('--ext', action='extend', nargs='+')
        parser.add_argument('--yes', action=__import__(
            'argparse').BooleanOptionalAction)
        parser.add_argument('--path', type=Path)
        parser.add_argument('--file', metavar='PATH')
        parser.add_argument('--pair', nargs=2)
        parser.add_argument('--tags', action='append', nargs='+')
        parser.add_argument('-z')
        parser.add_argument('--extra', '--more-extra', '-e', '-E')
        parser.add_argument('--secret', default=__import__(
            'argparse').SUPPRESS)
        parser.add_argument('--hidden', help=__import__('argparse').SUPPRESS)
        parser.add_argument('--first', dest='same')
        parser.add_argument('--second', dest='same')
        group = parser.add_mutually_exclusive_group(required=True)
        group.add_argument('--this', action='store_true')
        group.add_argument('--that', action='store_true')
        parser.set_defaults(func='run')
        parser.add_argument('point', nargs=2)
        parser.add_argument('where', metavar=('A',), nargs='?')
        parser.add_argument('items', action='append')


class PositionalsCommand(WizCommand):

    @classmethod
    def add_args(cls, parser):
        parser.add_argument('source')


class ReorderCommand(PositionalsCommand):
    """Adds a positional before its parent's"""

    @classmethod
    def add_args(cls, parser):
        parser.add_argument('target')
        super().add_args(parser)


class ShadowCommand(WizCommand):

    @classmethod
    def add_args(cls, parser):
        parser.add_argument('--int', type=int)
        parser.add_argument('--count', type=int)
        parser.add_argument('--str', action='append')
        parser.add_argument('file', metavar='FILE')


class ThemedUIHandler(UIHandler):
    """A 4.x subclass of a handler that's already declared"""

    @classmethod
    def add_args(cls, parser):
        parser.add_argument('--ui', '-u', default='shell',
                            help='User interface to use')
        parser.add_argument('--theme')


def by_class(migration):
    return {r.cls: r for r in migration.results.values()}


class TestMigrateApp(TestCase):
    """The codemod on a 4.x-style app (acceptance criterion 1)"""

    @classmethod
    def setUpClass(cls):
        cls.migration = migrate(OldApp)
        cls.results = by_class(cls.migration)

    def source(self, cls):
        return self.results[cls].source

    def test_clean(self):
        self.assertTrue(self.migration.clean, self.migration.text())
        self.assertEqual(self.migration.warnings, [])
        self.assertEqual(self.migration.differences, [])
        self.assertGreater(self.migration.checked, 200)
        self.assertIn('No differences.', self.migration.text())

    def test_every_class(self):
        self.assertEqual(set(self.results), {
            OldCommand, QueueCommand, CollectionCommand, AddCommand,
            ShowCommand, ArchiveCommand, ViewCommand, MathCommand,
            DriveCommand, MoodHandler, LevelHandler})

    def test_parents_first(self):
        order = list(self.migration.results)
        for cls in order:
            for base in cls.__mro__[1:]:
                if base in order:
                    self.assertLess(order.index(base), order.index(cls))

    def test_pasted_declarations_give_the_same_cli(self):
        """Execute the printed output as it is, render each class and parse
        the sample command lines with the old and new parsers"""
        namespace = {'WizCommand': object, 'Handler': object}
        exec(self.migration.text(), namespace)
        checked = 0
        for cls, result in self.results.items():
            new = WizParser(prog='test')
            add_inputs(new, namespace[cls.__name__])
            for argv in samples(result.old_parser, new):
                old_result = parse(result.old_parser, argv)
                new_result = parse(new, argv)
                flags = {a for a, i in inputs(namespace[cls.__name__]).items()
                         if i.type is bool and i.default is None}
                self.assertTrue(same(old_result, new_result, flags),
                                f"{cls.__name__} {argv}: {old_result} " +
                                f"!= {new_result}")
                checked += 1
        self.assertGreater(checked, 200)

    def test_only_differences_from_the_parent(self):
        self.assertEqual(self.source(QueueCommand), '\n'.join([
            "    queue_name: str = Input('tasks', name='queue', short='q',",
            "                            help='Queue to work on')",
            "    filter: list[str] = Input(positional=True, " +
            "help='Items to act on')"]))
        self.assertNotIn('verbose', self.source(QueueCommand))
        self.assertEqual(self.source(ShowCommand), '')
        self.assertIn('    pass', self.migration.text())

    def test_dropped_input(self):
        source = self.source(AddCommand)
        self.assertIn('    filter = NO_INPUT', source)
        self.assertNotIn('queue', source)
        self.assertIn("    markup: str = Input(positional=True, " +
                      "required=True, help='The new item')", source)

    def test_types_choices_groups(self):
        source = self.source(MathCommand)
        for line in [
                "count: int = Input(3, short='n')",
                "ratio: float = Input()",
                "mode: str = Input('sum', choices=['sum', 'max'])",
                "label: str = Input(required=True)",
                "up: bool = Input(group='up')",
                "down: bool = Input(group='up')",
                "op: str = Input(positional=True, required=True, " +
                "choices=['add', 'mul'])",
                "numbers: list[float] = Input(positional=True, " +
                "required=True)"]:
            self.assertIn(f"    {line}\n", source + '\n')

    def test_option_name_and_flag_default(self):
        source = self.source(ViewCommand)
        self.assertIn("dry_run: bool = Input(name='dry-run')", source)
        self.assertIn("top: bool = Input(True)", source)

    def test_default_command_noted(self):
        notes = '\n'.join(self.results[OldCommand].notes)
        self.assertIn("default = 'show' is no longer used", notes)
        self.assertIn('no default command', notes)

    def test_handlers(self):
        self.assertEqual(self.source(MoodHandler),
                         "    mood: str = Input('calm', short='m')")
        self.assertIn('default = ', '\n'.join(self.results[MoodHandler].notes))
        self.assertEqual(
            self.source(LevelHandler),
            "    level: int = Input(1, short='L', help='How loud')")

    # The prototype's lessons (docs/design/app-protocol.md, section 5)

    def test_lesson_subclass_only_change(self):
        """ArchiveCommand changes the choices through cls.states, without
        overriding add_args()"""
        self.assertNotIn('add_args', vars(ArchiveCommand))
        self.assertEqual(
            self.source(ArchiveCommand),
            "    state: str = Input('done', choices=['done', 'archived'])")
        self.assertEqual(
            self.source(CollectionCommand),
            "    state: str = Input('todo', choices=['todo', 'plan'])")

    def test_lesson_flag_defaults(self):
        """A store_true flag is declared with no default (None), not
        argparse's False, and that's a note, not a difference"""
        self.assertEqual(self.source(OldCommand),
                         "    verbose: bool = Input(short='v', " +
                         "help='Say more')")
        self.assertIn('OldCommand.verbose', self.migration.flags)
        self.assertIn('instead of False', self.migration.text())
        new = self.results[OldCommand].new_parser
        self.assertIsNone(new.parse_args([]).verbose)
        self.assertIs(self.results[OldCommand].old_parser.parse_args(
            []).verbose, False)

    def test_lesson_argparse_defaults_not_class_attributes(self):
        source = self.source(DriveCommand)
        self.assertIn("speed: str = Input('fast', positional=True)", source)
        self.assertIn("replaces the class attribute speed = 'lazily'",
                      self.results[DriveCommand].notes[0])
        self.assertIn('pop = False', self.results[AddCommand].notes[0])

    def test_lesson_input_named_list(self):
        source = self.source(ViewCommand)
        self.assertIn("list: bool = Input(short='l', help='One per line')",
                      source)
        self.assertIn("tag: typing.List[str] = Input(short='t', " +
                      "choices=['red', 'green'])", source)
        self.assertIn("width: typing.List[int] = Input()", source)
        self.assertNotIn('list[', source)
        built = self.results[ViewCommand].new_cls
        self.assertEqual(inputs(built)['tag'].type, typing.List[str])

    def test_wizlib_handlers_skipped(self):
        names = {c.__name__ for c in self.results}
        self.assertFalse(names & {'ConfigHandler', 'UIHandler',
                                  'StreamHandler'})


class TestMigrateWarnings(TestCase):
    """Anything that can't be expressed gets a warning naming the class and
    argument (acceptance criterion 2)"""

    def test_optional_option_value(self):
        migration = Migration([OddCommand])
        self.assertIn("OddCommand --queue/-q: an option whose value is " +
                      "optional (nargs='?') can't be expressed; declared " +
                      "as an option that needs a value, so --queue " +
                      "without a value is an error", migration.warnings)
        self.assertIn("OddCommand --loud: custom action LoudAction can't " +
                      "be expressed; left out", migration.warnings)
        self.assertEqual(by_class(migration)[OddCommand].source,
                         "    queue: str = Input('tasks', short='q')")
        self.assertFalse(migration.clean)
        argvs = [d.argv for d in migration.differences]
        self.assertIn(['--queue'], argvs)
        self.assertIn(['-q'], argvs)
        self.assertIn(['--loud'], argvs)
        text = migration.text()
        self.assertIn('# WARNING: OddCommand --queue/-q', text)
        self.assertIn('differences:', text)
        self.assertIn('#     old: ', text)
        self.assertIn('#     new: error: ', text)

    def test_warned_once(self):
        """Subclasses that inherit an odd argument unchanged don't repeat
        the warning"""
        migration = Migration([OddCommand, OddChildCommand,
                               OddGrandchildCommand])
        results = by_class(migration)
        self.assertEqual(len(results[OddCommand].warnings), 2)
        self.assertEqual(results[OddChildCommand].warnings, [])
        self.assertEqual(results[OddGrandchildCommand].warnings, [])
        self.assertEqual(results[OddGrandchildCommand].source,
                         '    more: bool = Input()')

    def test_everything_odd(self):
        migration = Migration([AllOddCommand])
        warnings = '\n'.join(migration.warnings)
        for expected in [
                "--off: action='store_false'",
                "--const: action='store_const'",
                "--more: action='append_const'",
                "--many: action='count'",
                "--ext: action='extend'",
                "--yes/--no-yes: BooleanOptionalAction",
                "--path: type='Path' can't be expressed; declared as str",
                "--file: metavar='PATH'",
                "--pair: nargs=2 on an option",
                "--tags: action='append' with nargs='+'",
                "-z: an option with no long form can't be expressed; " +
                "declared as --z",
                "--extra/--more-extra/-e/-E: more than one long and one " +
                "short option can't be expressed; --more-extra, -E left out",
                "--secret: default=SUPPRESS",
                "--hidden: help=SUPPRESS",
                "--second: a second argument for attribute 'same'",
                "--this/--that: a required mutually exclusive group",
                "func: set_defaults(func='run')",
                "point: nargs=2 can't be expressed",
                "where: metavar=('A',)",
                "items: action='append' with a positional"]:
            self.assertIn(f"AllOddCommand {expected}", warnings)
        source = by_class(migration)[AllOddCommand].source
        self.assertIn("    path: str = Input()", source)
        self.assertIn("    z: str = Input(short='z')", source)
        self.assertIn("    this: bool = Input(group='this')", source)
        self.assertNotIn('off', source)

    def test_positional_order(self):
        migration = Migration([PositionalsCommand, ReorderCommand])
        self.assertIn("ReorderCommand target, source: the positionals' " +
                      "order can't be expressed: the declarations give " +
                      "source, target", migration.warnings)
        self.assertFalse(migration.clean)

    def test_render_error(self):
        with patch('wizlib.migrate.add_inputs',
                   side_effect=TypeError('boom')):
            migration = Migration([PositionalsCommand])
        self.assertEqual(migration.errors, ['PositionalsCommand: ' +
                                            'TypeError: boom'])
        self.assertFalse(migration.clean)
        self.assertIn('Could not render:', migration.text())
        self.assertNotIn('No differences', migration.text())


class TestMigrateDetails(TestCase):

    def test_shadowed_builtins(self):
        migration = Migration([ShadowCommand])
        source = by_class(migration)[ShadowCommand].source
        self.assertIn("    int: builtins.int = Input()", source)
        self.assertIn("    count: builtins.int = Input()", source)
        self.assertIn("    str: list[builtins.str] = Input()", source)
        self.assertIn("    file: builtins.str = Input(name='FILE', " +
                      "positional=True, required=True)", source)
        self.assertTrue(migration.clean, migration.text())

    def test_subclass_of_declared_handler(self):
        migration = Migration([UIHandler, ThemedUIHandler])
        result = by_class(migration)[ThemedUIHandler]
        self.assertEqual(list(by_class(migration)), [ThemedUIHandler])
        self.assertEqual(result.source, '    theme: str = Input()')
        self.assertTrue(migration.clean, migration.text())

    def test_same(self):
        error = parse(WizParser(), ['--nope'])
        self.assertTrue(same(error, error))
        self.assertFalse(same(error, {}))
        self.assertFalse(same({}, error))
        self.assertTrue(same({'a': False}, {'a': None}, {'a'}))
        self.assertFalse(same({'a': False}, {'a': None}))
        self.assertFalse(same({'a': 1}, {}))

    def test_wrap(self):
        self.assertEqual(wrap('x = f(', [], ')'), ['x = f()'])
        long = repr('y' * 90)
        self.assertEqual(wrap('x = f(', [long, 'b=1'], ')'),
                         [f"x = f({long},", '      b=1)'])

    def test_spec_from_input(self):
        class Declared(WizCommand):
            tags: list[str] = Input(name='tag', short='t', label='Tags',
                                    group='g')
        spec = Spec.from_input(inputs(Declared)['tags'])
        self.assertEqual(spec.keywords(), {'name': 'tag', 'short': 't',
                                           'label': 'Tags', 'group': 'g'})

    def test_reserved_attribute_warned(self):
        class ReservedCommand(WizCommand):
            @classmethod
            def add_args(cls, parser):
                parser.add_argument('--confirm', action='store_true')
                parser.add_argument('--queue', dest='issues')
        migration = Migration([ReservedCommand])
        self.assertEqual(migration.warnings, [
            "ReservedCommand confirm: attribute 'confirm' would hide " +
            "WizCommand's 'confirm'; rename the attribute and keep the " +
            "external name with name='confirm'",
            "ReservedCommand issues: attribute 'issues' would hide " +
            "WizCommand's 'issues'; rename the attribute and keep the " +
            "external name with name='queue'"])

    def test_handle_vals_noted(self):
        with LegacyCommands():
            class LegacyCommand(WizCommand):
                @classmethod
                def add_args(cls, parser):
                    parser.add_argument('--colour')

                def handle_vals(self):
                    pass
        self.assertFalse(WizCommand._allow_legacy)
        result = by_class(Migration([LegacyCommand]))[LegacyCommand]
        self.assertIn('rename it to prepare()', ' '.join(result.notes))

    def test_legacy_allowed_while_importing(self):
        seen = []

        def record(*args):
            seen.append(WizCommand._allow_legacy)
            return [] if args[0] is OldCommand else sys.modules[args[0]]
        with patch('importlib.import_module', side_effect=record):
            load('test.migrate_app:OldApp')
        with patch('wizlib.migrate.command_classes', side_effect=record), \
                patch('wizlib.migrate.Migration'):
            migrate(OldApp)
        self.assertEqual([True, True], seen)
        self.assertFalse(WizCommand._allow_legacy)

    def test_spec_from_typing_list(self):
        class Declared(WizCommand):
            tags: typing.List[int] = Input()
        self.assertEqual(Spec.from_input(inputs(Declared)['tags']).type,
                         list[int])


class TestMigrateMain(TestCase):

    def test_main(self):
        out = StringIO()
        self.assertEqual(main(['test.migrate_app:OldApp'], out=out), 0)
        text = out.getvalue()
        self.assertTrue(text.startswith('# WizLib 5.0 declarations for ' +
                                        'test.migrate_app:OldApp'))
        self.assertIn('class ArchiveCommand(CollectionCommand):', text)

    def test_main_differences(self):
        out = StringIO()
        with patch('wizlib.migrate.migrate',
                   return_value=Migration([OddCommand])):
            self.assertEqual(main(['test.migrate_app:OldApp'], out=out), 1)

    def test_usage(self):
        out = StringIO()
        self.assertEqual(main([], out=out), 2)
        self.assertIn('usage: python -m wizlib.migrate module:App',
                      out.getvalue())

    def test_load(self):
        self.assertIs(load('test.migrate_app:OldApp'), OldApp)
        self.assertIs(load('test.migrate_app:OldApp.base'), OldCommand)
        with self.assertRaises(ValueError):
            load('test.migrate_app')

    def test_old_api_removed_afterwards(self):
        migrate(OldApp)
        self.assertNotIn('add_args', vars(WizCommand))
        self.assertNotIn('add_args', vars(Handler))

    def test_module(self):
        process = subprocess.run(
            [sys.executable, '-m', 'wizlib.migrate',
             'test.migrate_app:OldApp'],
            cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertIn('# No differences.', process.stdout)
        self.assertEqual(process.stderr, '')
