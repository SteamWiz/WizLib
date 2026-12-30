# Design note: the WizLib app protocol

Design spike for #17, the first step of #16. This note sets out the design and makes no code changes. The decisions taken on its open questions are listed at the end, and the stories in [Proposed split](#11-proposed-split) follow from it.

The first version of this note proposed an MCP server inside WizLib, started by a console script in each app (`busy-mcp`). The direction has changed:

- **WizLib apps speak a small, synchronous protocol.** An app started without a command reads JSON requests on stdin and answers on stdout. Each request is one atomic operation.
- **Servers live in a separate project, ThaumWyre.** It depends on the protocol, not on WizLib's internals. It starts an app, reads what it offers, and calls it. MCP is its first server type; HTTP/API servers, desktop UIs and others can follow on the same protocol.
- **Commands never prompt.** A command that is missing an input, or has an invalid one, or wants confirmation, answers that it *needs* more, and the caller resubmits. Prompting is what WizLib's CLI does with such an answer when a person is at the terminal.

This note covers WizLib's side. The MCP SDK, client support, async and process handling are in ThaumWyre's spec, which lives with that project.

Checked against these versions on 2026-12-24:

| Repo | Commit | Version |
|---|---|---|
| WizLib | `a382605` | 4.1.0 plus `config_separator` |
| Busy | `fd89a71` | 8.2.0 |
| Dyngle | `91a8780` | 3.0.0 |

File references such as `wizlib/app.py:103` point to those commits. Results marked *(prototype)* come from a throwaway prototype run in a sandbox (Python 3.13.16) against Busy 8.2.0: it translated every Busy command's `add_args()` into declarations, rendered Busy's CLI from them, and ran Busy's tests. Protocol mode itself hasn't been prototyped yet.

## Summary

- **Protocol mode**: `busy --config my.yml` with no command reads requests from stdin, one JSON-RPC 2.0 request per line, and writes one response per line to stdout until EOF. App-level options (`--config`) work as on the CLI. Default commands go away, so "no command" is free to mean this.
- **Two methods**: `describe` returns the app's commands and their inputs as JSON Schema. `run` performs one command with the given inputs and returns one of three outcomes: `ok`, `needs` or an error.
- **Two phases per command**: `prepare()` checks and completes the inputs and has no lasting side effects; `execute()` does the work. Only `prepare()` may answer `needs`, so resubmitting is always safe.
- **Position rule**: a request that selects things by position (Busy's item numbers, or the default "top item") is never answered with `needs`, because positions can change before the resubmission. It gets an `incomplete` error instead, and the caller resubmits by stable ID.
- **Declared inputs** (S0 from the first draft): commands declare their inputs as `Input` attributes. The CLI renders them to argparse, `describe` renders them to JSON Schema. `add_args()` goes.
- **The CLI is a client of the same core.** It turns argv into a request, runs it in-process, and turns `needs` into prompts when a person is at the terminal.
- **One breaking release, WizLib 5.0**, with a codemod for the declarations. Apps stay on 4.x until they migrate.

---

## 1. Why a protocol

The first draft put an MCP server in WizLib and gave each app a `busy-mcp` script. Three facts argued against that:

- **SteamWiz apps are installed with pipx, each in its own environment** (`busy/docs/getting-started.md`, `pipx install busy`; Dyngle runs from `/opt/pipx/venvs/dyngle`). A server that imports apps can't serve apps from other environments, so every app had to carry the server, the `mcp` package and its 28 dependencies, and asyncio.
- **The CLI's output can't carry a structured result.** `WizApp.run()` prints the result to stdout, and the status and `ui.send()` messages both to stderr (`wizlib/app.py:103-122`, `wizlib/ui/shell_ui.py:31`). `AppCancellation` exits 0 like success (`wizlib/app.py:63-65`), errors are printed with ANSI colour (`wizlib/app.py:66-73`), and a prompt blocks on the terminal. Driving apps through their CLI would lose all of that.
- **Every new kind of front end would repeat the work.** An HTTP server, a desktop UI or a chat bot each needs the same things: what commands exist, what inputs they take, how to run one, and what to do when an input is missing.

A protocol separates the two halves. Apps stay small and synchronous and know nothing about MCP or HTTP. Servers live in ThaumWyre, run apps as processes, and handle the async, transport and client-specific parts. One protocol serves every server type, and any program that speaks it can be served, whether or not it uses WizLib.

## 2. Protocol mode

### Starting

An app enters protocol mode when it's started **without a command**:

```
busy --config ~/work/.busy.yml
```

- App-level options (each handler's options, such as `--config`) are parsed as on the CLI and apply to every request in the session.
- Default commands are removed (section 6), so a missing command is never ambiguous. Today `WizApp.start()` falls back to the default command's parser (`wizlib/app.py:55-60`), and every SteamWiz app has a default command (Busy's is `simple`, `busy/command/__init__.py:17`).
- The mode is decided only by the arguments, never by whether stdin is a terminal. Dyngle, for example, runs every shell step with stdin as a pipe (`dyngle/model/operation.py:402-413`), so a terminal check would switch a plain `busy` in a script into protocol mode without anyone noticing.
- If stdin *is* a terminal, the app prints a one-line hint to stderr (`busy: reading protocol requests from stdin; see "busy help" for commands`) and then reads requests as usual. A developer can type requests by hand to try things out.

### Transport

- **Requests**: JSON-RPC 2.0 request objects, one per line (JSON Lines), on stdin.
- **Responses**: one JSON-RPC 2.0 response per request, one per line, on stdout, in the order the requests arrived.
- **Sequential**: one request at a time. A server that wants parallel calls starts more processes.
- **Session**: the app answers requests until EOF on stdin, then exits 0. A caller can send one request and close stdin (one process per call), or keep the process for many requests to avoid start-up cost. Start-up is measurable: importing `wizlib.app` alone takes about 0.3 s, and `dyngle --help` about 1.1 s.
- **Notifications** (requests without `id`) are ignored. Batches (JSON arrays) get an "Invalid Request" error.
- **Start-up failures** (for example an unreadable config file) are printed to stderr, and the app exits 1 before reading any request.

### Keeping the streams clean

When protocol mode starts, WizLib keeps private copies of fd 0 and fd 1 for the protocol, then points fd 0 at the null device and fd 1 at stderr. A stray `print()` in a command, or a subprocess it runs, then can't corrupt the response stream or swallow requests. The MCP Python SDK's stdio server does the same thing for the same reason.

### Each request is atomic

Each `run` builds a **new app instance** from the session's options, runs one command, and cleans up (for Busy, releasing the storage lock, `busy/__init__.py:55-62`). No state carries over between requests except what's on disk. Config is re-read for each request, so edits are picked up.

## 3. Messages

### `describe`

```json
{"jsonrpc": "2.0", "id": 1, "method": "describe"}
```

The result:

```json
{
  "protocol": 1,
  "app": {"name": "busy", "version": "9.0.0", "description": "..."},
  "options": {"type": "object", "properties": {"config": {"type": "string"}}},
  "commands": [
    {
      "name": "add",
      "description": "Add an item to the end of a queue",
      "inputs": {"type": "object", "properties": {...}, "required": [...], "additionalProperties": false},
      "exclusive": [],
      "confirms": false,
      "interactive": false
    }
  ]
}
```

- `protocol` is the protocol's major version. Callers check it before anything else.
- `options` describes the app-level options, so a server can offer them as its own launch options. They're passed on the command line when the app starts, not in requests.
- `inputs` is a JSON Schema object generated from the command's declared inputs (section 5). Property names are the inputs' external names.
- `exclusive` lists groups of inputs of which at most one may be given (argparse's mutually exclusive groups), since JSON Schema has no simple way to say that.
- `confirms` says the command may ask for confirmation (section 4).
- `interactive` marks commands that need a person at a terminal (an editor, a desktop viewer). `run` refuses them in protocol mode.
- `describe` is computed at run time, with the app's config loaded. An app whose commands depend on config can list them; this matters for Dyngle later.

### `run`

```json
{"jsonrpc": "2.0", "id": 2, "method": "run",
 "params": {"command": "add", "inputs": {"markup": "Phone mom"}}}
```

`params`:

| Field | Meaning |
|---|---|
| `command` | The command name. Aliases (`key`) aren't accepted. |
| `inputs` | An object of input values, keyed by external name. Optional, default `{}`. |
| `confirm` | `true` confirms a command that asks for confirmation. Optional. |
| `stream` | Text the command reads as `app.stream.text`, in place of piped stdin on the CLI. Optional. |

`confirm` and `stream` sit outside `inputs`, so they can't clash with any command's input names.

### Outcomes

**`ok`**: the command ran.

```json
{"outcome": "ok", "result": "", "status": "Phone mom", "messages": []}
```

- `result`: what `execute()` returned, as text, or `null`.
- `status`: the command's short status line, or `null`.
- `messages`: what the command sent with `ui.send()`, in order.

**`needs`**: the command didn't run; the caller can resubmit the same request with more or different inputs.

```json
{"outcome": "needs", "issues": [
  {"input": "markup", "problem": "missing", "message": "Item"}
], "messages": []}
```

Each issue has:

- `input`: the external input name, or `null` for a confirmation
- `problem`: `missing`, `invalid` or `confirm`
- `message`: text for a person (the prompt, the validation error, or the confirmation question)
- optional `choices`, `default` and `preview` (for a confirmation: what would happen, such as the items to be completed)

All issues found are returned together, so a form can show them at once.

**Errors** use JSON-RPC's error object. The standard codes keep their meaning (`-32700` parse error, `-32600` invalid request, `-32601` unknown method, `-32602` invalid params, such as an unknown command or `inputs` that isn't an object). WizLib adds:

| Code | Name | Meaning | Safe to resubmit as is? |
|---|---|---|---|
| `-32001` | `incomplete` | The command needs more, but the request selects by position (section 4). `data.issues` lists what's needed, as in `needs`. | No. Resubmit with stable references. |
| `-32002` | `failed` | An exception. `data.phase` is `prepare` or `execute`, `data.type` the exception class, `data.messages` what was sent before it. | If `phase` is `prepare`, nothing happened. If `execute`, some work may have been done. |
| `-32003` | `cancelled` | The command cancelled itself (`CommandCancellation`, `AppCancellation`). | Nothing happened. |
| `-32004` | `interactive` | The command needs a person at a terminal and isn't available here. | No. |

### Versioning

The protocol has its own major version, separate from WizLib's. A change that an existing caller can ignore (a new optional field) keeps the version. Anything else bumps it. A WizLib release states which protocol versions it speaks; ThaumWyre states which it accepts.

## 4. Commands in two phases

### Today

`handle_vals()` (`wizlib/command.py:33`) does several jobs at once: it fills computed defaults, validates, asks the user for missing values through `self.app.ui`, shows previews and asks for confirmation (Busy's `confirm()`, `busy/command/__init__.py:24-41`, marked "TODO: Move to wizlib"). Then `execute()` does the work.

### Proposed

- **`prepare()`** (replacing `handle_vals()`): computes defaults, resolves selections, validates, and reports what's missing or wrong. It **has no lasting side effects**: it may read storage and change things in memory, but nothing is saved. Busy's `QueueCommand.handle_vals()` already works this way (it stops the timer in memory, and only `execute()` saves, `busy/command/__init__.py:135-172`).
- **`execute()`**: does the work and returns the result. Unchanged.

Inside `prepare()`, a command reports issues instead of prompting:

```python
def prepare(self):
    super().prepare()
    if not self.when and not self.has_repeat_rule():
        self.need('when', 'missing', "When should it come back?")
    self.confirm(f"Done {self.summarize()}", preview=self.selected_items_list)
```

- `self.need(input, problem, message, choices=None, default=None)` records an issue.
- `self.confirm(message, preview=None)` records a `confirm` issue unless the request has `confirm: true`. It moves Busy's `confirm()` into WizLib.
- WizLib checks declared constraints first, before `prepare()` runs: required inputs, types, choices and exclusive groups. Those failures are `needs` issues too.
- After `prepare()`, if any issues were recorded, the command doesn't run and the outcome is `needs`.

This covers what a static schema can't: Busy's `defer` and `done` need a date only when the selected items have no repeat rule (`busy/command/defer_command.py:37-48`), and whether a confirmation is needed depends on what was selected.

### The position rule

Busy selects items by position: `busy done 3`, or with no filter, the top item (`default_filter = [1]`, `busy/command/__init__.py:52`). Busy's own docs warn that "the number of a item will change when the collection is modified" (`docs/filtering.md`). If a caller gets `needs` for "done 3", and something else adds an item before it resubmits with `confirm: true`, the resubmission completes a different item.

So: **a request that selects by position never gets `needs`.** In `prepare()`, a command that resolved a selection by position calls `self.by_position()`. If issues are then found, the outcome is the `incomplete` error instead of `needs`, with the same issues in `data` and a message that says how to select stably. The caller can still send a positional request with every input and `confirm: true` up front; it then runs at once, against whatever is at that position.

Busy already gives every item a unique ID (`?A003KP` in BusyML, `busy/model/item.py:62-63`, `busy/util/identifier.py`), but filters can't select by it yet. The Busy story adds that, and the `incomplete` message names the IDs of the items the request resolved to, so the caller can resubmit with them. The filter syntax should be a named filter, `id:A003KP`, like the existing `val:` and `grep:` (`docs/filtering.md`). A bare `?A003KP` would be a glob pattern in the shell.

### On the CLI

The CLI fulfils needs **within the same run**: it prompts, adds the answers to the same command and calls `prepare()` again, all in one process with the same app instance. That's what happens today, and Busy holds its storage lock for the whole run, so positions can't move in between. The position rule applies to protocol requests only.

## 5. Declared inputs

This is S0 from the first draft, unchanged in substance. It's what `describe` and the CLI are both generated from.

### Today

A command's inputs are argparse calls in `add_args(parser)` (`wizlib/command.py:23`), so the declaration *is* a CLI parser. At run time a command is built from a plain dict, `WizCommand(app, **vals)` (`wizlib/command.py:28`), which knows nothing about argparse.

### Proposed

```python
from wizlib.inputs import Input, NO_INPUT


class QueueCommand(BusyCommand):
    queue_name: str = Input('tasks', name='queue', short='q',
                            help='Queue to work on')
    filter: list[str] = Input(positional=True,
                              help='Item IDs (id:...), numbers, ranges or tags')


class AddCommand(QueueCommand):
    """Add an item to the end of a queue"""

    name = 'add'
    pop: bool = Input(short='p', help='Add it at the top instead')
    when: str = Input(short='w', help='Plan it for this date instead')
    markup: str = Input(positional=True, required=True,
                        label='Item', help='The new item, in BusyML')
    filter = NO_INPUT
```

Rules:

- **Types**: the annotation gives the type: `str`, `int`, `float`, `bool`, or `list[...]` of one of those.
- **Names**: the attribute is what the command's code uses (`self.queue_name`). `name=` is the external name every interface shows: `--queue` on the CLI, `queue` in the schema. It defaults to the attribute name.
- **Inheritance**: inputs are inherited. A subclass redeclares an input to change it and uses `NO_INPUT` to drop one.
- **Values**: `Input` is a non-data descriptor, so `self.markup` reads the value given, or else the default, as today's plain class attributes do.
- **Meaning shared by every interface**: `help`, `default`, `choices` (a list, or a callable of the app for choices known only at run time), `required`, `label` (the short text used when asking for it) and `group` (mutually exclusive inputs).
- **CLI-only hints**, ignored elsewhere: `short=`, `positional=` and `rest=` (a `list[str]` positional that takes the rest of the command line unchanged, for commands that pass arguments through to another program; added after 5.0).
- **Description**: the command's docstring, in CLI help and in `describe`.
- **Handlers** declare their options the same way (`config: str = Input(short='c')`), which gives `describe` its `options`.

The first draft's `prompt=` becomes `required=True` plus `label=`: a required input that's missing is a `missing` issue, and the CLI asks for it using the label.

### Rendering

| `Input` | CLI (argparse) | `describe` (JSON Schema) |
|---|---|---|
| `str`, `int`, `float` | `type=` as needed | `string`, `integer`, `number` |
| `bool` | `store_true` | `boolean` |
| `list[T]` | `nargs='*'` (positional) or `append` (option) | `array` of `T` |
| `choices=` | `choices=` | `enum` |
| `default=` | `default=` | `default` |
| `help=` | `help=` | `description` |
| `required=True` | positional `nargs=None`/`'+'`, or `required=True`, unless the CLI may ask for it | listed in `required` |
| `group=` | mutually exclusive group | an entry in `exclusive` |
| `rest=True` | `nargs=REMAINDER` | `array` of `string` |

On the CLI, a required input with a `label` is rendered as optional (`nargs='?'`), so that a person can leave it out and be asked. `describe` lists it as required.

### What the prototype showed

- **Equivalence**: translating every Busy command's `add_args()` and rendering the CLI from the declarations gave the same parse result for 1288 of 1372 sample command lines. All 84 differences come from Busy's `--queue` having `nargs='?'` (`busy/command/__init__.py:115`), so that a bare `-q` means "queue `None`". The declarations have no "option whose value is optional". Busy should decide whether that's a bug (most likely).
- **Busy's tests**: with every `add_args()` deleted and the CLI rendered from generated declarations, all 271 Busy tests passed.
- **Codemod lessons**: compare every class with its parent, not only classes that override `add_args()` (`CollectionCommand` reads `cls.states`, so subclasses change choices without overriding). Use argparse's defaults (`None` for flags), not old class attributes, because `provided()` counts `False` as given (`wizlib/command.py:38`).
- **Python detail**: an input named `list` (Busy's `view --list`) shadows the builtin in the class body, so a later `list[str]` annotation there fails. Use `typing.List` or `from __future__ import annotations`.

### Alternatives considered for the declaration form

| Form | Against |
|---|---|
| **`Input` descriptors with annotations** (proposed) | A small descriptor class (about 60 lines in the prototype) |
| `@dataclass` commands | WizLib moved away from dataclasses for commands (`wizlib/command.py:1`). A generated `__init__` conflicts with `WizCommand(app, **vals)`, and base-class defaults force field-order rules. |
| A list, `inputs = [Input('queue', ...)]` | No types from annotations. Overriding in subclasses is manual. |
| Pydantic models | JSON Schema for free, but a heavy dependency for every CLI. |
| Keep argparse and read it back | Every interface inherits the CLI's shape and quirks. |

## 6. The CLI as a client

The CLI is the code now in `WizApp.main()`, `start()` and `initialize()` (`wizlib/app.py:46-92`), moved into `wizlib/cli.py`. It becomes one client of the core that protocol mode also uses:

1. **No command**: protocol mode (section 2).
2. **A command**: parse argv with the parser rendered from the declarations, then call `app.perform(command, inputs, confirm=..., stream=...)`, which returns an outcome object (`Ok`, `Needs`, or raises the errors in section 3).
3. **`Ok`**: print the result to stdout and the status and messages to stderr, as today.
4. **`Needs`** with stdin a terminal: ask for each issue through the UI (`get_text()` for `missing` and `invalid`, a chooser for `confirm` with the preview shown first), then call `prepare()` again on the same command. Repeat until `Ok` or the user cancels.
5. **`Needs`** without a terminal: print the issues to stderr and exit 2.
6. **Errors**: print as today and exit 1. Cancellation prints its message and exits 0, as today.

Other changes on the CLI:

- **`--yes`/`-y`** is rendered for every command that confirms, from WizLib, replacing Busy's `add_yes_arg()` (`busy/command/__init__.py:19-22`).
- **Default commands are removed**, with the `dparser` fallback in `start()` and `initialize()` (`wizlib/app.py:55-60`, `80-92`). People type the command: in Busy, `busy simple` replaces plain `busy`.
- **The UI family stays** for the CLI's own use: `ShellUI.get_text()` and `get_option()` (`wizlib/ui/shell_ui.py:63-86`) are called by the CLI client, not by commands. Commands only call `ui.send()`. The base `UI` gets `get_text()` and `get_option()` declared (today only `send()` is, `wizlib/ui/__init__.py:142-144`).
- **`StreamHandler`** keeps its CLI behaviour (piped stdin when a command is given, `wizlib/stream_handler.py:17-29`). In protocol mode it's built from the request's `stream` field and never touches stdin. Dyngle, which uses stdin as a payload for `dyngle run`, gets its own input path later.
- **Interactive commands** (`interactive = True`, inherited) run on the CLI as today and are refused in protocol mode. In Busy: `EditorCommandBase` (`edit`, `manage`) and `PrintCommand` (`print`, which opens a PDF viewer). Later, an editor could become just the CLI's way of filling a long-text input, and the attribute could go.

## 7. Worked example: Busy

Assume Busy 9 on WizLib 5.0, with the `id:` filter. The session is `busy` with no command.

**Add, with the item missing, then given:**

```json
→ {"jsonrpc":"2.0","id":1,"method":"run","params":{"command":"add","inputs":{}}}
← {"jsonrpc":"2.0","id":1,"result":{"outcome":"needs","issues":[{"input":"markup","problem":"missing","message":"Item"}],"messages":[]}}
→ {"jsonrpc":"2.0","id":2,"method":"run","params":{"command":"add","inputs":{"markup":"Phone mom"}}}
← {"jsonrpc":"2.0","id":2,"result":{"outcome":"ok","result":null,"status":"Phone mom","messages":[]}}
```

**An invalid choice** (declared `choices` on `--state`):

```json
→ {"jsonrpc":"2.0","id":3,"method":"run","params":{"command":"view","inputs":{"state":"later"}}}
← {"jsonrpc":"2.0","id":3,"result":{"outcome":"needs","issues":[{"input":"state","problem":"invalid","message":"'later' is not one of done, todo, plan, multi","choices":["done","todo","plan","multi"]}],"messages":[]}}
```

**Done by position** (no filter means the top item):

```json
→ {"jsonrpc":"2.0","id":4,"method":"run","params":{"command":"done"}}
← {"jsonrpc":"2.0","id":4,"error":{"code":-32001,"message":"Selected by position; resubmit with filter [\"id:A003KP\"] to confirm","data":{"issues":[{"input":null,"problem":"confirm","message":"Done 1 item?","preview":"Phone mom"}]}}}
```

**Done by ID**, confirmed on resubmission:

```json
→ {"jsonrpc":"2.0","id":5,"method":"run","params":{"command":"done","inputs":{"filter":["id:A003KP"]}}}
← {"jsonrpc":"2.0","id":5,"result":{"outcome":"needs","issues":[{"input":null,"problem":"confirm","message":"Done 1 item?","preview":"Phone mom"}],"messages":[]}}
→ {"jsonrpc":"2.0","id":6,"method":"run","params":{"command":"done","inputs":{"filter":["id:A003KP"]},"confirm":true}}
← {"jsonrpc":"2.0","id":6,"result":{"outcome":"ok","result":null,"status":"Review PR","messages":[]}}
```

**The same on the CLI**, at a terminal: `busy done` shows "Phone mom", asks "Done 1 item?", and completes it on OK, exactly as today. Without a terminal, `busy done` prints the issue and exits 2; `busy done --yes` completes the top item.

## 8. What changes in WizLib

All of this is one breaking release, WizLib 5.0.

| Change | Today | Proposed |
|---|---|---|
| Inputs | `add_args(parser)`, argparse (`wizlib/command.py:23`) | `Input` declarations, `wizlib/inputs.py` |
| Missing values, validation, confirmation | `handle_vals()` prompts through the UI (`wizlib/command.py:33`) | `prepare()` records issues with `need()` and `confirm()`; no prompting in commands |
| Running a command | `WizApp.run()` runs and prints (`wizlib/app.py:103-122`) | `WizApp.perform()` returns an outcome; per-run cleanup (Busy's lock release) goes there |
| CLI | inside `WizApp` (`wizlib/app.py:46-92`) | `wizlib/cli.py`, a client of `perform()` |
| No command | the default command, via `dparser` | protocol mode, `wizlib/protocol.py` |
| Confirmation and `--yes` | in Busy (`busy/command/__init__.py:19-41`) | in WizLib |
| `interactive` | doesn't exist | class attribute on `WizCommand` |
| UI contract | base `UI` declares only `send()` | `send()`, `get_text()`, `get_option()`; only the CLI calls the last two |
| `StreamHandler` | reads stdin at app start | the same on the CLI; from the request in protocol mode |
| Test helpers | `wizlib/test_case.py` patches stdin and tty | adds `protocol(app_cls, *requests, options=...)`, which runs a protocol session in-process and returns the responses |

Not proposed:

- **Async in WizLib.** Apps stay synchronous; ThaumWyre handles async.
- **MCP, HTTP or any server in WizLib.** They're in ThaumWyre.
- **Dropping argparse for the CLI.** argparse stays as the CLI's parser; only how inputs are declared changes.
- **A run-time bridge for `add_args()`.** The first draft proposed one for a non-breaking 4.x. Since 5.0 breaks anyway (default commands, prompting), apps can stay on 4.x until they migrate, and the codemod makes the input part mechanical.

## 9. Migration

For each app, one story:

1. **Codemod**: `python -m wizlib.migrate busy:BusyApp` (run on WizLib 5.0 against an app still on 4.x code) prints, for each command class, the declarations to paste in: only what differs from the parent, `NO_INPUT` for a dropped input, and a warning for anything it can't express.
2. **Equivalence check**: the codemod parses generated sample command lines with the old parser and the one rendered from the declarations, and reports every difference.
3. **By hand**:
   - each `ui.get_text()` in `handle_vals()` becomes `required=True` with a `label`, or a `need()` call
   - confirmations become `self.confirm()`
   - `handle_vals()` becomes `prepare()`, with anything that saves moved into `execute()`
   - selection by position calls `by_position()`
   - docstrings and `help=` written for every command and input, since they become the description other programs read
   - the default command replaced in docs (Busy: `busy simple`)
4. **Conformance tests** with `WizLibTestCase.protocol()`.

The SteamWiz apps that would migrate: Busy first, then Filez4Eva, Kwark, SwytchIt and Newxt. Dyngle needs its own design for operations and payloads. Vernum may be retired instead.

## 10. Testing

- **In-process**, the bulk: `perform()` outcomes, declared-constraint checks, `need()`, `confirm()`, the position rule, rendering to argparse and JSON Schema, and the codemod. On `test/dummy`, extended with a required labelled input, a confirming command, a positional selection and an interactive command.
- **Protocol sessions in-process** with `WizLibTestCase.protocol()`: framing, ids, every outcome and error code, notifications, batches, `describe`.
- **The CLI**: prompting for each kind of issue with the existing tty patching (`wizlib/test_case.py:28`), exit 2 without a terminal, `--yes`.
- **One subprocess test**: start `test/dummy` with no command and stdin a pipe kept open, send `describe` and a `run`, check the responses, and check that a command's `print()` doesn't reach the protocol stream.
- Apps test their own protocol surface with the same helper. No async, and no MCP, anywhere in WizLib or the apps.

## 11. Proposed split

Draft stories for WizLib 5.0, in order. They land together in the 5.0 release.

**1. WizLib: declared inputs (S0).** AC:
- `wizlib/inputs.py` with `Input`, `NO_INPUT` and `inputs(cls)`: types from annotations, inheritance, `name`, `short`, `positional`, `help`, `default`, `choices` (list or callable), `required`, `label`, `group`.
- The CLI moves into `wizlib/cli.py` and renders each command's declarations and docstring.
- Handlers declare their options the same way.
- Rendering to JSON Schema, with `exclusive`.
- `python -m wizlib.migrate module:App` with warnings and the equivalence report.
- `test/dummy` migrated; `docs/command.md` rewritten.

**2. WizLib: two-phase commands and the CLI client.** AC:
- `prepare()` replaces `handle_vals()`; `need()`, `confirm()` and `by_position()`; declared constraints checked before `prepare()`.
- `WizApp.perform()` returns `Ok` or `Needs` or raises the protocol's errors.
- The CLI prompts for needs at a terminal, within the same run, and exits 2 without one; `--yes` for confirming commands.
- `interactive` attribute; base `UI` declares `get_text()` and `get_option()`.
- Default commands and `dparser` removed.
- Tests and docs (`docs/command.md`, `docs/wiz-app.md`, `docs/ui-handler.md`).

**3. WizLib: protocol mode.** AC:
- No command means protocol mode; JSON-RPC 2.0 over JSON Lines; `describe` and `run` as in section 3; the error codes; the tty hint.
- fd handling so commands can't corrupt the stream.
- `StreamHandler` from the request's `stream`.
- A new docs page that specifies the protocol, independent of Python, with JSON Schemas for requests and responses.
- `WizLibTestCase.protocol()`; the subprocess test.

**4. WizLib: release 5.0.** Changelog and an upgrade guide (`add_args()` to declarations, prompts to issues, default commands).

**5. Busy: WizLib 5.0.** AC:
- Declarations from the codemod; the bare `-q` quirk resolved; equivalence report otherwise clean.
- Prompts and `confirm()` moved to WizLib's; the `add_yes_arg()`/`confirm()` copies removed.
- `id:` filter; numeric and default selection call `by_position()`; the `incomplete` message names the IDs.
- `interactive = True` on `EditorCommandBase` and `PrintCommand`.
- Docstrings and `help=` on every command and input.
- Docs updated for the removed default command: plain `busy` becomes `busy simple`.
- Busy's tests pass, plus protocol conformance tests for `add`, `view`, `done` and `delete`.

**ThaumWyre** (its own repo, its own spec): the MCP server over this protocol, first served app Busy.

Later and out of scope here: the other apps; Dyngle's input path and its move off its own MCP server; Vernum's future; lazy reading in `StreamHandler` for the CLI.

## Decisions

The open questions in the previous revision of this note were decided on 2026-12-24:

1. **Envelope**: JSON-RPC 2.0, one request or response per line.
2. **Names**: as proposed: `describe`, `run`, `prepare()` (replacing `handle_vals()`), `need()`, `confirm()`, `by_position()`, `Input`, `NO_INPUT`, `required=` with `label=` (replacing the earlier `prompt=`), `interactive`, and the request fields `confirm` and `stream`.
3. **One breaking release, WizLib 5.0, with no run-time bridge.** Apps stay on 4.x until they migrate.
4. **Busy without a default command**: `busy simple` replaces plain `busy`.
5. **Busy's ID filter**: `id:A003KP`.
6. **Results are text** in protocol 1. Typed results get their own design later.
7. **Interactive commands** are refused in protocol mode for now. Generalizing an editor into a long-text input comes later.
8. **The protocol spec** is a page in WizLib's docs, independent of Python, with JSON Schemas for the messages. ThaumWyre links to it.
9. **The CLI fulfils needs within the same run**, so a person at the terminal keeps today's prompts and confirmations, including for position-based selections.
