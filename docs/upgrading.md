# Upgrading to WizLib 5.0

WizLib 5.0 is a breaking release: every app built on WizLib 4.x needs changes before it runs on 5.0. It speaks version 1 of the [app protocol](protocol.md), so that other programs can run an app's commands without going through its command line. For that, commands declare their inputs instead of building an argparse parser, they report what they need instead of prompting for it, and "no command" now starts protocol mode instead of a default command.

There's no compatibility layer. Keep an app's dependency on WizLib 4.x (for example `wizlib = "^4.1"`) until someone migrates it, and migrate each app in one go, following the steps on this page in order:

1. [Declare the inputs](#1-declare-the-inputs): `add_args()` becomes `Input` declarations, written by the codemod, which also checks them
2. [Prepare instead of `handle_vals()`](#2-prepare-instead-of-handle_vals): prompts become `required=`/`label=` or `need()`, confirmations become `confirm()`, and saving moves into `execute()`
3. [Selections by position](#3-selections-by-position): call `by_position()`
4. [Interactive commands](#4-interactive-commands): set `interactive = True`
5. [No more default command](#5-no-more-default-command): people type the command
6. [Descriptions](#6-descriptions): docstrings and `help=` are read by other programs
7. [Running commands](#7-running-commands): `run()`, `perform()` and per-run cleanup
8. [Custom handlers and UIs](#8-custom-handlers-and-uis)
9. [Conformance tests](#9-conformance-tests) with `WizLibTestCase.protocol()`

The changes are listed in the [changelog](https://github.com/SteamWiz/WizLib/blob/main/CHANGELOG.md), and the reasons for them in the [design note](design/app-protocol.md).

## 1. Declare the inputs

WizLib 5.0 removes `add_args()` from commands and handlers. Each command declares its inputs as annotated class attributes whose values are `Input`s (see [Declared inputs](command.md#declared-inputs)), and WizLib renders the command line, and the protocol's description of the command, from them. Replace each `parser.add_argument()` call with an `Input` declaration, for example:

| `add_args()` | Declaration |
|---|---|
| `parser.add_argument('--style')` | `style: str = Input()` |
| `parser.add_argument('--value', type=float)` | `value: float = Input()` |
| `parser.add_argument('--curve', '-c')` | `curve: str = Input(short='c')` |
| `parser.add_argument('song', default='yum', nargs='?')` | `song: str = Input('yum', positional=True)` |
| `parser.add_argument('--all', action='store_true')` | `all: bool = Input()` |
| `parser.add_argument('--tag', action='append')` | `tag: list[str] = Input()` |
| `parser.add_argument('--queue', '-q', dest='queue_name')` | `queue_name: str = Input(name='queue', short='q')` |
| `parser.add_argument('args', nargs=argparse.REMAINDER)` | `args: list[str] = Input(rest=True)` (see [below](#passing-arguments-through)) |
| `parser.add_argument('--yes', '-y', action='store_true')` | nothing: declare `confirms = True` (see [step 2](#confirmations-become-confirm)) |

An `add_args()` that doesn't call `super().add_args()` drops its parent's inputs: assign `NO_INPUT` (from `wizlib.inputs`) to each one it drops.

A handler declares its app-level option the same way, as an input named like the handler (see [Handler options](command.md#handler-options)). A handler's `default` class attribute becomes the default of that declaration:

```python
# WizLib 4.x
class MoodHandler(Handler):
    name = 'mood'
    default = 'calm'

# WizLib 5.0
class MoodHandler(Handler):
    name = 'mood'
    mood: str = Input('calm', short='m')
```

### Passing arguments through

A command that passes the rest of its command line to another program used `nargs=argparse.REMAINDER`. Declare a `list[str]` input with `rest=True` instead (see [Passing arguments through](command.md#passing-arguments-through)); the command line stays the same:

```python
# WizLib 4.x
class DescribeCommand(MyAppCommand):
    name = 'describe'

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        parser.add_argument('app')
        parser.add_argument('args', nargs=argparse.REMAINDER)

# WizLib 5.0
class DescribeCommand(MyAppCommand):
    """Describe another app"""

    name = 'describe'
    program: str = Input(name='app', positional=True, required=True,
                         help='The app to describe')
    args: list[str] = Input(rest=True, help='Arguments for the app')
```

`myapp describe busy --config x -v` still gives `args == ['--config', 'x', '-v']`, and `args` is `[]` (not `None`) when nothing follows. One difference: argparse dropped a `--` right after `app` (`myapp describe busy -- x` gave `['x']`), and WizLib keeps it (`['--', 'x']`). The rest input must come after every other positional input. (`app` is a `WizCommand` member, so the attribute is `program`, with `app` as its external name.)

`rest=` is new in WizLib 5.1. The codemod doesn't write it: it warns that `nargs='...'` can't be expressed and leaves the argument out, so add the declaration by hand.

### Using the codemod

The codemod writes the declarations for you. Install WizLib 5.0, then run it from the directory you'd run the app from, against the app's code while it still has its `add_args()` methods:

```
python -m wizlib.migrate myapp:MyApp
```

The argument is `module:AppClass`. The codemod imports the app, builds each command's and handler's parser the 4.x way (calling `add_args()`), and prints:

- **For each class, the declarations to paste into its body**: only what differs from its parent class, and `attr = NO_INPUT` for an input the class drops (an `add_args()` that doesn't call `super()`). Every class in the command family is compared with its parent, including intermediate classes with no `name`, and classes that don't override `add_args()` but change what it adds (for example through a class attribute that it reads, like `choices=cls.states`). A class with nothing to declare gets `pass`. Handlers in WizLib 4.x style (a `default` attribute, or their own `add_args()`) are included; handlers that already declare inputs, like WizLib's own, are left out.
- **Notes** where a declaration replaces a class attribute of the same name (delete the old attribute: the declared default comes from argparse's `default=`, not from the class attribute), where a handler's `default` attribute is no longer used, where the base command's `default` attribute (the default command) is no longer used, and for each class that defines `handle_vals()`.
- **Warnings**, naming the class and the argument, for anything the declarations can't express, such as an option whose value is optional (`nargs='?'` on an option), `store_false`, `store_const`, `count`, custom `Action` classes, `type=` other than `int`, `float` or `str`, `metavar=` on an option, a fixed `nargs`, more than one long or short option string, a required mutually exclusive group, `set_defaults()`, and positionals whose order changes. Each warning tells you what the declaration does instead (or that the argument is left out), and appears once, in the class that introduces it.
- **An equivalence report**: it parses generated sample command lines (no arguments, each option alone and with valid and invalid values, pairs of options, zero to several positionals) with the old parser and with the one rendered from the declarations, and lists every difference with the command line and both results. Command lines that both parsers reject count as the same.

The output is valid Python, with everything but the declarations commented out. It writes no files: you paste the declarations in and delete `add_args()`. It exits with status 1 if the report has differences, and 0 if it's clean. For example (shortened):

```python
# test.migrate_app.command
class QueueCommand(OldCommand):
    queue_name: str = Input('tasks', name='queue', short='q',
                            help='Queue to work on')
    filter: list[str] = Input(positional=True, help='Items to act on')

# test.migrate_app.command.add_command
class AddCommand(QueueCommand):
    # Note: replaces the class attribute pop = False
    pop: bool = Input(short='p')
    when: str = Input(short='w', help='Plan it for this date')
    markup: str = Input(positional=True, required=True, help='The new item')
    filter = NO_INPUT

# test.migrate_app.command.view_command
class ViewCommand(QueueCommand):
    list: bool = Input(short='l', help='One per line')
    tag: typing.List[str] = Input(short='t', choices=['red', 'green'])
    dry_run: bool = Input(name='dry-run')


# Equivalence report
#
# Parsed 246 sample command lines for 11 classes with the old parser and with
# the one rendered from the declarations.
#
# Note: a flag that is not given is now None instead of False, so provided()
# no longer counts it as given. Not counted as a difference:
# OldCommand.verbose, AddCommand.pop, ViewCommand.list, ViewCommand.dry_run
#
# No differences.
```

Work through the report until it's clean, or until each remaining difference is one you've decided to accept (for example a quirk of the old parser that was a bug). Then paste the declarations, delete every `add_args()`, and delete the class attributes the notes name.

Things to know:

- A `store_true` flag is declared with no default, so it's `None` (not argparse's `False`) when not given, and `provided()` doesn't count it as given. The report lists these flags in a note rather than as differences. Check any code that tests such a flag with `is False`.
- In a class with an input named like a builtin used in annotations (such as `list`), the codemod writes `typing.List[...]` (or `builtins.int` and so on) for that class's annotations, so add `import typing` or `import builtins` to the module. See [Rules](command.md#rules).
- An argument whose attribute is reserved (such as `--confirm`, see [Rules](command.md#rules)) gets a warning: rename the attribute in the declaration and in the command's code, and keep the external name with `name=`.
- It doesn't convert `handle_vals()` to `prepare()` (it notes each class that defines one; while the codemod runs, such classes load without the usual `TypeError`), and doesn't add `label=`s for inputs that `handle_vals()` asks for; do those by hand, in the next step.
- The colour constants `RED` and `RESET` moved from `wizlib.app` to `wizlib.cli`; fix any imports of them.

## 2. Prepare instead of `handle_vals()`

WizLib 5.0 runs a command in two phases (see [Two phases](command.md#two-phases)): `prepare()` checks and completes the inputs, with no lasting side effects, and `execute()` does the work. `prepare()` replaces `handle_vals()`, and **commands no longer prompt**: they record what they need, and the caller decides what to do. Another program resubmits with more inputs; the command line asks the person at the terminal, in the same run, so people keep the prompts they're used to.

A command class that still defines `handle_vals()` raises `TypeError` when it's created, so the app won't import until every one is converted. For each:

1. Rename `handle_vals()` to `prepare()`, and call `super().prepare()` first.
2. Replace each prompt for a missing input with a declaration or a `need()` (below).
3. Replace each confirmation with `confirm()` (below).
4. Move anything that saves, sends or otherwise lasts into `execute()`. `prepare()` may read storage and change things in memory, but it may run more than once for one command (after each answer on the command line), and its work is thrown away if anything's missing.
5. Replace other calls to `self.app.ui.get_text()` and `get_option()` in commands. Commands only call `ui.send()`.

### Prompts become `required=` and `label=`, or `need()`

A prompt for an input that's always needed becomes `required=True` with a `label=` on its declaration. WizLib then reports it as `missing` when it isn't given, before `prepare()` runs, and the command line asks for it with the label:

```python
# WizLib 4.x
@classmethod
def add_args(cls, parser):
    super().add_args(parser)
    parser.add_argument('markup', nargs='?')

def handle_vals(self):
    super().handle_vals()
    if not self.provided('markup'):
        self.markup = self.app.ui.get_text('Item: ')

# WizLib 5.0
markup: str = Input(positional=True, required=True, label='Item',
                    help='The new item')
```

A prompt that depends on other values, or a check that the value is acceptable, becomes a call to `need(input, problem, message, choices=None, default=None)`, where `problem` is `'missing'` or `'invalid'`:

```python
def prepare(self):
    super().prepare()
    if not self.when and not self.has_repeat_rule():
        self.need('when', 'missing', "When should it come back?")
```

The declared constraints (required inputs, types, `choices=` and exclusive `group=`s) are checked before `prepare()` runs, so `prepare()` can rely on them and doesn't need to check them again.

### Confirmations become `confirm()`

A command that asks "are you sure?" declares `confirms = True` and calls `self.confirm(message, preview=None)`, usually at the end of `prepare()`, once it knows what was selected. WizLib renders `--yes`/`-y` for it, so delete any `--yes` the command declared itself, and any confirmation helper the app had. The command reads `self.confirmed` (or `confirm()`'s return value) where it used to read `self.yes`:

```python
# WizLib 4.x
class DeleteCommand(MyAppCommand):
    name = 'delete'

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        parser.add_argument('item', nargs='?')
        parser.add_argument('--yes', '-y', action='store_true')

    def handle_vals(self):
        super().handle_vals()
        if not self.provided('item'):
            self.item = self.app.ui.get_text('Item: ')
        self.found = self.app.storage.find(self.item)
        if not self.yes:
            self.ask_to_confirm(f"Delete {self.item}?")  # the app's helper
        self.app.storage.mark_deleted(self.found)

    @MyAppCommand.wrap
    def execute(self):
        self.app.storage.save()
        self.status = f"Deleted {self.item}"


# WizLib 5.0
class DeleteCommand(MyAppCommand):
    """Delete an item"""

    name = 'delete'
    confirms = True
    item: str = Input(positional=True, required=True, label='Item',
                      help='The item to delete')

    def prepare(self):
        super().prepare()
        self.found = self.app.storage.find(self.item)
        if not self.found:
            self.need('item', 'invalid', f"No item {self.item}")
        else:
            self.confirm(f"Delete {self.item}?", preview=str(self.found))

    @MyAppCommand.wrap
    def execute(self):
        self.app.storage.mark_deleted(self.found)
        self.app.storage.save()
        self.status = f"Deleted {self.item}"
```

A command that calls `confirm()` without `confirms = True` raises `TypeError`. An input of a confirming command can't be named `yes` or have the short option `y`.

On the command line, `myapp delete` at a terminal asks for the item and then for confirmation, as before; `myapp delete draft --yes` doesn't ask; and without a terminal (in a script), a command that still needs something prints what it needs to stderr and exits with status 2, instead of waiting for an answer that can't come.

## 3. Selections by position

A command that selects things by their position (a number in a list, as in `myapp done 3`, or a default such as "the top item" when nothing is selected) calls `self.by_position(message)` in `prepare()` once it has resolved the selection that way:

```python
def prepare(self):
    super().prepare()
    self.selected = self.resolve(self.filter or [1])
    if self.selected_by_number():
        ids = ' '.join(f"id:{i.id}" for i in self.selected)
        self.by_position(f"Selected by position; resubmit with {ids}")
    self.confirm(f"Done {len(self.selected)} item(s)?",
                 preview=[i.text for i in self.selected])
```

Positions can change before another program resubmits a request, so a request that selects by position never gets `needs`: if anything is missing, the outcome is the `incomplete` error instead, with the same issues, and `message` tells the caller how to select the same things stably (by ID, if the app has IDs). The rule doesn't apply on the command line, which asks for what's needed within the same run. See [`by_position()`](command.md#by_positionmessagenone).

## 4. Interactive commands

Set `interactive = True` on a command that needs a person at a terminal, such as one that opens an editor or a desktop viewer (set it on a shared base class to cover all of them; it's inherited). It runs on the command line as before. In protocol mode it's refused with the `interactive` error, rather than started with no terminal to work with. See [`interactive`](command.md#interactive).

## 5. No more default command

WizLib 4.x ran a default command (named by the `default` attribute of the app's base command) when an app was started without one. WizLib 5.0 removes default commands, with the separate parser that handled them: starting an app with no command (or with only app-level options, such as `--config`) starts [protocol mode](wiz-app.md#protocol-mode), which reads JSON requests on stdin.

- Delete the `default` attribute from the base command. The codemod notes it.
- Update the app's docs, scripts, shell aliases and tests that run it without a command, to name the command. For example, Busy's plain `busy` becomes `busy simple`.
- `WizApp.run()` with no command (as from `parse_run()` with no arguments) prints the usage to stderr and returns 2.

An unknown command, or arguments left over after the command's, are now a usage error: one line to stderr, exit status 2, and nothing runs.

## 6. Descriptions

The command's docstring and each input's `help=` are no longer just for `--help`: the protocol's `describe` gives them to other programs as the command's and inputs' descriptions, and those programs (and the people and models using them) decide what to call based on them. Write a docstring for every command and a `help=` for every input, saying what it does in terms of the app's data, not its command line. The docstring's first paragraph is also the command's summary in `myapp --help`. Docstrings aren't inherited from base commands.

The app's own description (`describe`'s `app.description`) is the app class's docstring, or its `description` attribute, and its version is the installed distribution's version, or its `version` attribute (see [WizApp](wiz-app.md#required-attributes)).

## 7. Running commands

`WizApp.run()` now performs the command with `WizApp.perform()`, prints the outcome as the command line does, and returns an exit status (0, or 2 when a command still needs something and there's no terminal). `perform(command, inputs, confirm=False, stream=None, ...)` is what other programs use: it returns an `Ok` or `Needs` outcome, or raises an error, rather than printing (see [Performing a command](wiz-app.md#performing-a-command)).

- An app that overrode `run()` for work after each command, such as releasing a lock on storage, overrides `cleanup()` instead. `perform()` calls it once at the end of every run, whatever the outcome.
- In protocol mode each request runs on a new app instance, and config is re-read for each, so nothing carries over between requests except what's on disk.
- In protocol mode stdin carries the requests, so the `StreamHandler` never reads it; a command's `app.stream.text` comes from the request's `stream` field instead.

## 8. Custom handlers and UIs

- **Handlers**: `Handler.add_args()` and `Handler.default` are gone. Declare the handler's option as in [step 1](#1-declare-the-inputs); `setup()` receives the parsed value, or else the declared default.
- **UIs**: the base `UI` now declares `get_text()` and `get_option()` as well as `send()`, and they raise `NotImplementedError` unless a UI implements them. Only the command line calls them, to ask for what a command needs. A custom UI that the command line uses implements both (see [UIHandler](ui-handler.md)).

## 9. Conformance tests

Add tests of the app's protocol surface with `WizLibTestCase.protocol(app_cls, *requests, options=None)`. It runs a protocol session in-process and returns the responses, parsed, in order (see [Testing protocol mode](testing.md#testing-protocol-mode)). Cover at least `describe` and, for the main commands, each outcome they can give: `ok`, `needs` for each kind of issue, and `incomplete` for selections by position:

```python
from wizlib.test_case import WizLibTestCase

from myapp import MyApp


def run(id, command, inputs=None, confirm=False):
    params = {'command': command, 'inputs': inputs or {}}
    if confirm:
        params['confirm'] = True
    return {'jsonrpc': '2.0', 'id': id, 'method': 'run', 'params': params}


class TestProtocol(WizLibTestCase):

    def test_describe(self):
        [response] = self.protocol(
            MyApp, {'jsonrpc': '2.0', 'id': 1, 'method': 'describe'})
        result = response['result']
        self.assertEqual(1, result['protocol'])
        delete = next(c for c in result['commands'] if c['name'] == 'delete')
        self.assertTrue(delete['confirms'])
        self.assertEqual(['item'], delete['inputs']['required'])

    def test_delete_needs_item_then_confirmation(self):
        responses = self.protocol(
            MyApp,
            run(1, 'delete'),
            run(2, 'delete', {'item': 'draft'}),
            run(3, 'delete', {'item': 'draft'}, confirm=True),
            options={'config': {'myapp': {'dir': self.tmpdir}}})
        issues = responses[0]['result']['issues']
        self.assertEqual(('item', 'missing'),
                         (issues[0]['input'], issues[0]['problem']))
        issues = responses[1]['result']['issues']
        self.assertEqual('confirm', issues[0]['problem'])
        self.assertEqual('ok', responses[2]['result']['outcome'])
```

`options` are the app-level options, keyed by name as `describe` lists them; a dict as `config` injects config data. Run the app's existing tests too: the command line goes through the same `prepare()` and `execute()`, and tests that typed answers at prompts need `patch_terminal()` along with `patch_ttyin()` now, since `WizLibTestCase` has no terminal otherwise (see [Testing UI interactions](testing.md#testing-ui-interactions)).
