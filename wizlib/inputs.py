# Declared inputs for commands (design note docs/design/app-protocol.md,
# section 5). A command declares each input once, as an annotated class
# attribute, and WizLib renders the declarations to JSON Schema for the
# protocol's describe (and, later, to argparse for the CLI).
#
#     class QueueCommand(WizCommand):
#         queue_name: str = Input('tasks', name='queue', short='q',
#                                 help='Queue to work on')
#
#     class AddCommand(QueueCommand):
#         markup: str = Input(positional=True, required=True, label='Item')
#         queue_name = NO_INPUT
#
# An input named like a builtin (e.g. `list`) shadows the builtin in the rest
# of the class body, so a later `list[str]` annotation there fails: when the
# class is created (Python 3.11-3.13), or when its annotations are read, as
# inputs() does (3.14+, which evaluates annotations lazily). Use
# `typing.List[str]` or `from __future__ import annotations` in that module.

import inspect
import sys
import typing

SCALAR_TYPES = {
    str: 'string',
    int: 'integer',
    float: 'number',
    bool: 'boolean',
}


class Input:
    """One declared input of a command. A non-data descriptor: on an
    instance, it reads the value given (set in the instance's __dict__, as
    WizCommand.__init__ does) or else the default."""

    def __init__(self, default=None, *, name=None, short=None,
                 positional=False, help=None, choices=None, required=False,
                 label=None, group=None):
        self.default = default
        self._name = name
        self.short = short
        self.positional = positional
        self.help = help
        self.choices = choices
        self.required = required
        self.label = label
        self.group = group
        self.attr = None
        self.owner = None

    def __set_name__(self, owner, attr):
        self.attr = attr
        self.owner = owner

    def __get__(self, obj, objtype=None):
        if obj is None:
            return self
        return obj.__dict__.get(self.attr, self.default)

    @property
    def name(self):
        """The external name: the schema's property name, the CLI's
        --option"""
        return self._name or self.attr

    @property
    def type(self):
        """The input's type, from the annotation in the class that declared
        it: str, int, float, bool or list[T] of one of those"""
        return annotation_type(self.owner, self.attr)

    def __repr__(self):
        return f"Input({self.owner.__name__ if self.owner else None}." + \
            f"{self.attr})"


class _NoInput:
    """Drops an inherited input. On an instance it reads None."""

    def __get__(self, obj, objtype=None):
        return None

    def __bool__(self):
        return False

    def __repr__(self):
        return 'NO_INPUT'


NO_INPUT = _NoInput()


def annotation_type(klass, attr):
    """Resolve the annotation of attr in klass's own body. Names are looked
    up in the module's globals only, never in the class namespace, so an
    input named like a builtin doesn't hide the builtin."""
    annotations = inspect.get_annotations(klass)
    if attr not in annotations:
        raise TypeError(
            f"Input {klass.__name__}.{attr} has no type annotation")
    annotation = annotations[attr]
    if isinstance(annotation, str):
        module = sys.modules.get(klass.__module__)
        globalns = vars(module) if module else {}
        annotation = eval(annotation, globalns, {})
    check_type(annotation, klass, attr)
    return annotation


def check_type(annotation, klass, attr):
    if annotation in SCALAR_TYPES:
        return
    if typing.get_origin(annotation) is list:
        args = typing.get_args(annotation)
        if len(args) == 1 and args[0] in SCALAR_TYPES:
            return
    raise TypeError(
        f"Input {klass.__name__}.{attr} has unsupported type " +
        f"{annotation!r}: use str, int, float, bool or list[...] of one")


def inputs(cls):
    """The effective inputs of a class, as a dict of attribute name to
    Input, in declaration order (base classes first; a redeclared input keeps
    its place). Includes inherited inputs and redeclared ones, and leaves out
    those dropped with NO_INPUT."""
    result = {}
    for klass in reversed(cls.__mro__):
        # A copy: on Python 3.14+, reading the annotations (value.type) caches
        # __annotations__ in the class dict, which would change it mid-loop.
        for attr, value in list(vars(klass).items()):
            if isinstance(value, Input):
                value.type  # Fail early on a missing or unsupported type
                result[attr] = value
            elif value is NO_INPUT:
                result.pop(attr, None)
    return result


def type_schema(type_):
    if typing.get_origin(type_) is list:
        item = typing.get_args(type_)[0]
        return {'type': 'array', 'items': {'type': SCALAR_TYPES[item]}}
    return {'type': SCALAR_TYPES[type_]}


def input_choices(input, app=None):
    """The input's choices as a list, or None. A callable is called with the
    app; with no app, callable choices are unknown and give None."""
    choices = input.choices
    if callable(choices):
        if app is None:
            return None
        choices = choices(app)
    return None if choices is None else list(choices)


def property_schema(input, app=None):
    """The JSON Schema for one input"""
    schema = type_schema(input.type)
    choices = input_choices(input, app)
    if choices is not None:
        target = schema['items'] if schema['type'] == 'array' else schema
        target['enum'] = choices
    if input.default is not None:
        schema['default'] = input.default
    if input.help:
        schema['description'] = input.help
    return schema


def input_schema(cls, app=None):
    """A JSON Schema object for a command's inputs, keyed by external name.
    Callable choices are called with app; if app is None they're left
    out. Two inputs with the same external name raise TypeError."""
    effective = inputs(cls).values()
    names = {}
    for input in effective:
        if input.name in names:
            raise TypeError(
                f"Inputs {names[input.name]!r} and {input!r} of " +
                f"{cls.__name__} have the same name {input.name!r}")
        names[input.name] = input
    return {
        'type': 'object',
        'properties': {i.name: property_schema(i, app) for i in effective},
        'required': [i.name for i in effective if i.required],
        'additionalProperties': False,
    }


def exclusive(cls):
    """Groups of external names of which at most one may be given, one per
    group, in declaration order. A group left with one member (after
    NO_INPUT or a redeclare) excludes nothing and is left out."""
    groups = {}
    for input in inputs(cls).values():
        if input.group is not None:
            groups.setdefault(input.group, []).append(input.name)
    return [g for g in groups.values() if len(g) > 1]
