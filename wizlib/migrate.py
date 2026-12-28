# The codemod from add_args() (WizLib 4.x) to declared inputs (5.0). Run on
# WizLib 5.0 against an app whose code is still on 4.x:
#
#     python -m wizlib.migrate module:App
#
# For each command class (and handler) it prints the declarations to paste
# into the class body: only what differs from the parent class, NO_INPUT for
# an input that's dropped, and a warning for anything the declarations can't
# express. Then it checks the result: it parses sample command lines with the
# old parser (from add_args()) and with the one rendered from the generated
# declarations, and lists every difference. It writes no files. The whole
# output is valid Python (the rest is comments), so it can be pasted or
# executed as it is.
#
# See docs/design/app-protocol.md, sections 5 and 9, and "Using the codemod"
# in docs/upgrading.md.

import argparse
from argparse import ArgumentError
import builtins
from dataclasses import dataclass
from dataclasses import fields
import importlib
from itertools import combinations
import sys
import textwrap
import typing

from wizlib.cli import add_inputs
from wizlib.command import RESERVED
from wizlib.command import WizCommand
from wizlib.handler import Handler
from wizlib.inputs import NO_INPUT
from wizlib.inputs import Input
from wizlib.inputs import inputs
from wizlib.parser import WizHelpAction
from wizlib.parser import WizParser

ROOTS = (WizCommand, Handler)

# argparse types the declarations can express (None is a plain string)
ITEM_TYPES = {None: str, str: str, int: int, float: float}

# Builtins used in annotations, which an input of the same name would shadow
# in the rest of the class body
SHADOWABLE = ('list', 'str', 'int', 'float', 'bool')

LINE_LENGTH = 79
INDENT = '    '

# argparse's action classes (private names, but present in Python 3.11 to
# 3.14). Only these three translate; the rest are named in warnings.
STORE = argparse._StoreAction
STORE_TRUE = argparse._StoreTrueAction
APPEND = argparse._AppendAction
ACTION_NAMES = {
    argparse._StoreFalseAction: "action='store_false'",
    argparse._StoreConstAction: "action='store_const'",
    argparse._AppendConstAction: "action='append_const'",
    argparse._CountAction: "action='count'",
    argparse._ExtendAction: "action='extend'",
    argparse._VersionAction: "action='version'",
    argparse.BooleanOptionalAction: 'BooleanOptionalAction',
}


@dataclass
class Spec:
    """One input, as the arguments to Input() and its type"""

    attr: str
    type: object
    default: object = None
    name: str = None
    short: str = None
    positional: bool = False
    required: bool = False
    choices: object = None
    label: str = None
    help: str = None
    group: str = None

    @classmethod
    def from_input(cls, input):
        type_ = input.type
        if typing.get_origin(type_) is list:
            type_ = list[typing.get_args(type_)[0]]  # Not typing.List
        return cls(attr=input.attr, type=type_, default=input.default,
                   name=input._name, short=input.short,
                   positional=input.positional, help=input.help,
                   choices=input.choices, required=input.required,
                   label=input.label, group=input.group)

    def keywords(self):
        """The keyword arguments to Input(), leaving out its defaults"""
        result = {}
        for item in fields(self)[3:]:
            value = getattr(self, item.name)
            if value != item.default:
                result[item.name] = value
        return result

    def input(self):
        return Input(self.default, **self.keywords())

    def source(self, shadowed=()):
        """The declaration, as lines of Python for a class body"""
        args = [] if self.default is None else [repr(self.default)]
        args += [f"{k}={v!r}" for k, v in self.keywords().items()]
        head = f"{INDENT}{self.attr}: {annotation(self.type, shadowed)} = "
        return wrap(head + 'Input(', args, ')')


def annotation(type_, shadowed=()):
    """Source for a type. Builtins that an input in the same class body
    shadows are written as typing.List or builtins.<name>."""
    def scalar(item):
        name = item.__name__
        return f"builtins.{name}" if name in shadowed else name
    if typing.get_origin(type_) is list:
        item = scalar(typing.get_args(type_)[0])
        return f"typing.List[{item}]" if 'list' in shadowed \
            else f"list[{item}]"
    return scalar(type_)


def wrap(head, args, tail):
    """Lay out a call over lines of at most LINE_LENGTH, if it can"""
    lines = [head]
    indent = ' ' * len(head)
    for index, arg in enumerate(args):
        text = arg + (', ' if index < len(args) - 1 else tail)
        if len(lines[-1]) + len(text.rstrip()) > LINE_LENGTH and \
                lines[-1].strip() != head.strip():
            lines[-1] = lines[-1].rstrip()
            lines.append(indent)
        lines[-1] += text
    if not args:
        lines[-1] += tail
    return [line.rstrip() for line in lines]


# --- Reading the old parser


def argument_label(action):
    return '/'.join(action.option_strings) or action.dest


def is_help(action):
    return isinstance(action, (WizHelpAction, argparse._HelpAction))


def old_actions(parser):
    return [a for a in parser._actions if not is_help(a)]


def translate(action, warn):
    """Translate one argparse action to a Spec, or None if it can't be.
    Calls warn(text) for anything that can't be expressed."""
    kind = type(action)
    if kind not in (STORE, STORE_TRUE, APPEND):
        name = ACTION_NAMES.get(kind, f"custom action {kind.__name__}")
        warn(f"{name} can't be expressed; left out")
        return None
    positional = not action.option_strings
    nargs = action.nargs
    item = ITEM_TYPES.get(action.type)
    if item is None:
        warn(f"type={getattr(action.type, '__name__', action.type)!r} " +
             "can't be expressed; declared as str")
        item = str
    spec = Spec(attr=action.dest, type=item, positional=positional,
                default=action.default)
    if kind is STORE_TRUE:
        spec.type = bool
        if action.default is False:
            # argparse's False becomes None, so provided() works
            spec.default = None
    elif kind is APPEND:
        if positional or nargs is not None:
            warn("action='append' with " +
                 ('a positional' if positional else f"nargs={nargs!r}") +
                 " can't be expressed; left out")
            return None
        spec.type = list[item]
    elif positional:
        if nargs in (None, '+'):
            spec.required = True
        if nargs in ('*', '+'):
            spec.type = list[item]
        elif nargs not in (None, '?'):
            warn(f"nargs={nargs!r} can't be expressed; left out")
            return None
    elif nargs == '?':
        warn("an option whose value is optional (nargs='?') can't be " +
             "expressed; declared as an option that needs a value, so " +
             f"{action.option_strings[0]} without a value is an error")
    elif nargs is not None:
        warn(f"nargs={nargs!r} on an option can't be expressed; left out")
        return None
    if action.default is argparse.SUPPRESS:
        warn("default=SUPPRESS can't be expressed; left out")
        spec.default = None
    if action.help is argparse.SUPPRESS:
        warn("help=SUPPRESS (hidden from help) can't be expressed; left out")
    elif action.help is not None:
        spec.help = action.help
    if action.choices is not None:
        spec.choices = list(action.choices)
    if positional:
        if isinstance(action.metavar, str) and action.metavar != action.dest:
            spec.name = action.metavar
        elif action.metavar is not None and \
                not isinstance(action.metavar, str):
            warn(f"metavar={action.metavar!r} can't be expressed; left out")
    else:
        names(action, spec, warn)
        if action.required:
            spec.required = True
    return spec


def names(action, spec, warn):
    """Set an option's name and short from its option strings"""
    longs = [s for s in action.option_strings if s.startswith('--')]
    shorts = [s for s in action.option_strings if not s.startswith('--')]
    if longs:
        if longs[0][2:] != spec.attr:
            spec.name = longs[0][2:]
    else:
        warn("an option with no long form can't be expressed; declared " +
             f"as --{spec.attr}")
    if shorts:
        spec.short = shorts[0][1:]
    extra = longs[1:] + shorts[1:]
    if extra:
        warn("more than one long and one short option can't be " +
             f"expressed; {', '.join(extra)} left out")
    metavar = action.metavar
    if metavar is not None and metavar != (spec.name or spec.attr).upper() \
            and action.nargs != 0:
        warn(f"metavar={metavar!r} can't be expressed; left out")


def translate_parser(parser):
    """The Specs of a parser (dict of attribute to Spec, in order) and the
    warnings, as (argument, text) pairs"""
    specs = {}
    warnings = []
    for action in old_actions(parser):
        label = argument_label(action)

        def warn(text, label=label):
            warnings.append((label, text))
        spec = translate(action, warn)
        if spec is None:
            continue
        if spec.attr in specs:
            warn(f"a second argument for attribute {spec.attr!r} can't be " +
                 "expressed; left out")
            continue
        specs[spec.attr] = spec
    for group in parser._mutually_exclusive_groups:
        members = [a.dest for a in group._group_actions if a.dest in specs]
        label = '/'.join(argument_label(a) for a in group._group_actions)
        if group.required:
            warnings.append((label, "a required mutually exclusive group " +
                             "can't be expressed; declared as optional"))
        if len(members) > 1:
            for attr in members:
                specs[attr].group = members[0]
    for key, value in parser._defaults.items():
        warnings.append((key, f"set_defaults({key}={value!r}) can't be " +
                         "expressed; left out"))
    return specs, warnings


# --- Finding the classes


def is_legacy(cls):
    """Does the class still use 4.x add_args()? A handler with a name and no
    declared inputs used 4.x Handler.add_args()."""
    if any('add_args' in vars(k) for k in cls.__mro__ if k not in ROOTS):
        return True
    return issubclass(cls, Handler) and bool(getattr(cls, 'name', None)) \
        and not inputs(cls)


def parent_of(cls):
    """The base class the declarations inherit from, or None for a root"""
    for base in cls.__bases__:
        if issubclass(base, ROOTS) and base not in ROOTS:
            return base


def ancestors(cls):
    """The class and its bases up to the root, parents first"""
    chain = []
    while cls is not None:
        chain.insert(0, cls)
        cls = parent_of(cls)
    return chain


def command_classes(base):
    """Every class in the command family, including intermediate classes
    with no name, parents first"""
    found = set()
    for member in base.family_members():
        found.update(ancestors(member))
    return sorted(found, key=lambda c: (len(c.__mro__), c.__module__,
                                        c.__qualname__))


def handler_classes(handlers):
    found = []
    for handler in handlers:
        for cls in ancestors(handler):
            if cls not in found:
                found.append(cls)
    return found


class OldAPI:
    """Bring back the 4.x add_args() of WizCommand and Handler while the
    old parsers are built, so an app's add_args() can call super()"""

    def __enter__(self):
        self.added = []
        for root, method in ((WizCommand, command_add_args),
                             (Handler, handler_add_args)):
            if 'add_args' not in vars(root):
                root.add_args = classmethod(method)
                self.added.append(root)
        return self

    def __exit__(self, *args):
        for root in self.added:
            del root.add_args


class LegacyCommands:
    """Let command classes that still define 4.x handle_vals() be created
    while a 4.x app is imported"""

    def __enter__(self):
        self.saved = WizCommand._allow_legacy
        WizCommand._allow_legacy = True
        return self

    def __exit__(self, *args):
        WizCommand._allow_legacy = self.saved


def command_add_args(cls, parser):
    pass


def handler_add_args(cls, parser):
    parser.add_argument(f"--{cls.name}", f"-{cls.name[0]}",
                        default=getattr(cls, 'default', ''))


# --- Generating declarations


@dataclass
class ClassResult:
    """The codemod's result for one class"""

    cls: type
    specs: dict
    declarations: list
    dropped: list
    warnings: list
    notes: list
    source: str = ''
    new_cls: type = None
    old_parser: WizParser = None
    new_parser: WizParser = None
    error: str = None

    @property
    def name(self):
        return self.cls.__name__

    def warning_texts(self):
        return [f"{self.name} {label}: {text}"
                for label, text in self.warnings]


@dataclass
class Difference:
    cls: type
    argv: list
    old: object
    new: object

    def lines(self):
        argv = ' '.join(self.argv) if self.argv else '(no arguments)'
        return [f"{self.cls.__name__}: {argv}",
                f"{INDENT}old: {result_text(self.old)}",
                f"{INDENT}new: {result_text(self.new)}"]


def result_text(result):
    if isinstance(result, ArgumentError):
        return f"error: {result.message}"
    return repr(result)


def body(declarations, dropped):
    """The lines of a class body"""
    shadowed = {s.attr for s in declarations} & set(SHADOWABLE)
    lines = []
    for spec in declarations:
        lines += spec.source(shadowed)
    lines += [f"{INDENT}{attr} = NO_INPUT" for attr in dropped]
    return lines


class Migration:
    """Translate the classes (parents first) and check the result"""

    def __init__(self, classes, title=''):
        self.title = title
        self.classes = list(classes)
        self.results = {}
        self.differences = []
        self.flags = []
        self.checked = 0
        self.built = {}
        legacy = [c for c in self.classes if is_legacy(c)]
        with OldAPI():
            for cls in legacy:
                self.results[cls] = self.migrate(cls)
        for result in self.results.values():
            self.check(result)

    def migrate(self, cls):
        parent = parent_of(cls)
        parent_specs, parent_warnings = self.parent_effective(parent)
        parser = WizParser(prog=cls.__name__)
        cls.add_args(parser)
        specs, warnings = translate_parser(parser)
        declarations = [s for a, s in specs.items()
                        if parent_specs.get(a) != s]
        dropped = [a for a in parent_specs if a not in specs]
        notes = []
        for spec in declarations:
            old = vars(cls).get(spec.attr, NO_INPUT)
            if old is not NO_INPUT and not isinstance(old, Input):
                notes.append("replaces the class attribute " +
                             f"{spec.attr} = {old!r}")
            if spec.type is bool and spec.default is None:
                self.flags.append(f"{cls.__name__}.{spec.attr}")
            if issubclass(cls, WizCommand) and spec.attr in RESERVED:
                warnings.append((spec.attr, (
                    f"attribute {spec.attr!r} would hide WizCommand's " +
                    f"{spec.attr!r}; rename the attribute and keep the " +
                    f"external name with name={spec.name or spec.attr!r}")))
        if 'handle_vals' in vars(cls):
            notes.append("handle_vals() is no longer called; rename it " +
                         "to prepare() (see docs/upgrading.md, step 2)")
        if issubclass(cls, WizCommand) and 'default' in vars(cls):
            notes.append(f"default = {vars(cls)['default']!r} is no " +
                         "longer used: WizLib 5 has no default command, " +
                         "so people type the command; delete it")
        if issubclass(cls, Handler) and 'default' in vars(cls):
            notes.append(f"default = {vars(cls)['default']!r} is no " +
                         "longer used; delete it")
        return ClassResult(
            cls=cls, specs=specs, declarations=declarations, dropped=dropped,
            warnings=[w for w in warnings if w not in parent_warnings],
            notes=notes, old_parser=parser,
            source='\n'.join(body(declarations, dropped)))

    def parent_effective(self, parent):
        """The specs the parent's (new) declarations give, and its
        warnings"""
        if parent is None:
            return {}, []
        if parent in self.results:
            result = self.results[parent]
            return result.specs, self.all_warnings(parent)
        return {a: Spec.from_input(i) for a, i in inputs(parent).items()}, []

    def all_warnings(self, cls):
        """Warnings of the class and its migrated ancestors"""
        found = []
        while cls in self.results:
            found += self.results[cls].warnings
            cls = parent_of(cls)
        return found

    def new_class(self, cls):
        """A throwaway class with the new declarations of a class and its
        parents, built from the printed source"""
        if cls is None:
            return object
        if cls in self.built:
            return self.built[cls]
        parent = self.new_class(parent_of(cls))
        if cls in self.results:
            source = self.results[cls].source or f"{INDENT}pass"
            namespace = {'Input': Input, 'NO_INPUT': NO_INPUT,
                         'typing': typing, 'builtins': builtins,
                         'Parent': parent}
            exec(f"class {cls.__name__}(Parent):\n{source}\n", namespace)
            built = namespace[cls.__name__]
        else:
            # Already declared (5.0), so build a copy of its inputs
            declared = {a: Spec.from_input(i) for a, i in inputs(cls).items()}
            attrs = {a: s.input() for a, s in declared.items()}
            attrs['__annotations__'] = {a: s.type for a, s in
                                        declared.items()}
            built = type(cls.__name__, (parent,), attrs)
        self.built[cls] = built
        return built

    def check(self, result):
        """Compare the old and new parsers of one class"""
        try:
            result.new_cls = self.new_class(result.cls)
            result.new_parser = WizParser(prog=result.name)
            add_inputs(result.new_parser, result.new_cls)
        except Exception as error:
            result.error = f"{type(error).__name__}: {error}"
            return
        old_order = [a.dest for a in old_actions(result.old_parser)
                     if not a.option_strings and a.dest in result.specs]
        new_order = [a for a, i in inputs(result.new_cls).items()
                     if i.positional]
        if old_order != new_order:
            result.warnings.append((
                ', '.join(old_order), "the positionals' order can't be " +
                f"expressed: the declarations give {', '.join(new_order)}"))
        flags = {a for a, i in inputs(result.new_cls).items()
                 if i.type is bool and i.default is None}
        for argv in samples(result.old_parser, result.new_parser):
            self.checked += 1
            old = parse(result.old_parser, argv)
            new = parse(result.new_parser, argv)
            if not same(old, new, flags):
                self.differences.append(Difference(result.cls, argv, old,
                                                   new))

    @property
    def warnings(self):
        return [t for r in self.results.values() for t in r.warning_texts()]

    @property
    def errors(self):
        return [f"{r.name}: {r.error}" for r in self.results.values()
                if r.error]

    @property
    def clean(self):
        return not (self.differences or self.errors)

    def text(self):
        """The printed output: valid Python, everything but the
        declarations commented out"""
        title = f" for {self.title}" if self.title else ''
        lines = [f"# WizLib 5.0 declarations{title}, from add_args()",
                 '#',
                 "# Paste each class's declarations into its body, replace " +
                 'any class attribute',
                 '# of the same name, and delete add_args().',
                 '',
                 'from wizlib.inputs import Input',
                 'from wizlib.inputs import NO_INPUT  # if used',
                 'import typing  # if typing.List is used',
                 'import builtins  # if builtins.<name> is used',
                 '']
        for result in self.results.values():
            bases = ', '.join(b.__name__ for b in result.cls.__bases__)
            lines += ['', f"# {result.cls.__module__}",
                      f"class {result.name}({bases}):"]
            lines += [f"{INDENT}# WARNING: {t}"
                      for t in result.warning_texts()]
            lines += [f"{INDENT}# Note: {n}" for n in result.notes]
            lines += [result.source or f"{INDENT}pass"]
        lines += ['', '']
        for line in self.report():
            lines += textwrap.wrap(line, LINE_LENGTH - 2, initial_indent='# ',
                                   subsequent_indent='# ' +
                                   ' ' * (len(line) - len(line.lstrip())),
                                   break_long_words=False,
                                   break_on_hyphens=False) or ['#']
        return '\n'.join(lines) + '\n'

    def report(self):
        """The equivalence report, as lines"""
        lines = ['Equivalence report', '',
                 f"Parsed {self.checked} sample command lines for " +
                 f"{len(self.results)} classes with the old parser and " +
                 'with the one rendered from the declarations.']
        if self.flags:
            lines += ['', 'Note: a flag that is not given is now None ' +
                      'instead of False, so provided() no longer counts ' +
                      'it as given. Not counted as a difference: ' +
                      ', '.join(self.flags)]
        if self.errors:
            lines += ['', 'Could not render:'] + self.errors
        warnings = self.warnings
        if warnings:
            lines += ['', f"{len(warnings)} warnings (see the classes above)"]
        if self.differences:
            lines += ['', f"{len(self.differences)} differences:"]
            for difference in self.differences:
                lines += difference.lines()
        elif not self.errors:
            lines += ['', 'No differences.']
        return lines


# --- Sample command lines


def values(action):
    """Sample values for an argument: valid ones first, then an invalid one
    where there's something to check"""
    if action.choices is not None:
        choices = [str(c) for c in action.choices]
        return list(dict.fromkeys(choices[:1] + choices[-1:])) + ['nope']
    if action.type is int:
        return ['3', 'x']
    if action.type is float:
        return ['1.5', 'x']
    return ['x']


def positional_value(action, index):
    value = values(action)[0]
    if action.choices is None and action.type in (None, str):
        value += str(index)
    return value


def samples(old_parser, new_parser):
    """Sample command lines for both parsers, without repeats"""
    options = {}
    positionals = []
    for parser in (old_parser, new_parser):
        actions = old_actions(parser)
        found = [a for a in actions if not a.option_strings]
        if len(found) > len(positionals):
            positionals = found
        for action in actions:
            if action.option_strings:
                options.setdefault(tuple(action.option_strings), action)

    def one(strings, action):
        return [strings[0]] + ([values(action)[0]] if action.nargs != 0
                               else [])

    result = [[]]
    for strings, action in options.items():
        result += [[s] for s in strings]
        if action.nargs != 0:
            first = values(action)[0]
            result += [[strings[0], v] for v in values(action)]
            result += [[s, first] for s in strings[1:]]
            result.append([strings[0], first, strings[0],
                           values(action)[-1]])
    for (sa, a), (sb, b) in combinations(options.items(), 2):
        result.append(one(sa, a) + one(sb, b))
    last = len(positionals) - 1
    for count in range(len(positionals) + 3):
        result.append([positional_value(positionals[min(i, last)], i)
                       for i in range(count)] if positionals else
                      [f"x{i}" for i in range(count)])
    full = [positional_value(a, i) for i, a in enumerate(positionals)]
    for strings, action in options.items():
        result.append(full + one(strings, action))
    unique = {tuple(argv): argv for argv in result}
    return list(unique.values())


def parse(parser, argv):
    try:
        return vars(parser.parse_args(argv))
    except ArgumentError as error:
        return error


def same(old, new, flags=()):
    """Do two parse results match? Both erroring counts as a match. A flag
    that's False on the old side and None on the new is expected."""
    if isinstance(old, ArgumentError) or isinstance(new, ArgumentError):
        return isinstance(old, ArgumentError) and \
            isinstance(new, ArgumentError)
    for key in old.keys() | new.keys():
        a, b = old.get(key, NO_INPUT), new.get(key, NO_INPUT)
        if a != b and not (key in flags and a is False and b is None):
            return False
    return True


# --- Entry points


def load(target):
    """Import an app class from 'module:App'"""
    module_name, _, attr = target.partition(':')
    if not (module_name and attr):
        raise ValueError(f"Expected module:App, not {target!r}")
    with LegacyCommands():
        found = importlib.import_module(module_name)
    for part in attr.split('.'):
        found = getattr(found, part)
    return found


def migrate(app_cls, title=''):
    """The codemod's result for an app class: its commands and handlers"""
    with LegacyCommands():  # The command family is imported here
        classes = command_classes(app_cls.base) + \
            handler_classes(app_cls.handlers)
    return Migration(classes, title=title or app_cls.__name__)


def main(argv=None, out=None):
    """Print the declarations and the report; return 1 if the report isn't
    clean"""
    argv = sys.argv[1:] if argv is None else argv
    out = out or sys.stdout
    if len(argv) != 1 or argv[0] in ('-h', '--help'):
        print('usage: python -m wizlib.migrate module:App', file=out)
        return 2
    migration = migrate(load(argv[0]), title=argv[0])
    print(migration.text(), end='', file=out)
    return 0 if migration.clean else 1


if __name__ == '__main__':  # pragma: nocover
    sys.exit(main())
