# UIHandler

The `UIHandler` manages user interactions in WizLib applications, providing a consistent interface for commands to interact with users regardless of the underlying UI implementation.

## Overview

The UIHandler serves as a proxy for the UI class family, which drives user interactions during and between command execution. It allows WizLib applications to support different user interfaces (shell, curses, web, etc.) without changing the command implementation.

## UI Types

WizLib comes with a default shell-based UI implementation, but the architecture supports multiple UI types:

- **shell**: Command-line interface with basic input/output capabilities (default)
- Future possibilities: curses, web, Slack, MCP server interfaces, etc.

## Accessing the UI

Commands can access the UI through the application instance:

```python
# In a command's prepare() or execute() method
self.app.ui.send("Processing data...")
```

**Commands only call `send()`.** They report missing inputs and ask for confirmation with `need()` and `confirm()` in `prepare()` (see [Command](command.md#two-phases)) rather than prompting, so that they can run without a person at a terminal. `WizApp.perform()` collects what a command sends with `send()` as the outcome's `messages`, and still sends it.

The command line is what asks: when a command needs more and a person is at the terminal, it asks for each issue with `get_text()` and `get_option()` (see [Command](command.md#on-the-command-line)). Nothing else calls them.

## Key UI Methods

The base `UI` class declares these methods:

| Method | Called by | Description |
|--------|-----------|-------------|
| `send(value, emphasis)` | commands | Output text with optional emphasis (INFO, GENERAL, PRINCIPAL, ERROR) |
| `get_text(prompt, choices, default)` | the command line only | Get a line of text input from the user, with the choices offered for tab completion and the default filled in; used for `missing` and `invalid` inputs |
| `get_option(chooser)` | the command line only | Present a set of choices and return the value of the user's selection; used to confirm |

In the base class, `send()` does nothing, and `get_text()` and `get_option()` raise `NotImplementedError`.

## Using Choosers for Options

The `Chooser` class holds a set of options for `get_option()`. The command line confirms with one like this:

```python
from wizlib.ui import Chooser, Choice

chooser = Chooser("Paint the wall red?", "yes", [
    Choice("yes", "Yy"),
    Choice("no", "Nn")
])

# In the shell UI: "Paint the wall red? [yes] (n)o: ", and return (the
# default) or y gives 'yes'
answer = app.ui.get_option(chooser)
```

## Example Usage in a Command

Here's how you might use the UIHandler in a command:

```python
from wizlib.inputs import Input
from wizlib.ui import Emphasis

from myapp.command import MyAppCommand


class ProcessCommand(MyAppCommand):
    """Process a file"""

    name = 'process'
    confirms = True
    filename: str = Input(positional=True, required=True, label='Filename')

    def prepare(self):
        super().prepare()
        # A missing filename is reported from the declaration, and the
        # command line asks for it, and for confirmation, at a terminal
        self.confirm(f"Process {self.filename}?")

    @MyAppCommand.wrap
    def execute(self):
        self.app.ui.send(f"Processing {self.filename}...", Emphasis.GENERAL)

        # ... processing logic ...

        self.app.ui.send("Processing complete!", Emphasis.PRINCIPAL)
        return "Success"
```

## Adding UIHandler to Your Application

To enable the UIHandler in your WizLib application, include it in the `handlers` list:

```python
from wizlib.app import WizApp
from wizlib.ui_handler import UIHandler
from myapp.command import MyAppCommand

class MyApp(WizApp):
    name = 'myapp'
    base = MyAppCommand
    handlers = [UIHandler]  # Include UIHandler
```

## Custom UI Implementations

To create a custom UI implementation, you need to:

1. Create a class that inherits from `UI`
2. Implement `send`, and `get_text` and `get_option` if the command line may ask through it
3. Set a unique `name` class attribute

```python
from wizlib.ui import UI, Chooser, Emphasis

class MyCustomUI(UI):
    name = "custom"

    def send(self, value: str = '', emphasis: Emphasis = Emphasis.GENERAL):
        # Custom implementation
        pass

    def get_text(self, prompt='', choices=[], default=''):
        # Custom implementation: return the text entered
        pass

    def get_option(self, chooser: Chooser):
        # Custom implementation: return the chosen value
        pass
```

## Testing with UI

Commands don't prompt, so a command is tested by giving it inputs (and `confirm=True`), and checking what it sends:

```python
from myapp import MyApp

app = MyApp()
outcome = app.perform('process', {'filename': 'data.txt'}, confirm=True)
self.assertEqual('Success', outcome.result)
self.assertIn('Processing complete!', outcome.messages)
```

To test the prompts at the command line, patch the terminal and the keys typed (see [Testing](testing.md)):

```python
with self.patch_terminal(), self.patch_ttyin('data.txt\ny'), \
        self.patchout() as o, self.patcherr():
    MyApp.start('process')
```
