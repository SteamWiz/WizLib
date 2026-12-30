import typing
from typing import List
from unittest import TestCase

from wizlib.command import WizCommand
from wizlib.inputs import NO_INPUT
from wizlib.inputs import Input
from wizlib.inputs import exclusive
from wizlib.inputs import input_schema
from wizlib.inputs import inputs

from test.test_protocol_spec import validator


def describe(cls, app=None):
    """A minimal describe result with one command, for validation"""
    return {
        'protocol': 1,
        'app': {'name': 'test', 'version': '0', 'description': ''},
        'options': {'type': 'object'},
        'commands': [{
            'name': 'c', 'description': '',
            'inputs': input_schema(cls, app),
            'exclusive': exclusive(cls),
            'confirms': False, 'interactive': False}]}


class QueueCommand(WizCommand):
    queue_name: str = Input('tasks', name='queue', short='q',
                            help='Queue to work on')
    filter: list[str] = Input(positional=True,
                              help='Item IDs, numbers, ranges or tags')


class AddCommand(QueueCommand):
    """Add an item to the end of a queue"""

    name = 'add'
    pop: bool = Input(short='p', help='Add it at the top instead')
    when: str = Input(short='w', help='Plan it for this date instead')
    markup: str = Input(positional=True, required=True,
                        label='Item', help='The new item, in BusyML')
    filter = NO_INPUT


class OtherQueueCommand(QueueCommand):
    queue_name: str = Input('plans', name='queue', help='Another queue')


class AllTypesCommand(WizCommand):
    s: str = Input()
    i: int = Input(3)
    f: float = Input(1.5)
    b: bool = Input()
    ls: list[str] = Input()
    li: list[int] = Input()
    lf: typing.List[float] = Input()
    lb: list[bool] = Input()


class StateCommand(WizCommand):
    states = ['todo', 'done']
    state: str = Input(choices=['todo', 'done', 'plan'])
    tags: list[str] = Input(choices=['a', 'b'])
    source: str = Input(choices=lambda app: app.sources)
    first: bool = Input(group='which')
    last: bool = Input(group='which')
    plain: bool = Input(group='how')
    fancy: bool = Input(group='how', name='fancy-output')
    nth: int = Input(group='which')


class BuiltinNamesCommand(WizCommand):
    list: bool = Input(help='List them')
    filter: List[str] = Input(positional=True)
    type: str = Input(choices=['a', 'b'])


class App:
    sources = ['web', 'mail']


class TestInputsEffective(TestCase):

    def test_declaration_order_and_inheritance(self):
        self.assertEqual(list(inputs(QueueCommand)), ['queue_name', 'filter'])
        self.assertEqual(list(inputs(AddCommand)),
                         ['queue_name', 'pop', 'when', 'markup'])

    def test_inherited_is_the_same_input(self):
        self.assertIs(inputs(AddCommand)['queue_name'],
                      inputs(QueueCommand)['queue_name'])

    def test_redeclare(self):
        queue = inputs(OtherQueueCommand)['queue_name']
        self.assertEqual(queue.default, 'plans')
        self.assertEqual(queue.help, 'Another queue')
        self.assertEqual(inputs(QueueCommand)['queue_name'].default, 'tasks')
        self.assertEqual(list(inputs(OtherQueueCommand)),
                         ['queue_name', 'filter'])

    def test_no_input_drops(self):
        self.assertNotIn('filter', inputs(AddCommand))
        self.assertIn('filter', inputs(QueueCommand))

    def test_no_input_without_declaring_class(self):
        class C(WizCommand):
            x = NO_INPUT
        self.assertEqual(inputs(C), {})

    def test_redeclare_after_drop(self):
        class C(AddCommand):
            filter: list[int] = Input()
        self.assertEqual(inputs(C)['filter'].type, list[int])

    def test_plain_class_attributes_are_not_inputs(self):
        self.assertNotIn('name', inputs(AddCommand))
        self.assertNotIn('states', inputs(StateCommand))
        self.assertEqual(inputs(WizCommand), {})

    def test_works_on_any_class(self):
        class C:
            x: int = Input()
        self.assertEqual(list(inputs(C)), ['x'])


class TestInputAttributes(TestCase):

    def test_defaults(self):
        i = inputs(AddCommand)['when']
        self.assertIsNone(i.default)
        self.assertEqual(i.name, 'when')
        self.assertEqual(i.attr, 'when')
        self.assertEqual(i.short, 'w')
        self.assertFalse(i.positional)
        self.assertIsNone(i.choices)
        self.assertFalse(i.required)
        self.assertIsNone(i.label)
        self.assertIsNone(i.group)

    def test_all_attributes(self):
        i = inputs(AddCommand)['markup']
        self.assertTrue(i.positional)
        self.assertTrue(i.required)
        self.assertEqual(i.label, 'Item')
        self.assertEqual(i.help, 'The new item, in BusyML')
        q = inputs(AddCommand)['queue_name']
        self.assertEqual(q.name, 'queue')
        self.assertEqual(q.attr, 'queue_name')
        self.assertEqual(q.short, 'q')
        self.assertEqual(q.default, 'tasks')
        self.assertEqual(inputs(StateCommand)['first'].group, 'which')
        self.assertEqual(inputs(StateCommand)['state'].choices,
                         ['todo', 'done', 'plan'])

    def test_types(self):
        types = {k: v.type for k, v in inputs(AllTypesCommand).items()}
        self.assertEqual(types, {
            's': str, 'i': int, 'f': float, 'b': bool,
            'ls': list[str], 'li': list[int], 'lf': typing.List[float],
            'lb': list[bool]})

    def test_repr(self):
        self.assertEqual(repr(inputs(AddCommand)['pop']),
                         'Input(AddCommand.pop)')
        self.assertEqual(repr(Input()), 'Input(None.None)')
        self.assertEqual(repr(NO_INPUT), 'NO_INPUT')
        self.assertFalse(NO_INPUT)


class TestInputValues(TestCase):

    def test_default_when_not_given(self):
        c = AddCommand()
        self.assertEqual(c.queue_name, 'tasks')
        self.assertIsNone(c.pop)
        self.assertIsNone(c.markup)

    def test_given_value(self):
        c = AddCommand(app=None, queue_name='later', pop=True,
                       markup='Phone mom')
        self.assertEqual(c.queue_name, 'later')
        self.assertTrue(c.pop)
        self.assertEqual(c.markup, 'Phone mom')

    def test_given_none_is_given(self):
        c = AddCommand(queue_name=None)
        self.assertIsNone(c.queue_name)

    def test_assign_on_instance(self):
        c = AddCommand()
        c.when = 'tomorrow'
        self.assertEqual(c.when, 'tomorrow')
        self.assertIsNone(AddCommand().when)

    def test_dropped_input_reads_none(self):
        self.assertIsNone(AddCommand().filter)
        self.assertEqual(AddCommand(filter=['x']).filter, ['x'])

    def test_class_access_gives_input(self):
        self.assertIsInstance(AddCommand.pop, Input)

    def test_provided(self):
        c = AddCommand(pop=False)
        self.assertTrue(c.provided('pop'))
        self.assertFalse(c.provided('when'))
        self.assertTrue(c.provided('queue_name'))


class TestInputErrors(TestCase):

    def test_missing_annotation(self):
        class C(WizCommand):
            x = Input()
        with self.assertRaisesRegex(TypeError, r'C\.x has no type'):
            inputs(C)

    def test_unsupported_types(self):
        for t in [dict, typing.Optional[str], list, list[list[str]],
                  set[str], tuple[str], bytes]:
            class C(WizCommand):
                x: t = Input()
            with self.subTest(type=t):
                with self.assertRaisesRegex(TypeError, 'unsupported type'):
                    inputs(C)

    def test_annotation_elsewhere_does_not_count(self):
        class A(WizCommand):
            x: int

        class B(A):
            x = Input()
        with self.assertRaises(TypeError):
            inputs(B)


class TestInputSchema(TestCase):

    def assertValid(self, cls, app=None):
        errors = list(validator('describe-result.json').iter_errors(
            describe(cls, app)))
        self.assertFalse(errors, [e.message for e in errors])

    def test_object(self):
        schema = input_schema(AddCommand)
        self.assertEqual(schema['type'], 'object')
        self.assertIs(schema['additionalProperties'], False)
        self.assertEqual(list(schema['properties']),
                         ['queue', 'pop', 'when', 'markup'])
        self.assertValid(AddCommand)

    def test_full_example(self):
        self.assertEqual(input_schema(AddCommand), {
            'type': 'object',
            'properties': {
                'queue': {'type': 'string', 'default': 'tasks',
                          'description': 'Queue to work on'},
                'pop': {'type': 'boolean',
                        'description': 'Add it at the top instead'},
                'when': {'type': 'string',
                         'description': 'Plan it for this date instead'},
                'markup': {'type': 'string',
                           'description': 'The new item, in BusyML'},
            },
            'required': ['markup'],
            'additionalProperties': False,
        })

    def test_types(self):
        props = input_schema(AllTypesCommand)['properties']
        self.assertEqual(props['s'], {'type': 'string'})
        self.assertEqual(props['i'], {'type': 'integer', 'default': 3})
        self.assertEqual(props['f'], {'type': 'number', 'default': 1.5})
        self.assertEqual(props['b'], {'type': 'boolean'})
        for key, item in [('ls', 'string'), ('li', 'integer'),
                          ('lf', 'number'), ('lb', 'boolean')]:
            with self.subTest(key=key):
                self.assertEqual(props[key], {'type': 'array',
                                              'items': {'type': item}})
        self.assertValid(AllTypesCommand)

    def test_list_default(self):
        class C(WizCommand):
            x: list[str] = Input(['a'])
        self.assertEqual(input_schema(C)['properties']['x']['default'],
                         ['a'])

    def test_false_default_is_rendered(self):
        class C(WizCommand):
            x: bool = Input(False)
            y: int = Input(0)
        props = input_schema(C)['properties']
        self.assertIs(props['x']['default'], False)
        self.assertEqual(props['y']['default'], 0)

    def test_choices(self):
        props = input_schema(StateCommand, App())['properties']
        self.assertEqual(props['state'],
                         {'type': 'string', 'enum': ['todo', 'done', 'plan']})
        self.assertEqual(props['tags'], {
            'type': 'array', 'items': {'type': 'string', 'enum': ['a', 'b']}})
        self.assertEqual(props['source'],
                         {'type': 'string', 'enum': ['web', 'mail']})
        self.assertValid(StateCommand, App())

    def test_callable_choices_without_app(self):
        props = input_schema(StateCommand)['properties']
        self.assertEqual(props['source'], {'type': 'string'})

    def test_required(self):
        class C(QueueCommand):
            a: str = Input(required=True)
            b: str = Input(required=True, label='B')
            c: str = Input(label='C')
        schema = input_schema(C)
        self.assertEqual(schema['required'], ['a', 'b'])
        self.assertEqual(input_schema(QueueCommand)['required'], [])
        self.assertValid(C)

    def test_cli_hints_not_rendered(self):
        props = input_schema(AddCommand)['properties']
        for prop in props.values():
            for key in ['short', 'positional', 'label', 'group']:
                self.assertNotIn(key, prop)

    def test_exclusive(self):
        self.assertEqual(exclusive(StateCommand),
                         [['first', 'last', 'nth'], ['plain', 'fancy-output']])
        self.assertEqual(exclusive(AddCommand), [])

    def test_exclusive_follows_inheritance(self):
        class C(StateCommand):
            last = NO_INPUT
            plain: bool = Input()
        self.assertEqual(exclusive(C), [['first', 'nth']])

    def test_same_external_name(self):
        class C(QueueCommand):
            other: int = Input(name='queue')
        with self.assertRaisesRegex(TypeError, r"same name 'queue'"):
            input_schema(C)

    def test_redeclare_keeps_its_name(self):
        self.assertEqual(list(input_schema(OtherQueueCommand)['properties']),
                         ['queue', 'filter'])

    def test_builtin_named_inputs(self):
        self.assertEqual(list(inputs(BuiltinNamesCommand)),
                         ['list', 'filter', 'type'])
        self.assertEqual(input_schema(BuiltinNamesCommand)['properties'], {
            'list': {'type': 'boolean', 'description': 'List them'},
            'filter': {'type': 'array', 'items': {'type': 'string'}},
            'type': {'type': 'string', 'enum': ['a', 'b']},
        })
        c = BuiltinNamesCommand(list=True)
        self.assertTrue(c.list)
        self.assertIsNone(c.filter)
        self.assertValid(BuiltinNamesCommand)

    def test_builtin_shadowing_breaks_later_list_annotation(self):
        # Why the test above uses typing.List: without postponed
        # annotations, a later list[str] in the same body fails, at class
        # creation on Python 3.11-3.13 and when inputs() reads the
        # annotations on 3.14+.
        with self.assertRaises(TypeError):
            class C(WizCommand):
                list: bool = Input()
                filter: list[str] = Input()
            inputs(C)

    def test_reading_annotations_mid_loop(self):
        # On Python 3.14+, reading a class's annotations stores
        # __annotations__ in its dict; inputs() mustn't be iterating that
        # dict at the time. Fresh classes, so nothing is cached yet.
        class A(WizCommand):
            a: str = Input()

        class B(A):
            b: int = Input()
        self.assertEqual(list(input_schema(B)['properties']), ['a', 'b'])


class WrapCommand(WizCommand):
    times: int = Input(short='t')
    program: str = Input(name='app', positional=True, required=True)
    args: list[str] = Input(rest=True, help='Arguments for the app')


class TestRestInput(TestCase):
    """An input that takes the rest of the command line (rest=True)"""

    def test_attributes(self):
        i = inputs(WrapCommand)['args']
        self.assertTrue(i.rest)
        self.assertTrue(i.positional)
        self.assertEqual(i.type, list[str])
        self.assertFalse(inputs(WrapCommand)['program'].rest)

    def test_reads_empty_list_when_not_given(self):
        self.assertEqual([], WrapCommand().args)
        self.assertEqual(['-v'], WrapCommand(args=['-v']).args)

    def test_default(self):
        class C(WizCommand):
            args: list[str] = Input(['--help'], rest=True)
        self.assertEqual(['--help'], C().args)

    def test_typing_list(self):
        class C(WizCommand):
            args: List[str] = Input(rest=True)
        self.assertTrue(inputs(C)['args'].rest)

    def test_schema(self):
        self.assertEqual(input_schema(WrapCommand)['properties']['args'], {
            'type': 'array', 'items': {'type': 'string'},
            'description': 'Arguments for the app'})

    def test_two_rest_inputs(self):
        class C(WizCommand):
            a: list[str] = Input(rest=True)
            b: list[str] = Input(rest=True)
        with self.assertRaisesRegex(TypeError, 'two rest inputs'):
            inputs(C)

    def test_positional_after_rest(self):
        class C(WizCommand):
            args: list[str] = Input(rest=True)
            app_name: str = Input(positional=True)
        with self.assertRaisesRegex(TypeError, r'C\.app_name.*after'):
            inputs(C)

    def test_positional_after_rest_inherited(self):
        # The effective order counts: a subclass's positional comes after
        # its base's rest input
        class C(WrapCommand):
            more: str = Input(positional=True)
        with self.assertRaisesRegex(TypeError, 'after the rest input'):
            inputs(C)

    def test_positional_after_dropped_rest(self):
        class C(WrapCommand):
            args = NO_INPUT
            more: str = Input(positional=True)
        self.assertEqual(['times', 'program', 'more'], list(inputs(C)))

    def test_redeclared_positional_keeps_its_place(self):
        class C(WrapCommand):
            program: str = Input(name='app', positional=True)
        self.assertEqual(['times', 'program', 'args'], list(inputs(C)))

    def test_options_after_rest(self):
        class C(WrapCommand):
            loud: bool = Input()
        self.assertEqual(['times', 'program', 'args', 'loud'],
                         list(inputs(C)))

    def test_wrong_types(self):
        for type_ in (str, int, list[int], List[bool]):
            with self.subTest(type_=type_):
                class C(WizCommand):
                    args: type_ = Input(rest=True)
                with self.assertRaisesRegex(TypeError, 'must be list'):
                    inputs(C)

    def test_no_choices_group_or_short(self):
        for keyword in ({'choices': ['a']}, {'group': 'g'}, {'short': 'a'}):
            with self.subTest(keyword=keyword):
                with self.assertRaisesRegex(TypeError, 'rest=True'):
                    Input(rest=True, **keyword)

    def test_required_counts_empty_as_missing(self):
        from wizlib.inputs import check_inputs

        class C(WizCommand):
            args: list[str] = Input(rest=True, required=True)
        attrs, issues = check_inputs(C, {'args': []})
        self.assertEqual([{'input': 'args', 'problem': 'missing',
                           'message': 'args'}], issues)
        attrs, issues = check_inputs(C, {'args': ['--', '-v']})
        self.assertEqual(({'args': ['--', '-v']}, []), (attrs, issues))
