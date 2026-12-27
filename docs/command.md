# Command

In WizLib, "commands" are actually subcommands in the shell sense. A WizLib-based application is a shell command (e.g., `myapp`), and the "commands" within it are subcommands (e.g., `myapp create ...`). These subcommands define the various actions your application can perform.

## Command Organization

Commands live in the `command/` directory and inherit from a single base command, which itself inherits from `WizCommand`. This structure allows WizLib to automatically discover and register all commands in your application.

The base command class is typically defined in `command/__init__.py`, and individual command classes are defined in separate files within the `command` directory, following the naming pattern `<command_name>_command.py`.

## Command Implementation

When implementing a command, you:

1. Define a `name` attribute that users will type to invoke the command
2. Write a docstring, which is the command's description
3. Declare the command's inputs
4. Override `prepare` (optional) to check and complete the values, and `execute` to perform the command's action

## Declared Inputs

A command declares each of its inputs once, as an annotated class attribute whose value is an `Input` (from `wizlib.inputs`). WizLib renders the command line from the declarations, and the same declarations describe the command to other interfaces (the app protocol's `describe`).

```python
from wizlib.inputs import Input, NO_INPUT

from myapp.command import MyAppCommand


class QueueCommand(MyAppCommand):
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
                        label='Item', help='The new item')
    filter = NO_INPUT
```

This gives:

```
$ myapp add --help
usage: myapp add [--help] [--queue QUEUE] [--pop] [--when WHEN] [markup]

Add an item to the end of a queue

positional arguments:
  markup                The new item

options:
  --help, -h
  --queue QUEUE, -q QUEUE
                        Queue to work on
  --pop, -p             Add it at the top instead
  --when WHEN, -w WHEN  Plan it for this date instead
```

`Input(default=None, *, name=None, short=None, positional=False, help=None, choices=None, required=False, label=None, group=None)`

### Rules

- **Types**: the annotation gives the type: `str`, `int`, `float`, `bool`, or `list[...]` of one of those. An input without an annotation, or with another type, raises `TypeError`.
- **Names**: the attribute is what the command's code uses (`self.queue_name`). `name=` is the external name every interface shows: `--queue` on the command line, `queue` in the schema. It defaults to the attribute name.
- **Reserved attributes**: an input's attribute can't be the name of a `WizCommand` member, such as `issues`, `confirm`, `confirmed`, `need`, `prepare`, `by_position`, `execute`, `provided`, `app`, `status`, `interactive`, `confirms` or `name`; the class raises `TypeError`. Pick another attribute and keep the external name with `name=`, as in `issue_list: list[str] = Input(name='issues')`.
- **Inheritance**: inputs are inherited. A subclass redeclares an input to change it and assigns `NO_INPUT` to drop one.
- **Values**: `Input` is a non-data descriptor, so `self.markup` reads the value given, or else the default. Assigning `self.markup = ...` (for example in `prepare`) sets the value.
- **Meaning shared by every interface**: `help`, `default`, `choices` (a list, or a callable that takes the app, for choices known only at run time), `required`, `label` (the short text used when asking a person for it) and `group` (inputs of the same group are mutually exclusive).
- **Command line only**: `short=` (the one-letter option, `-q`) and `positional=` (a positional argument instead of an `--option`). Other interfaces ignore them.
- **Description**: the command's own docstring is its description in `myapp <command> --help`, and its first paragraph is the summary in `myapp --help`. Docstrings aren't inherited from base commands.
- **Handlers** declare the app-level options the same way (see below).

An input named like a builtin (such as `list`) shadows the builtin in the rest of the class body, so a later `list[str]` annotation there fails. Use `typing.List[str]` or `from __future__ import annotations` in that module.

### Rendering on the command line

Each command's parser is rendered from its inputs, in declaration order (base classes first):

| `Input` | Command line (argparse) |
|---|---|
| `str`, `int`, `float` | `type=int` or `type=float` as needed (none for `str`) |
| `bool` | `action='store_true'`; the value is `None` (not `False`) unless given or a default is declared. A `bool` can't be positional. |
| `list[T]` | `nargs='*'` when positional; `action='append'` when an option (`-t a -t b`) |
| `choices=` | `choices=` for a list; callable choices aren't checked on the command line |
| `default=` | `default=` |
| `help=` | `help=` |
| `required=True` | positional: `nargs=None` (`'+'` for a list); option: `required=True`; unless the input has a `label` |
| `group=` | a mutually exclusive group (for a group with more than one input) |

Options are named `--<name>` and `-<short>`; the parsed value goes to the attribute. A positional is shown with its `name`. A positional that isn't required is optional (`nargs='?'`, or `'*'` for a list).

**A required input with a `label` is optional on the command line** (`nargs='?'`, `'*'` for a list, or an option that isn't required), so a person can leave it out and be asked for it. Other interfaces still list it as required.

## Handler Options

Handlers declare their app-level options with `Input` too, as an attribute with the handler's `name`, and the app's options (before the command name) are rendered from them:

```python
class ConfigHandler(Handler):
    name = 'config'
    config: str = Input(short='c', help='Path to a YAML config file')
```

The parsed value, or else the input's default, is passed to the handler's `setup()`. WizLib's handlers declare `--config`/`-c`, `--stream`/`-s` and `--ui`/`-u` (default `shell`).

## Two Phases

A command runs in two phases:

1. **`prepare()`** checks and completes the inputs: it computes defaults, resolves selections, validates, and reports what's missing or wrong. It **has no lasting side effects**: it may read storage and change things in memory, but it saves nothing.
2. **`execute()`** does the work and returns the result.

`WizApp.perform()` (see [WizApp](wiz-app.md)) runs them. First it checks the given values against the declared constraints: required inputs, types, choices and exclusive groups (`group=`). Then it calls `prepare()`, and then `execute()`, but only if no issues were found. A command doesn't prompt; it records *issues*, and the caller decides what to do with them (another program resubmits with more inputs; the command line asks the person at the terminal, see [On the command line](#on-the-command-line)).

If the declared constraints fail, `prepare()` doesn't run (so it can rely on the values being of the declared types and choices), and the outcome lists the constraint issues. Otherwise every issue `prepare()` records is returned together.

### The `prepare` Method

```python
def prepare(self):
    super().prepare()
    if not self.when and not self.has_repeat_rule():
        self.need('when', 'missing', "When should it come back?")
    self.confirm(f"Done {self.summarize()}", preview=self.selected_items_list)
```

Always call `super().prepare()` first. `prepare()` replaces WizLib 4's `handle_vals()`, and a command that still defines `handle_vals()` raises `TypeError` when its class is created: rename it, move anything that saves into `execute()`, and replace prompts with `need()` and `confirm()` (a `ui.get_text()` for a missing input usually becomes `required=True` with a `label=` on the declaration).

The `provided()` method (which you should not override) helps you check if an input was provided. It counts `False` as provided, which is why `bool` inputs default to `None`.

### `need(input, problem, message, choices=None, default=None)`

Records an issue with an input:

- `input`: the input's attribute name or external name (an attribute name is reported as its external name)
- `problem`: `'missing'` (a value is needed) or `'invalid'` (the value isn't acceptable)
- `message`: text for a person: a short label to ask for the value with, or what's wrong
- `choices`, `default`: optional, the acceptable values and a suggested one

The declared constraints produce the same issues: a missing required input is `missing`, with the input's `label` (or its name) as the message; a value of the wrong type, a value not in `choices`, or a second input of an exclusive group is `invalid`.

### `confirm(message, preview=None)`

Asks for confirmation, unless the request confirmed (`perform(..., confirm=True)`, or `--yes` on the command line). It records a `confirm` issue with the question in `message` and, optionally, a `preview` of what would happen: text, or a list of lines. It returns whether the request confirmed. Since whether a confirmation is needed often depends on what was selected, call it at the end of `prepare()`.

Only a command that declares `confirms = True` may call `confirm()`; otherwise it raises `TypeError`. See [`confirms`](#confirms).

### `confirms`

A class attribute, default `False`, inherited by subclasses. Set `confirms = True` on a command that may ask for confirmation with `confirm()`. The command line then offers `--yes`/`-y` on it (and only on such commands), which confirms without asking:

```python
class DeleteCommand(MyAppCommand):
    """Delete an item"""

    name = 'delete'
    confirms = True
    item: str = Input(positional=True, required=True, label='Item')

    def prepare(self):
        super().prepare()
        self.confirm(f"Delete {self.item}?")
```

```
$ myapp delete --help
usage: myapp delete [--help] [--yes] [item]
...
  --yes, -y   Confirm without asking
```

An input of a confirming command can't be named `yes` or have the short option `y`: building the parser raises `TypeError`.

### `by_position(message=None)`

Call it in `prepare()` when the command resolved a selection by position: a number in a list, or a default such as "the top item". Positions can change before a request is resubmitted, so **a request that selects by position never gets `Needs`**: if any issues are recorded, the outcome is the `Incomplete` error instead, with the same issues. `message` tells the caller how to select the same things stably, for example by naming their IDs. A positional request with every input and `confirm` given runs at once.

The rule applies to other programs, not to the command line, which deals with issues within the same run.

### `interactive`

A class attribute, default `False`, inherited by subclasses. Set `interactive = True` on a command that needs a person at a terminal, such as one that opens an editor or a viewer. It runs on the command line as usual, and `perform()` refuses it (the `Interactive` error) unless called with `cli=True`.

### On the command line

The command line calls `perform()`, with `confirm=True` if `--yes` was given. If the outcome is `Needs`, what happens depends on whether a person is at the terminal (stdin is a terminal).

**At a terminal**, the command line asks for each issue through the app's UI, and keeps going, in the same run, on the same command and app:

- For `missing` and `invalid` inputs, it asks with the UI's `get_text()`, using the issue's message (the label) or, for an invalid input, the input's label or name as the prompt, after showing what's wrong. The issue's `choices` are offered for completion and its `default` is filled in. The answer is converted to the input's type (a list is split like a shell line); a blank answer leaves it as it was, and an answer that's still wrong is asked for again.
- Once the inputs are right, for each `confirm` issue it shows the preview (with `send()`) and asks the question with a yes/no chooser (`get_option()`, yes by default). Answering no cancels the command: it prints "Cancelled" to stderr and exits with status 0, as any cancellation does.

The answers are checked against the declared constraints, set on the same command, and its `prepare()` runs again; this repeats until there are no issues, and then `execute()` runs. An issue the command line can't ask for (one about something that isn't a declared input) ends the run as below. So people keep the prompts they're used to, including for selections by position:

```
$ myapp paint red -n 0
At least one coat
coats: 2
2 coat(s) of red
Paint the wall red? [yes] (n)o: y
The wall is red
```

**Without a terminal** (in a script or a pipeline), it prints the issues to stderr and exits with status 2, for example:

```
$ myapp paint red -n 0 < /dev/null
invalid coats: At least one coat
confirm: Paint the wall red?
  0 coat(s) of red
```

Commands only ever call `ui.send()`; asking is the command line's job.

## The `execute` Method

This method performs the actual command action and returns a result string.

**Method Signature:**
```python
@BaseCommand.wrap
def execute(self):
    # Perform the command action
    return "Result string"
```

**Example:**
```python
@MyAppCommand.wrap
def execute(self):
    # Process the file
    result = process_file(self.filename, verbose=self.verbose)

    # Set a status message (printed to stderr)
    self.status = f"Processed {self.filename} successfully"

    # Return the result (printed to stdout)
    return result
```

**Important:**
1. Use the `@BaseCommand.wrap` decorator (replacing `BaseCommand` with your actual base command class name) to ensure proper method wrapping.
2. The string returned by `execute()` is printed to stdout.
3. Setting `self.status` will print a message to stderr, following the Unix convention of separating normal output from status messages.

## Command Cancellation

If a command needs to be cancelled, it can raise a `CommandCancellation` exception (or `AppCancellation`, from `wizlib.app`), in `prepare()` or `execute()`. The outcome is the `Cancelled` error with the exception's message; the command line prints the message to stderr and exits with status 0.

```python
from wizlib.command import CommandCancellation

def prepare(self):
    super().prepare()
    if self.app.config.get('myapp-readonly'):
        raise CommandCancellation("Read-only")
```

## Complete Example

Here's a complete example of a command implementation:

```python
import os
import sys

from wizlib.inputs import Input

from myapp.command import MyAppCommand


class ProcessCommand(MyAppCommand):
    """Process a file

    Converts the file to the chosen format and prints the result."""

    name = 'process'
    confirms = True
    filename: str = Input(positional=True, required=True, label='Filename',
                          help='File to process')
    format: str = Input('json', short='f', choices=['json', 'xml', 'yaml'],
                        help='Output format')
    verbose: bool = Input(short='v', help='Enable verbose output')

    def prepare(self):
        super().prepare()
        # A missing filename is reported by WizLib, from required=True; here
        # it's given, so check it
        if not os.path.exists(self.filename):
            self.need('filename', 'invalid',
                      f"File not found: {self.filename}")
        self.confirm(f"Process {self.filename}?")

    @MyAppCommand.wrap
    def execute(self):
        if self.verbose:
            print(f"Processing {self.filename} in {self.format} format...",
                  file=sys.stderr)
        result = process_file(self.filename, format=self.format)
        self.status = f"Processed {self.filename} successfully"
        return result
```

## Upgrading from `add_args()`

WizLib 5.0 removes `add_args()` from commands and handlers. Replace each `parser.add_argument()` call with an `Input` declaration, for example:

| `add_args()` | Declaration |
|---|---|
| `parser.add_argument('--style')` | `style: str = Input()` |
| `parser.add_argument('--value', type=float)` | `value: float = Input()` |
| `parser.add_argument('--curve', '-c')` | `curve: str = Input(short='c')` |
| `parser.add_argument('song', default='yum', nargs='?')` | `song: str = Input('yum', positional=True)` |
| `parser.add_argument('--all', action='store_true')` | `all: bool = Input()` |
| `parser.add_argument('--tag', action='append')` | `tag: list[str] = Input()` |

A handler's `default` class attribute becomes the default of its declared option.

### Using the codemod

The codemod writes the declarations for you. Install WizLib 5.0, then run it from the directory you'd run the app from, against the app's code while it still has its `add_args()` methods:

```
python -m wizlib.migrate myapp:MyApp
```

The argument is `module:AppClass`. The codemod imports the app, builds each command's and handler's parser the 4.x way (calling `add_args()`), and prints:

- **For each class, the declarations to paste into its body**: only what differs from its parent class, and `attr = NO_INPUT` for an input the class drops (an `add_args()` that doesn't call `super()`). Every class in the command family is compared with its parent, including intermediate classes with no `name`, and classes that don't override `add_args()` but change what it adds (for example through a class attribute that it reads, like `choices=cls.states`). A class with nothing to declare gets `pass`. Handlers in WizLib 4.x style (a `default` attribute, or their own `add_args()`) are included; handlers that already declare inputs, like WizLib's own, are left out.
- **Notes** where a declaration replaces a class attribute of the same name (delete the old attribute: the declared default comes from argparse's `default=`, not from the class attribute), and where a handler's `default` attribute is no longer used.
- **Warnings**, naming the class and the argument, for anything the declarations can't express, such as an option whose value is optional (`nargs='?'` on an option), `store_false`, `store_const`, `count`, custom `Action` classes, `type=` other than `int`, `float` or `str`, `metavar=` on an option, a fixed `nargs`, more than one long or short option string, a required mutually exclusive group, `set_defaults()`, and positionals whose order changes. Each warning tells you what the declaration does instead (or that the argument is left out), and appears once, in the class that introduces it.
- **An equivalence report**: it parses generated sample command lines (no arguments, each option alone and with valid and invalid values, pairs of options, zero to several positionals) with the old parser and with the one rendered from the declarations, and lists every difference with the command line and both results. Command lines that both parsers reject count as the same.

The output is valid Python, with everything but the declarations commented out. It writes no files: you paste the declarations in and delete `add_args()`. It exits with status 1 if the report has differences, and 0 if it's clean.

```python
# test.migrate_app.command.view_command
class ViewCommand(QueueCommand):
    list: bool = Input(short='l', help='One per line')
    tag: typing.List[str] = Input(short='t', choices=['red', 'green'])
    dry_run: bool = Input(name='dry-run')
```

Things to know:

- A `store_true` flag is declared with no default, so it's `None` (not argparse's `False`) when not given, and `provided()` doesn't count it as given. The report lists these flags in a note rather than as differences. Check any code that tests such a flag with `is False`.
- In a class with an input named like a builtin used in annotations (such as `list`), the codemod writes `typing.List[...]` (or `builtins.int` and so on) for that class's annotations, so add `import typing` or `import builtins` to the module. See the note under "Rules" above.
- An argument whose attribute is reserved (such as `--confirm`, see "Rules" above) gets a warning: rename the attribute in the declaration and in the command's code, and keep the external name with `name=`.
- It doesn't convert `handle_vals()` to `prepare()` (it notes each class that defines one; while the codemod runs, such classes load without the usual `TypeError`), and doesn't add `label=`s for inputs that `handle_vals()` asks for; do those by hand (see [Two Phases](#two-phases)).
