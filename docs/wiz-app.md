# WizApp

The `WizApp` class is the root of all WizLib-based CLI applications. It serves as the entry point and orchestrator for your command-line application.

## Overview

Applications that use the WizLib framework inherit from WizApp and define required attributes to configure the application behavior. The WizApp class handles argument parsing, command execution, and error handling.

## Required Attributes

When creating a class that inherits from WizApp, you need to define these attributes:

| Attribute | Description |
|-----------|-------------|
| `name` | Name of the application, used in argparse and configuration |
| `base` | Base command class, typically defined in command/__init__.py |
| `handlers` | List of Handler classes used by this app |

## Available Methods

WizApp provides the following methods that you can use without overriding:

| Method | Description |
|--------|-------------|
| `main()` | Class method to call from a `__main__` entrypoint |
| `start(*args, debug=False)` | Class method to call from a Python entrypoint |
| `initialize()` | Class method that sets up the app's parser (`parser`), with a subparser per command |
| `perform(command, inputs=None, confirm=False, stream=None, cli=False, fulfil=None)` | Run a command in two phases and return its outcome (see below) |
| `run(**vals)` | Perform a command from parsed command line values and print the outcome as the command line does, asking for what the command needs if a person is at the terminal; returns the exit status (0, or 2 if the command needs more and there's no terminal, or no command is given) |
| `parse_run(*args)` | For testing, parse just the command part and run |
| `cleanup()` | Per-run cleanup, called at the end of every `perform()`; override it (see below) |

**Note:** Typically, you don't need to override these methods. They provide the core functionality of the WizApp framework.

`main()`, `start()` and `initialize()` delegate to the command line interface in `wizlib/cli.py` (`cli.main(app_cls)`, `cli.start(app_cls, *args, debug=False)` and `cli.initialize(app_cls)`). The parsers are rendered from the inputs that the commands and handlers declare; see [Command](command.md).

## No default command

There's no default command: people type the command (`myapp doit`, not `myapp`). Starting an app with no command (or with only app-level options) prints the usage to stderr and exits with status 2. A later release uses "no command" for the app protocol's mode.

WizLib 4's `default` attribute on the base command, and the `dparser` that parsed it, are gone. Delete the attribute, and update any docs or scripts that run the app without a command. The codemod (`python -m wizlib.migrate`) notes the attribute.

## Basic Usage

Here's a simple example of how to define a WizApp application:

```python
# __init__.py
from wizlib.app import WizApp
from wizlib.config_handler import ConfigHandler
from wizlib.stream_handler import StreamHandler
from wizlib.ui_handler import UIHandler
from myapp.command import MyAppCommand

class MyApp(WizApp):
    name = 'myapp'
    base = MyAppCommand
    handlers = [ConfigHandler, StreamHandler, UIHandler]
```

```python
# __main__.py
from myapp import MyApp

if __name__ == '__main__':
    MyApp.main()
```

## Performing a Command

`perform()` is the core that the command line, and other programs, use to run a command:

```python
from wizlib.outcome import Needs

app = MyApp()
outcome = app.perform('add', {'markup': 'Phone mom'})
if isinstance(outcome, Needs):
    print(outcome.issues)
```

- `command` is the command's name (not an alias).
- `inputs` is a dict of values keyed by the inputs' external names (`queue`, not `queue_name`).
- `confirm=True` confirms a command that asks for confirmation.
- `stream`, if given, is the text the command reads as `app.stream.text` for this run, in place of piped stdin.
- `cli=True` is for the command line, which has a person at hand: interactive commands may run, and the position rule doesn't apply.
- `fulfil`, if given, is called with the issues instead of returning `Needs`; the command line passes one when a person is at the terminal. It returns `(inputs, confirm)`: more inputs, keyed by external name, which replace those given, and whether the person confirmed; or `None` if it can't fulfil the issues, and the outcome is `Needs`. The inputs are checked again and set on the same command, and its `prepare()` runs again, until there are no issues. Messages sent while `fulfil` runs aren't collected.

It checks the inputs against the declared constraints, calls the command's `prepare()`, and then `execute()` if nothing is missing (see [Command](command.md#two-phases)). Messages the command sends with `ui.send()` are still sent, and also collected. The outcome is one of these, from `wizlib.outcome`:

| Outcome | Fields | Meaning |
|---|---|---|
| `Ok` (returned) | `result`, `status`, `messages` | The command ran. `result` is what `execute()` returned, as text, or `None`; `status` is the command's status, or `None`. |
| `Needs` (returned) | `issues`, `messages` | The command didn't run and nothing changed. Each issue is a dict with `input`, `problem` (`missing`, `invalid` or `confirm`) and `message`, and optionally `choices`, `default` and `preview`. |
| `Incomplete` (raised) | `message`, `issues`, `messages` | The command needs more, but selected by position, so the same request isn't safe to resubmit. |
| `Failed` (raised) | `message`, `phase`, `type`, `messages` | The command raised an exception, in `phase` `'prepare'` or `'execute'`. `type` is the exception's class name, and the exception is the error's `__cause__`. |
| `Cancelled` (raised) | `message`, `messages` | The command raised `CommandCancellation` or `AppCancellation`. |
| `Interactive` (raised) | `message`, `messages` | The command is `interactive` and `cli` isn't set. |
| `InvalidParams` (raised) | `message` | An unknown command or input name, or `inputs` that isn't a dict. |

The errors are subclasses of `PerformError`, with the app protocol's error `code` (see [App protocol](protocol.md)), and `data`. Each outcome and error has `as_dict()`, which gives the protocol's form of it.

### Per-run cleanup

Override `cleanup()` for anything that has to happen after each command, whatever its outcome, such as releasing a lock on storage. `perform()` calls it at the end of every run, once, however many times the command prepared.

## Error Handling

WizApp provides built-in error handling through the following mechanisms:

- `AppCancellation`: A special exception that can be raised to cancel the application with an optional message (printed to stderr, exit status 0)
- Commands that need more: at a terminal, the person is asked (answering no to a confirmation cancels, exit status 0); otherwise the issues are printed to stderr, exit status 2
- No command: the usage is printed to stderr, exit status 2
- Arguments that don't parse (an unknown command, arguments left over, an unknown option, a bad value): one line to stderr, such as `myapp: error: unrecognized arguments: extra`, exit status 2, and the command doesn't run. This is a usage error, so there's no traceback, even in debug mode. A list positional takes the positionals that are together, so `myapp list a -q x b` leaves `b` over
- Debug mode: When debug=True is passed to start(), exceptions are re-raised for debugging
- Standard error output: When debug=False, errors are printed to stderr with appropriate formatting
