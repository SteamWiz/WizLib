# Testing

WizLib provides several utilities to simplify testing of WizLib applications, making it easier to write comprehensive unit tests for your commands and application logic.

> **⚠️ IMPORTANT: When testing WizLib applications, always use the provided testing utilities and fake handlers described in this document. Do not attempt to mock WizLib components manually, as this can lead to subtle bugs and test failures.**

## Overview

Testing WizLib applications can be challenging because they often:

1. Interact with users through the UI
2. Read from standard input streams
3. Write to standard output and error streams
4. Access configuration values
5. Parse command-line arguments

WizLib's testing utilities help you mock these interactions and focus on testing your application logic.

## WizLibTestCase

The `WizLibTestCase` class is a subclass of `unittest.TestCase` that provides convenience methods for patching inputs and outputs in WizLib applications.

### Key Methods

| Method | Description |
|--------|-------------|
| `patch_stream(val: str)` | Patch stream input such as pipes for StreamHandler |
| `patch_ttyin(val: str)` | Patch input typed by a user in shell UI |
| `protocol(app_cls, *requests, options=None)` | Run a protocol session in-process and return the responses (see [Testing Protocol Mode](#testing-protocol-mode)) |
| `patch_terminal(val: bool = True)` | Patch whether a person is at the terminal, so the command line asks for what a command needs (combine with `patch_ttyin`). `WizLibTestCase` has no terminal otherwise. |
| `patcherr()` | Capture output from standard error |
| `patchout()` | Capture output from standard output |

### Example Usage

```python
from wizlib.test_case import WizLibTestCase
from myapp import MyApp

class MyAppTest(WizLibTestCase):
    
    def test_input_handling(self):
        # Simulate user input 'laughter' and capture stdout
        with self.patch_stream('laughter'), self.patchout() as output:
            # Run the application
            MyApp.start('dance')
            
            # Check the output
            output.seek(0)
            self.assertIn('Dancing laughter', output.read())
    
    def test_user_interaction(self):
        # A person at the terminal types 'y' to confirm; capture stderr
        with self.patch_terminal(), self.patch_ttyin('y'), \
                self.patcherr() as error:
            MyApp.start('delete', 'file.txt')
            
            # Check the error output
            error.seek(0)
            self.assertIn('File deleted', error.read())
```

These methods can be combined as needed to simulate complex interactions. You can also use them with Python's standard `unittest.mock` library for more advanced patching.

## Fake Handlers

WizLib provides "fake" versions of its handlers for testing purposes. These allow you to simulate specific behaviors without setting up the real handlers.

### ConfigHandler.fake

Creates a fake configuration handler with predefined values:

```python
from wizlib.config_handler import ConfigHandler
from myapp import MyApp
from myapp.command import ProcessCommand

def test_config_dependent_command(self):
    # Create an app with a fake config
    app = MyApp()
    app.config = ConfigHandler.fake(
        myapp_api_url='https://test-api.example.com',
        myapp_timeout='30'
    )
    
    # Create and run a command that uses config values
    command = ProcessCommand(app)
    result = command.execute()
    
    # Verify the result
    self.assertEqual('Processed data from https://test-api.example.com', result)
```

> **⚠️ CRITICAL: Never directly assign a dictionary to `app.config` in tests (e.g., `app.config = {'myapp-api-url': 'value'}`). This will bypass the ConfigHandler's functionality and can cause tests to use real configuration values instead of test values. Always use `ConfigHandler.fake()` as shown above.**

**Note**: When creating fake config values, use underscores in the parameter names, but the values will be accessed with hyphens in your code:

```python
# In test:
app.config = ConfigHandler.fake(myapp_api_url='https://example.com')

# In application code:
url = self.app.config.get('myapp-api-url')
```

### StreamHandler.fake

Creates a fake stream handler with predefined input:

```python
from wizlib.stream_handler import StreamHandler
from myapp import MyApp
from myapp.command import ParseCommand

def test_stream_processing(self):
    # Create an app with fake stream input
    app = MyApp()
    app.stream = StreamHandler.fake('{"name": "Test", "value": 42}')
    
    # Create and run a command that processes stream input
    command = ParseCommand(app)
    result = command.execute()
    
    # Verify the result
    self.assertEqual('Parsed: Test (42)', result)
```

## Testing Commands

Since commands are the core of WizLib applications, WizLib provides specific utilities for testing them.

### Direct Command Testing

To test a command's execution logic without going through argument parsing:

```python
def test_command_execution(self):
    # Create an app
    app = MyApp()
    
    # Create a command with specific arguments
    command = CalculateCommand(app, value=10, operation='square')
    
    # Execute the command
    result = command.execute()
    
    # Verify the result
    self.assertEqual(100, result)
```

Calling `execute()` directly skips `prepare()` and the declared-constraint checks; call `command.prepare()` first if the command relies on it.

### Testing Outcomes with `perform()`

To test both phases, and what a command needs, use `perform()` with inputs keyed by external name:

```python
from wizlib.outcome import Incomplete, Needs, Ok

def test_needs_confirmation(self):
    app = MyApp()
    outcome = app.perform('delete', {'name': 'draft'})
    self.assertIsInstance(outcome, Needs)
    self.assertEqual('confirm', outcome.issues[0]['problem'])

def test_confirmed(self):
    outcome = MyApp().perform('delete', {'name': 'draft'}, confirm=True)
    self.assertEqual(Ok('', 'Deleted draft', []), outcome)

def test_position_rule(self):
    with self.assertRaises(Incomplete) as context:
        MyApp().perform('delete', {'number': 3})
    self.assertEqual('confirm', context.exception.issues[0]['problem'])
```

### Testing Command Parsing and Execution

To test both argument parsing and command execution:

```python
def test_command_parsing_and_execution(self):
    # Capture stdout
    with self.patchout() as output:
        # Create an app and run a command with arguments
        app = MyApp()
        app.parse_run('calculate', '--value', '10', '--operation', 'square')
        
        # Check the output
        output.seek(0)
        self.assertIn('Result: 100', output.read())
```

The `parse_run` method is a shortcut that parses the arguments and runs the command without going through the full application startup process.

## Testing UI Interactions

Commands don't prompt (see [Command](command.md#two-phases)), so test a command with its inputs, and check the `Needs` issues it gives without them. To test the command line asking for them, patch the terminal and the keys typed:

```python
def test_asks_for_operation(self):
    with self.patch_terminal(), self.patch_ttyin('multiply\ny'), \
            self.patchout() as output, self.patcherr():
        MyApp.start('calculate', '--value', '5')
    output.seek(0)
    self.assertIn('Result: 25', output.read())
```

## Testing Protocol Mode

`protocol(app_cls, *requests, options=None)` runs a session of the [app protocol](protocol.md) in-process and returns the responses, parsed, in order. Each request is a dict, sent as one line of JSON, or a string, sent as the line itself (for parse errors and framing). `options` are the app-level options, keyed by name as `describe` lists them, such as `{'config': 'test/myapp.yml'}`; a dict as `config` injects config data. The process's streams aren't swapped, and stdin isn't read. The test fails if the app can't start.

```python
def test_add_needs_markup(self):
    responses = self.protocol(
        MyApp,
        {'jsonrpc': '2.0', 'id': 1, 'method': 'run',
         'params': {'command': 'add', 'inputs': {}}},
        {'jsonrpc': '2.0', 'id': 2, 'method': 'describe'},
        options={'config': {'myapp': {'dir': self.tmpdir}}})
    self.assertEqual('needs', responses[0]['result']['outcome'])
    self.assertEqual(1, responses[1]['result']['protocol'])
```

To check the responses against the protocol, validate them with the JSON Schemas in WizLib's `docs/protocol/v1` (see WizLib's `test/test_protocol.py`).

## Best Practices for Testing WizLib Applications

1. **Use WizLibTestCase**: Inherit from WizLibTestCase to get access to the patching methods
2. **Test Commands Individually**: Test each command's functionality in isolation
3. **Test Command Parsing**: Test that arguments are correctly parsed and passed to commands
4. **Mock External Dependencies**: Use Python's mock library to mock external dependencies
5. **Test Error Handling**: Test how your application handles errors and edge cases
6. **Test UI Interactions**: Test how your application interacts with users through the UI
7. **Use Fake Handlers**: Use the fake handlers to simulate specific behaviors
