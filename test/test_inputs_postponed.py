# Declared inputs with postponed annotations: the annotations are strings,
# resolved in the module's globals, so an input named `list` doesn't hide the
# builtin from a later `list[str]` in the same class body.

from __future__ import annotations

from unittest import TestCase

from wizlib.command import WizCommand
from wizlib.inputs import NO_INPUT
from wizlib.inputs import Input
from wizlib.inputs import input_schema
from wizlib.inputs import inputs


class ViewCommand(WizCommand):
    list: bool = Input(help='List them')
    filter: list[str] = Input(positional=True)
    count: int = Input(1)
    ratio: float = Input()


class OtherViewCommand(ViewCommand):
    list = NO_INPUT
    count: list[int] = Input()


class TestPostponedAnnotations(TestCase):

    def test_types(self):
        types = {k: v.type for k, v in inputs(ViewCommand).items()}
        self.assertEqual(types, {'list': bool, 'filter': list[str],
                                 'count': int, 'ratio': float})

    def test_schema(self):
        self.assertEqual(input_schema(ViewCommand)['properties'], {
            'list': {'type': 'boolean', 'description': 'List them'},
            'filter': {'type': 'array', 'items': {'type': 'string'}},
            'count': {'type': 'integer', 'default': 1},
            'ratio': {'type': 'number'},
        })

    def test_inheritance(self):
        self.assertEqual(list(inputs(OtherViewCommand)),
                         ['filter', 'count', 'ratio'])
        self.assertEqual(inputs(OtherViewCommand)['count'].type, list[int])

    def test_values(self):
        c = ViewCommand(list=True)
        self.assertTrue(c.list)
        self.assertEqual(c.count, 1)

    def test_unknown_name(self):
        class C(WizCommand):
            x: Nonexistent = Input()  # noqa: F821
        with self.assertRaises(NameError):
            inputs(C)
