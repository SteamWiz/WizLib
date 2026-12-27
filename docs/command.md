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
4. Override `handle_vals` (optional) to process the values, and `execute` to perform the command's action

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
- **Inheritance**: inputs are inherited. A subclass redeclares an input to change it and assigns `NO_INPUT` to drop one.
- **Values**: `Input` is a non-data descriptor, so `self.markup` reads the value given, or else the default. Assigning `self.markup = ...` (for example in `handle_vals`) sets the value.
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

## The `handle_vals` Method

This method processes and validates the input values. It's also where you can prompt for missing values or set calculated values.

**Method Signature:**
```python
def handle_vals(self):
    super().handle_vals()
    # Process values here
```

**Example:**
```python
def handle_vals(self):
    super().handle_vals()  # Always call the superclass method first

    # Check if an input was provided, prompt if not
    if not self.provided('filename'):
        self.filename = self.app.ui.get_text('Filename: ')
```

**Important:** Always call `super().handle_vals()` at the beginning of your implementation to ensure proper inheritance.

The `provided()` method (which you should not override) helps you check if an input was provided by the user. It counts `False` as provided, which is why `bool` inputs default to `None`.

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

If a command needs to be cancelled, it can raise a `CommandCancellation` exception:

```python
from wizlib.command import CommandCancellation

def handle_vals(self):
    super().handle_vals()
    if not self.provided('filename'):
        raise CommandCancellation("No filename provided")
```

## Complete Example

Here's a complete example of a command implementation:

```python
import os
import sys

from wizlib.command import CommandCancellation
from wizlib.inputs import Input

from myapp.command import MyAppCommand


class ProcessCommand(MyAppCommand):
    """Process a file

    Converts the file to the chosen format and prints the result."""

    name = 'process'
    filename: str = Input(positional=True, required=True, label='Filename',
                          help='File to process')
    format: str = Input('json', short='f', choices=['json', 'xml', 'yaml'],
                        help='Output format')
    verbose: bool = Input(short='v', help='Enable verbose output')

    def handle_vals(self):
        super().handle_vals()
        # Required with a label, so optional on the command line: ask for it
        if not self.provided('filename'):
            self.filename = self.app.ui.get_text('Filename: ')
        if not os.path.exists(self.filename):
            raise CommandCancellation(f"File not found: {self.filename}")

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
- It doesn't convert `handle_vals()`, and doesn't add `label=`s for inputs that `handle_vals()` asks for; do those by hand.
