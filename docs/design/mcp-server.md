# Design note: a local MCP server for WizLib apps

Design spike for #17, the first step of #16. This note proposes a design and
makes no code changes. Its open questions are listed at the end, and the
stories in [Proposed split](#7-proposed-split) follow once they're settled.

Checked against these versions on 2026-12-21:

| Repo | Commit | Version |
|---|---|---|
| WizLib | `a382605` | 4.1.0 plus `config_separator` |
| Busy | `fd89a71` | 8.2.0 |
| Dyngle | `91a8780` | 3.0.0 |
| `mcp` (PyPI) | | 2.4.0, released 2026-12-18 |

File references such as `wizlib/app.py:103` point to those commits. Before
writing this note I built a throwaway prototype: a generic server of about
200 lines, a `busy-mcp` entrypoint and checks. It ran in a sandbox
(`python-dev:1`, Python 3.13.16, `mcp` 2.4.0, no network) against WizLib's
test app and Busy. A second prototype checked the refactoring proposed in S0.
It translated every Busy command's `add_args()` into declarations, rendered
Busy's CLI from them, and ran Busy's tests. Results from both are marked
*(prototype)*. Neither is part of this PR.

## Summary

- **SDK**: `mcp` 2.x (2.4.0 today), declared as an optional extra,
  `wizlib[mcp]`. Use the low-level `Server`, not `MCPServer`, because the
  tool schemas are generated at run time. One stdio server answers both
  protocol eras (2024-11-05 to 2025-11-25 by handshake, and 2026-07-28), so
  client protocol versions don't matter. All four clients can launch a local
  stdio server.
- **Commands declare their inputs, and each interface renders them** (S0,
  the main structural change). `add_args(parser)` is argparse, so today a
  command's definition *is* a CLI parser. It would be replaced by `Input`
  declarations on the command class that don't assume any interface. The
  CLI renders them to argparse (the command lines users type don't change),
  MCP renders them to JSON Schema, and later interfaces render them their
  own way. `handle_vals()` keeps its signature, but prompting for missing
  values moves into the declarations. During migration, a bridge translates
  `add_args()` at run time, so unmigrated apps keep working, and a codemod
  writes the declarations. *(Prototype)* with every Busy command's
  `add_args()` replaced by generated declarations, all 271 Busy tests
  passed.
- **Mapping**: one tool per command. The tool name is the command `name`, the
  description is the command docstring, and the input schema comes from the
  declared inputs. Calls are validated against that schema. The result and
  status become text content, and errors become `is_error` results.
- **New annotations**, only two: `prompt=` on an input, for a value the
  command asks for when it's missing (this makes the input required), and
  `interactive = True` on a command class that needs a person (an editor, a
  GUI). Neither exists today in WizLib or Busy.
- **Exposure**: every named command is a tool by default, except
  `interactive` ones. A `--tools` launch option narrows the list.
- **Entrypoint**: a separate console script per app (`busy-mcp`) that calls
  `WizApp.mcp_main()`. It never goes through `WizApp.start()`, so the
  `StreamHandler` never reads the client's stdin. This fixes the hang found
  on Dyngle#14.
- **asyncio**: each call runs the sync command in a worker thread, one call
  at a time, on a new app instance. Tests use the SDK's in-memory `Client`,
  plus one stdio smoke test.
- **Other structural changes**, all non-breaking: a `perform()` that returns
  values instead of printing them, a non-interactive UI, and the
  `interactive` attribute, before or with the server. Two more are
  independent and can come later: reading stdin lazily in `StreamHandler`,
  and moving confirmation into WizLib. The only breaking step is removing
  `add_args()` in a later major release, once apps have migrated.

---

## 1. MCP SDK version

### Options

| Option | For | Against |
|---|---|---|
| `mcp` 1.x (1.29.x, Dyngle's line) | Dyngle's server works on it today | Maintenance line only. Speaks only the handshake era (no 2026-07-28). A new WizLib feature would start on an old API and need the 2.x migration later. |
| **`mcp` 2.x (2.4.0)** | Current SDK. Implements 2026-07-28 **and** serves the handshake era from the same stdio server. Its in-memory test `Client` takes a low-level `Server` directly. Python 3.11+, the same floor as WizLib (`pyproject.toml`: `python = "^3.11"`). | 2.4.0 is three days old. 2.x is a breaking API change from 1.x, but WizLib has no 1.x code to migrate. |
| Hand-rolled JSON-RPC over stdio | No dependency | Re-implements version negotiation, two protocol eras and cancellation. Not worth it. |

### Recommendation

**Build on `mcp` 2.x, declared as `mcp = ">=2.4,<3"` in an optional extra
`wizlib[mcp]`.** Use the **low-level `Server`** (`mcp.server.Server` with
`on_list_tools=` and `on_call_tool=`), not `MCPServer`.

Why:

- **Both protocol eras from one server.** The SDK docs say v2 "serves both
  revisions at once: the same `streamable_http_app()` (and the same stdio
  server) answers a 2025-era client's `initialize` and a 2026-era client's
  requests with nothing to configure" (*What's new in v2*,
  https://py.sdk.modelcontextprotocol.io/whats-new/). *(Prototype)*
  `mcp.types.version` lists the handshake versions `2024-11-05`,
  `2025-03-26`, `2025-06-18` and `2025-11-25`, plus the modern
  `2026-07-28`. A stdio client in `mode="legacy"` connected at `2025-11-25`,
  and in the default `mode="auto"` at `2026-07-28`. Both listed and called
  Busy tools.
- **The low-level `Server` is the documented choice for generated schemas.**
  "You drop down when the convenience layer is in the way: You need to emit
  an exact schema (loaded from a file, generated from a database), not one
  derived from a Python signature"
  (https://py.sdk.modelcontextprotocol.io/advanced/low-level-server/).
  WizLib's schemas come from argparse, not from type hints. Dyngle made the
  same choice (`dyngle/servers/mcp_server.py:165`).
- **The floor is 2.4** because 2.4.0 dropped Python 3.10 and fixed stdio
  handling, including large frames and invalid UTF-8
  (https://github.com/modelcontextprotocol/python-sdk/releases/tag/v2.4.0).
  The prototype ran on it. Any 2.x would do for what we use, so if 2.4.0
  turns out to have a regression, `>=2.3` is a safe fallback.
- **As an extra, not a hard dependency.** `mcp` 2.4.0 pulls in 28 packages,
  among them `pydantic`, `cryptography`, `starlette`, `uvicorn` and `httpx2`
  (counted from the prototype's wheel set). A WizLib CLI that doesn't serve
  MCP shouldn't carry them. `WizApp.mcp_main()` imports `wizlib.mcp` lazily
  and says how to install the extra if it's missing.

Things in 2.x the implementation must handle (from Dyngle PR #14 and the SDK
docs, all confirmed by the prototype):

- Handlers are constructor arguments with the shape
  `async (ctx, params) -> result`. There are no decorators.
- An exception raised from a low-level handler becomes a JSON-RPC protocol
  error (`-32603 Internal server error`), which the model never sees. The
  handler must catch errors and return
  `CallToolResult(is_error=True, ...)`. See *Nothing is checked for you* in
  the low-level server docs, and the 2.4.0 release notes.
- The low-level `Server` doesn't validate arguments against the input
  schema. We validate with `jsonschema`, which `mcp` already depends on.
- While serving, `stdio_server()` points fd 0 at the null device and fd 1 at
  stderr, and restores them on exit (*Migration guide*, "`stdio_server`
  keeps the protocol streams on private descriptors"). A stray `print()` in
  a command therefore can't corrupt the protocol, and a command that reads
  stdin gets EOF. *(Prototype)* confirmed: a `StreamHandler` set up during a
  tool call read empty text.

### Client compatibility

All four clients launch local servers over stdio. Because a v2 server
answers every protocol version listed above, the version each client offers
doesn't matter.

| Client | Local stdio servers | How it's configured | Source |
|---|---|---|---|
| **OpenCode** (required) | Yes | `opencode.json`: `"mcp": {"busy": {"type": "local", "command": ["busy-mcp"]}}`, or `opencode mcp add busy -- busy-mcp` | https://opencode.ai/docs/mcp-servers/ |
| Claude Code | Yes (the default transport) | `claude mcp add busy -- busy-mcp` | https://code.claude.com/docs/en/mcp-quickstart |
| Devin | Yes, but the server runs **on Devin's cloud machine**, not on the user's computer | Customize → MCPs → New MCP → STDIO, with command and args | https://docs.devin.ai/work-with-devin/mcp |
| GitLab Duo Agent Platform | Yes, in the IDE extensions (VS Code, JetBrains) and the Duo CLI. MCP must be turned on for the group. | `.gitlab/duo/mcp.json` or `~/.gitlab/duo/mcp.json`: `{"mcpServers": {"busy": {"type": "stdio", "command": "busy-mcp"}}}` | https://docs.gitlab.com/user/gitlab_duo/model_context_protocol/mcp_clients/ |

Caveats:

- **Devin**: Busy keeps its data in `~/.busy` (`busy/__init__.py:21-22`). A
  server on Devin's machine sees Devin's files, not the user's queues. It
  works technically but is only useful for apps whose data is reachable from
  there.
- **Not tested with the real clients.** The prototype used the SDK's own
  stdio client in both eras. Checking `busy-mcp` in OpenCode is an
  acceptance criterion of the Busy story.

### Relation to Dyngle's 2.x migration

Dyngle pins `mcp = "^1.23.1"` (`Dyngle/pyproject.toml`). Its migration to
2.3.0 (Dyngle#13, PR Dyngle#14) was cancelled in favour of this work. Two
things follow:

- **No conflict for now.** Dyngle doesn't install `wizlib[mcp]`, and pipx
  installs each app in its own environment. The pins would only clash if
  Dyngle used the extra while still pinning 1.x, and the later Dyngle
  migration removes Dyngle's own pin and server.
- **PR #14 is the reference for the 2.x API.** The handler shapes,
  `is_error` results, the missing schema validation and the in-memory
  `Client` test helpers above all come from it. So does the stdin hang that
  section 4 resolves. Its branch `coder/issue-13` is still on GitHub.

---

## 2. Command-to-tool mapping

### What WizLib already provides

- **Command name**: the `name` class attribute. Commands are found with
  `base.family_members('name')` (`wizlib/app.py:81`,
  `wizlib/class_family.py:36`).
- **Arguments**: argparse calls in each command's `add_args(parser)`
  classmethod (`wizlib/command.py:22`), on a `WizParser`
  (`wizlib/parser.py:47`). Base classes add shared arguments through
  `super().add_args(parser)`, as Busy's `QueueCommand` and
  `CollectionCommand` do (`busy/command/__init__.py:178`, `:260`).
- **Help text**: argparse `help=` per argument where present (for example
  `busy/command/view_command.py:27-38`). The command's class docstring
  describes the command, but WizLib doesn't pass it to argparse today
  (`wizlib/app.py:84` calls `add_parser(command.name, aliases=...)` with no
  `help` or `description`).
- **Missing values**: `handle_vals()` asks the UI for them, by hand in each
  command, for example `busy/command/add_command.py:31-34`.
- **Output**: `execute()` returns the result. `WizApp.run()` prints it to
  stdout and prints `command.status` to stderr (`wizlib/app.py:115-122`).
  Messages a command sends with `ui.send()` go to stderr
  (`wizlib/ui/shell_ui.py:31-55`).
- **Errors**: exceptions, which `WizApp.start()` prints as `TypeName: message`
  (`wizlib/app.py:66-73`). `CommandCancellation` sets the status instead
  (`wizlib/command.py:52`), and `AppCancellation` derives from
  `BaseException` (`wizlib/app.py:18`).

### Options considered

1. **Schema from the argparse actions, call by rebuilding a command line.**
   Build the input schema from the parser that `add_args()` fills. On a call,
   validate the arguments, turn them back into argv, and run them through
   the same parser. This works today with no change to apps, but it ties
   every interface to argparse and to the CLI's shape. Whatever argparse can
   express and JSON can't (custom `type=` callables, an option whose value
   is optional) leaks into the tools.
2. **Schema from argparse, call by building the namespace directly.** This
   skips argparse on the way in, so type conversion, `choices`, defaults and
   mutually exclusive groups would have to be re-implemented, and they would
   drift from the CLI.
3. **Declare tool inputs separately** (a dataclass or a dict per command).
   This is the most precise, but every argument is declared twice.
4. **Declare inputs once, without assuming an interface, and render them per
   interface** (recommended, S0). Each command declares its inputs as
   `Input` attributes. The CLI renders them to argparse and MCP renders them
   to JSON Schema. Option 1 remains as the bridge for commands that haven't
   migrated yet.

### Recommendation: option 4, with option 1 as the bridge

**Tool name**: the command's `name` (`add`, `view`, `pop1`). This fits MCP's
name rule of letters, digits, `_`, `-` and `.`. Hosts namespace tools by
server (`busy_add` in OpenCode, `mcp__busy__add` in Claude Code), so there's
no need to prefix. Aliases (`key`, such as `d` for `delete`) aren't exposed.

**Description**: the command's own class docstring, from `cls.__dict__`, not
an inherited one. Without a docstring, it is ``Run the `busy add` command``.
If the command has mutually exclusive inputs (`group=`), add a sentence such as "Use at
most one of: fixed, format, jinja, list."

**Input schema**: one property per declared input (S0):

| `Input` | JSON Schema |
|---|---|
| annotation `str`, `int`, `float`, `bool` | `string`, `integer`, `number`, `boolean` |
| annotation `list[T]` | `array` of `T` |
| `choices=` (a list, or a callable of the app) | `enum` |
| `default=` (not `None`, not on a prompted input) | `default` |
| `help=` | `description` |
| `prompt=` or `required=True` | listed in `required` |
| `group=` | a sentence in the description ("Use at most one of: ..."), checked on each call |

- **Property names**: the input's external name: `name=`, or else the
  attribute (`queue`, `state`, `add_tag`). The attribute (`queue_name`,
  `collection_state`) is internal, and the model never sees it.
- `"additionalProperties": false`.

**Call**: validate `arguments` against the schema with `jsonschema` and
return the error's `.message` if it fails. Check the groups. Then map the
external names to attributes and run `app.perform(name, values)` (S1). No
command line is involved.

**Commands still on `add_args()`** (the bridge) get the same schema, from
their argparse actions translated into `Input`s:

| argparse | `Input` |
|---|---|
| `store_true`, `store_false` | `bool` |
| `type=int` / `type=float` | `int` / `float` |
| anything else | `str` |
| `nargs='*'` or `'+'`, or `action='append'` | `list[...]` |
| `choices`, `default`, `help`, `required` | the same |
| a positional | `positional=True`, required if `nargs` is `None` or `'+'` |
| the long option (`--queue`) and the `dest` (`queue_name`) | `name='queue'` on attribute `queue_name` |
| a mutually exclusive group | `group=` |

Bridged calls are turned back into argv and parsed by the command's own
parser, so their behaviour is exactly the CLI's: options as `--long=value`,
flags as `--long`, append-options repeated, and positionals after `--`.
*(Prototype)* this handled `"-starts with a dash"` as `add` markup, gave
argparse's own message for `list` together with `format` (a mutually
exclusive group), and rejected `state: "later"` with the enum error.
Limitation: two optional positionals where only the second is given can't be
expressed as argv. No WizLib, Busy or Dyngle command has two.

**Result**: a list of `TextContent`, in this order:

1. messages the command sent with `ui.send()`, joined (for example the items
   `done` acted on, `busy/command/done_command.py:39`)
2. the result, `str(result)`, if not empty
3. `command.status`, if not empty (for example Busy's next item after
   `add`/`done`, `busy/command/__init__.py:240-244`)

If all three are empty, return `"(no output)"`, so that no client gets an
empty result. There's no `structured_content` or `output_schema` yet:
WizLib commands return text, and a command that returns data (such as
`dump`'s YAML) is still text to the model. That could be added later
through an opt-in annotation.

**Errors**: any exception, including `AppCancellation`, becomes
`is_error=True` with the sent messages plus `TypeName: message`, the same
text the CLI prints. Since this is a local stdio server, there's nothing to
hide from the user's own model. The model reads it and can retry.

### Annotations still needed

| Annotation | Where | Why it can't be derived |
|---|---|---|
| `prompt='Item'` on the `Input` | the input | Whether a command asks for a value is decided at run time inside `handle_vals()`. Nothing static says that `add`'s optional positional `markup` is in fact needed. #16 asks for such values to become required tool inputs, so they must be declared. See section 3 and S0. |
| `interactive = True` | command class | A command that launches an editor or GUI isn't visible from its arguments. See section 3. |

Not annotations but worth doing in Busy: write `help=` strings and
user-facing docstrings. Today `done`'s docstring is "Combined the old defer
and finish commands" and `add` has none. A model reads these as the tool's
documentation.

### Worked example: Busy `add`, `view` and `done`

The schemas were generated by the prototypes from Busy 8.2.0's `add_args()`
as they are, both through the argparse mapping and through the generated
declarations (S0), with the same result. The only addition is
`prompt='Item'` on `add`'s `markup`. The calls below ran on the bridge path.

**`add`** (`busy/command/add_command.py`), with no docstring, so the
description is the fallback ``Run the `busy add` command``:

```json
{
  "type": "object",
  "properties": {
    "queue":  {"type": "string", "default": "tasks"},
    "pop":    {"type": "boolean"},
    "when":   {"type": "string"},
    "markup": {"type": "string"}
  },
  "required": ["markup"],
  "additionalProperties": false
}
```

`markup` is required only because of `prompt=`. Without it, it's an optional
positional, and a call without it would reach `get_text('Item: ')` and fail
at run time. A prompted input has no `default` in the schema.

**`view`** (`busy/command/view_command.py`) has `--queue`, `filter` (from
`QueueCommand`) and `--state` with `choices` (from `CollectionCommand`,
widened by `MultiCollectionCommand`), plus its own options with help
strings:

```json
{
  "type": "object",
  "properties": {
    "queue":  {"type": "string", "default": "tasks"},
    "filter": {"type": "array", "items": {"type": "string"}},
    "state":  {"type": "string", "enum": ["done", "todo", "plan", "multi"], "default": "todo"},
    "fixed":  {"type": "string", "description": "comma-separated fields to output"},
    "format": {"type": "string", "description": "Python str.format template for each item"},
    "jinja":  {"type": "string", "description": "Jinja2 template for each item"},
    "list":   {"type": "boolean", "description": "List view with index numbers"},
    "unique": {"type": "boolean", "description": "Performs a mildly fuzzy deduplication of output items"}
  },
  "additionalProperties": false
}
```

The description is the docstring "View items from a queue. Default format
is just the 'simple' field.", plus "Use at most one of: fixed, format,
jinja, list."

**`done`** (`busy/command/done_command.py`) shows confirmation. Its
`--defer` option (dest `when`) becomes the property `defer`, and `--yes`
becomes `yes` (boolean).

Calls *(prototype, in-memory client, empty queue to start)*:

| Call | Result |
|---|---|
| `add {"markup": "Write the design note #wizlib"}` | `Write the design note #wizlib` (the status, the new top item) |
| `add {}` | error: `'markup' is a required property` |
| `view {"list": true}` | `1  Write the design note #wizlib` / `2  Review PR #busy` |
| `view {"fixed": "num,base,tags"}` | a fixed-width table |
| `view {"fixed": "nope"}` | error: `BusyError: Unknown field(s) nope` |
| `done {}` | error: `Write the design note #wizlib` / `Confirmation needed: Done 1 item?` |
| `done {"yes": true}` | `Review PR #busy` (the next item) |
| `delete {"filter": ["1"]}` | error showing the item and `Confirmation needed: Delete 1 item?` |

---

## 3. Which commands are exposed

### Options

| Option | For | Against |
|---|---|---|
| **Default on, with opt-out** | No work per app. New commands appear automatically. Fits "convention first". | A careless command shows up as a tool, but every exposed command is something the user can already run on the CLI. |
| Opt-in per command (`mcp = True`) or a list on the app | Explicit | One more annotation on every command. The list drifts from the commands. |
| Opt-in per app, all commands | Only apps that ship `<app>-mcp` expose anything | That's already true with a separate entrypoint (section 4), so it adds nothing. |

### Recommendation

**Every named command in the app's family is a tool by default, except those
marked `interactive = True`.** Exposure is opt-in **per app**, because an app
only has a server once it ships an `<app>-mcp` script. A launch option
`--tools add,view,...` narrows the set for a user who wants fewer tools in
context, like Dyngle's `--operations` (`dyngle/command/mcp_command.py:104`).
An unknown name in `--tools` is an error at startup.

### Purely interactive commands

**Is there a class-level indicator today? No.**

- WizLib has none. The closest is the module global `wizlib.io.TTY_OK`
  (`wizlib/io.py:14`), which test cases patch and which makes `ttyin()` raise
  "Command designed for interactive use". It's a process-wide switch for
  tests, not a property of a command.
- Busy's `is_writer` (`busy/command/__init__.py:120`) means "stop and
  restart the timer", not "needs a person". Busy's editor commands share a
  base class, `EditorCommandBase` (`busy/command/edit_command.py:7`), which
  runs an external editor through `subprocess.run`
  (`busy/util/edit.py:25`) rather than the UI. So a non-interactive UI alone
  wouldn't stop them, and under MCP stdin is the null device, so the editor
  would fail or hang.

**Proposed**: a class attribute `interactive = False` on `WizCommand`. It's
inherited, so one line on `EditorCommandBase` covers `edit` and `manage`.
Unlike `name`, it's read with `getattr`, not `get_member_attr`, so that base
classes can set it. In Busy, set it on:

- `EditorCommandBase` (`edit`, `manage`)
- `PrintCommand` (`print`), which opens a PDF in a desktop viewer
  (`busy/util/checklist.py:100`, `run(['open', ...])`)

Commands that prompt only when an argument is missing **aren't**
interactive. They're exposed, and the prompted values become required tool
inputs:

- **Declared prompts** (`prompt=`, S0) are listed in `required`.
- **Prompts that depend on run-time conditions** can't be required
  statically. Examples are Busy's `defer`/`done` asking for `--when` only if
  the items have no repeat rule (`busy/command/defer_command.py:37-48`), and
  confirmations. They go to the server's non-interactive UI (change S4),
  which refuses to prompt and raises. The model gets an `is_error` result
  with the prompt text, such as `Confirmation needed: Delete 1 item?`, after
  any messages already sent (the items). In effect the model gets a preview,
  then calls again with `yes: true` or the missing value. *(Prototype)*
  confirmed this for `done`, `delete` and the test app's `eat`/`dance`.

*(Prototype)* the Busy tools exposed this way were `activate add defer
delete describe done drop dump list null pick pop pop1 queues report simple
tags update view`. Busy may want `--tools` defaults or `interactive` on
`null` (a no-op for timing, `busy/command/__init__.py:293`) and on the
deprecated `list` (`busy/command/list_command.py:1`). That's an open
question below.

A security note: tools run with the user's permissions, as the CLI does. For
example, `view --jinja` reads a file path. MCP hosts ask before calling
tools, and the server adds no sandboxing beyond what the CLI has.

---

## 4. How the server starts

### The constraint

`WizApp.start()` (`wizlib/app.py:51-62`) parses the command line and then
constructs the app, which sets up every handler. `StreamHandler.__init__`
(`wizlib/stream_handler.py:17-29`) reads **all of stdin** if stdin isn't a
tty, then rebinds `sys.stdin` to the terminal (`os.ctermid()`). An MCP
client launches the server with stdin as a pipe carrying JSON-RPC, and keeps
it open. *(Prototype)* reproduced the Dyngle#14 report with WizLib's test
app (`DummyApp.start("sing", "la")` with stdin a pipe):

- Pipe kept open: **still blocked after 5 s.**
- Pipe holding an `initialize` request, then closed: printed `Singing la`
  and exited. The JSON-RPC request was swallowed as stream text, and nothing
  replied.
- `--stream /dev/null`: returned at once (Dyngle#14's workaround).

So whatever starts the server must never construct `StreamHandler` from the
real stdin.

### Options

| Option | For | Against |
|---|---|---|
| **A. Separate console script per app** (`busy-mcp = "busy:BusyApp.mcp_main"`) | Doesn't go through `start()`, so the stdin problem can't happen. MCP options (`--tools`) live in the MCP module, not in the app's CLI. No framework-defined command, which keeps to WizLib conventions. The command a client runs is obvious (`busy-mcp`). | One line in each app's `pyproject.toml`. A second executable per app. |
| B. A command in each app (`busy mcp`, as Dyngle does) | One executable | `start()` sets up handlers before the command runs, so the stdin problem stays unless the command patches around it. WizLib would have to inject a command into every family, which it never does today, or each app copies it. The `mcp` command would list itself as a tool unless excluded. |
| C. A global option (`busy --mcp`) handled in `start()` | One executable, no new command | Mixes a server mode into the CLI parser. It can collide with handler options (`-m`), and the default-command fallback (`wizlib/app.py:57-60`) makes the parsing order subtle. `start()` would still need a special path before the handlers are set up. |
| D. A generic runner (`python -m wizlib.mcp busy:BusyApp`) | Zero changes to apps | The client config needs a Python module path and the app's interpreter. Hard to discover. |

### Recommendation: A, with D available for free

- **`WizApp.mcp_main()`**, a classmethod next to `main()`
  (`wizlib/app.py:46`), lazily imports `wizlib.mcp` and calls
  `serve(cls, sys.argv[1:])`.
- **`wizlib/mcp.py`** (the "own module") holds everything MCP:
  - the launch parser: each handler's `add_args()` except `ui` and
    `stream`, plus `--tools`
  - the low-level `Server`
  - the mapping in section 2
  - `stdio_server()`
- **Each app** adds one line, `busy-mcp = "busy:BusyApp.mcp_main"`, under
  `[tool.poetry.scripts]`, next to `busy = "busy:BusyApp.main"`.
- **How the server keeps `StreamHandler` off stdin**: the launch parser
  doesn't offer `--stream`, and each call's app is built with an explicit
  empty stream (in the prototype, `stream=os.devnull`, which works with
  today's `StreamHandler`). It never reads fd 0 or opens the terminal.
  *(Prototype)* WizLib's test app, which has `StreamHandler`, served over
  stdio with stdin kept open by the client and answered at once.
- `python -m wizlib.mcp module:AppClass` (option D) costs about five lines in
  `wizlib/mcp.py`. It's useful for trying an app before it ships a script.
  That's optional.

Launch options are the app's handler options. For example,
`busy-mcp --config ~/work/.busy.yml` works like `busy --config ...`. The UI
is always the non-interactive one.

Should commands that read `app.stream.text` (Dyngle's, or the test app's
`dance`) get the text through an optional tool input? That's an open
question. Busy doesn't use `StreamHandler` (`busy/__init__.py:17`).

---

## 5. asyncio and testing

### How the async server calls sync commands

| Option | For | Against |
|---|---|---|
| Call the command directly in the async handler (Dyngle today, `dyngle/servers/mcp_server.py:210-236`) | Simplest | Blocks the event loop for the length of the command, so the server can't answer pings or cancellations meanwhile. |
| **`anyio.to_thread.run_sync`, one call at a time** | The loop stays responsive. One call at a time matches how a CLI user works and keeps global state safe (`sys.stdout` capture, Busy's storage). | A cancelled call can't interrupt the thread. It finishes and its result is dropped, which the 2026-07-28 spec requires anyway: no response after cancellation. |
| Make commands async | | Rewrites every app for no gain. |

**Recommendation**: the `on_call_tool` handler validates, then runs
`anyio.to_thread.run_sync(run_one, name, arguments)` under an `anyio.Lock`.
`run_one` builds a **new app instance per call**:
`app_cls(**launch_handler_vals)` with the non-interactive UI and an empty
stream. It runs the command and returns the result.

A new app per call means:

- Config is re-read on each call, so edits are picked up (it's cheap).
- No state leaks between calls.
- Busy's per-run lock release (`busy/__init__.py:55-62`) happens after
  every call, so the CLI and the MCP server can share `~/.busy` safely
  through Busy's existing file lock (`busy/storage/file_storage.py:18-92`).

The MCP SDK docs make the same choice for plain `def` tools: "the SDK runs it
in a thread so it never blocks the server" (*Tools*,
https://py.sdk.modelcontextprotocol.io/servers/tools/). *(Prototype)*
worked: about 2.5 s per stdio session, including Python start-up.

The prototype captured output with `redirect_stdout`/`redirect_stderr`
around `app.run()`. That works under the lock, but it swaps process-global
streams. Change S1 removes the need.

### Testing

Dyngle's MCP tests call handlers through `server.request_handlers[...]`
(Dyngle `test/test_20251203_tool_metadata_mcp_server.py:35`). That API was removed
in 2.x, so seven test files had to be rewritten in PR #14. Dyngle's
integration test over stdio is commented out
(Dyngle `test/test_mcp_server_integration.py`). The lesson is to test only through
the SDK's public `Client`.

**Recommendation**:

- **In-memory tests** with `mcp.Client(server, raise_exceptions=True)`,
  which takes a low-level `Server` directly
  (https://py.sdk.modelcontextprotocol.io/get-started/testing/), run inside
  `asyncio.run()` as Dyngle's tests do. WizLib's suite is unittest-style on
  pytest, so the anyio pytest plugin isn't needed. These cover:
  - the schema generation table
  - required and prompted inputs
  - value mapping for declared commands, and argv round-trips for bridged
    ones (dashes, lists, flags, choices, exclusive groups)
  - results, status and messages
  - errors (exceptions, `AppCancellation`, missing input, validation)
  - `--tools`
  - `interactive` exclusion

  They run against `test/dummy`, extended with a couple of commands (a
  prompted argument, an interactive command).
- **Helpers in `wizlib/test_case.py`** so that apps can test their tools in
  one line: `WizLibTestCase.mcp_tools(app_cls)` and
  `WizLibTestCase.mcp_call(app_cls, name, arguments, **handler_vals)`. Busy
  then tests `add`, `view` and `done` through them, with `BusyTestCase`'s
  mocked storage.
- **One stdio smoke test** that starts the test app's server as a subprocess
  with `mcp.StdioServerParameters`, keeping stdin open, in both `mode="auto"`
  and `mode="legacy"`. It lists tools and makes one call. This is the
  regression test for the stdin hang. It takes about 2-3 s and doesn't count
  towards coverage, since it runs in a subprocess.
- CI is unchanged apart from installing the extra for tests: the `mcp` extra
  goes in the dev group.

---

## 6. Structural changes to WizLib

Each change lists where things live today, the proposal, why it helps, the
impact on existing apps, and when it should land. All are non-breaking
(minor releases) unless noted. S2 (kept parsers) and S3 (`prompt=` on
`add_argument()`) from the first draft of this note are folded into S0.

### S0. Commands declare their inputs, and each interface renders them (recommended, the main change)

#### Today

A command's definition mixes three things:

- **What inputs it takes**: `add_args(parser)` (`wizlib/command.py:22-26`).
  These are argparse calls, so the declaration *is* a CLI parser. Handlers
  work the same way (`wizlib/handler.py:13-17`, `--config`/`-c` and so on).
- **How missing inputs get filled**: `handle_vals()`
  (`wizlib/command.py:33-36`). It computes defaults (config lookups, stream
  text), asks the user through `self.app.ui`, validates, and shows previews
  and confirmations.
- **What it does**: `execute()`.

The app is the CLI as well. `WizApp.main()`, `start()` and `initialize()`
(`wizlib/app.py:45-92`) build argparse, and `run()` prints.

Only the first of these, and the app's entry, are tied to the CLI:

- `handle_vals()` takes no arguments, and it reaches the user only through
  `app.ui`. The UI family was designed from the start for several front ends
  ("shell, curses, Slack, etc", `wizlib/ui/__init__.py:1-3`).
- At run time a command is built from a plain dict,
  `WizCommand(app, **vals)` (`wizlib/command.py:28-31`), which knows nothing
  about argparse.

So the change is:

- Replace `add_args()` with declarations that don't assume any interface.
- Keep `handle_vals()`'s signature, but narrow what goes in it.
- Move the CLI out of `WizApp` into one interface module among others.

#### Proposed: declarations

```python
from wizlib.inputs import Input, NO_INPUT


class QueueCommand(BusyCommand):
    queue_name: str = Input('tasks', name='queue', short='q',
                            help='Queue to work on')
    filter: list[str] = Input(positional=True,
                              help='Item numbers, ranges or tags')


class AddCommand(QueueCommand):
    """Add an item to the end of a queue"""

    name = 'add'
    pop: bool = Input(short='p', help='Add it at the top instead')
    when: str = Input(short='w', help='Plan it for this date instead')
    markup: str = Input(positional=True, prompt='Item',
                        help='The new item, in BusyML')
    filter = NO_INPUT
```

Rules:

- **Types**: an `Input` is a class attribute, and its annotation gives the
  type: `str`, `int`, `float`, `bool`, or `list[...]` of one of those.
- **Choices**: `choices=` takes a list, or a callable of the app for choices
  known only at run time (Dyngle's operation names,
  `dyngle/command/run_command.py:41-43`).
- **Names**: the attribute is the name the command's code uses
  (`self.queue_name`). `name=` is the external name that every interface
  shows: `--queue` on the CLI, `queue` as a tool property. It defaults to the
  attribute name.
- **Inheritance**: inputs are inherited through the class hierarchy. A
  subclass redeclares an input to change it (`MultiCollectionCommand` widens
  `choices`) and uses `NO_INPUT` to drop one. `AddCommand` has no `filter`;
  today it gets that by not calling `super().add_args()`
  (`busy/command/add_command.py:17-23`).
- **Values**: `Input` is a non-data descriptor. `self.markup` reads the value
  given, or else the default, just as today's plain class attributes do
  (`when: str = ""`, `busy/command/add_command.py:14`). The declarations
  replace those attributes.
- **Meaning that every interface uses**: `help`, `default`, `choices`,
  `required`, `prompt`, and `group` (mutually exclusive inputs).
- **Hints for one interface**, which the others ignore: `short=` and
  `positional=` for the CLI. Other interfaces can add their own optional
  hints the same way.
- **Description**: the command's docstring describes it everywhere, in CLI
  help and as the tool description (this was S2).
- **Handlers** follow later in the same way. For example, `ConfigHandler`
  would declare `config: str = Input(short='c')` instead of overriding
  `add_args()`.

#### How the interfaces use them

- **CLI** (`wizlib/cli.py`, the code now in `WizApp.main()`, `start()` and
  `initialize()`) renders each command's inputs into its subparser:
  - a positional input becomes a positional argument, with `nargs='?'` or
    `'*'` as needed
  - any other input becomes `--name`/`-short`
  - `bool` becomes `store_true`
  - a list option becomes `append`
  - `group` becomes a mutually exclusive group

  Values come back keyed by attribute. The command lines users type don't
  change.
- **MCP** (`wizlib/mcp.py`) renders the inputs to JSON Schema (section 2) and
  takes values from the call.
- **Later interfaces** (a TUI form, HTTP, a chat bot) render the same
  declarations and supply a UI.
- **Shared run path**: `app.perform(name, values)` (S1) builds
  `Command(app, **values)`, then runs `handle_vals()` and `execute()`.

#### `handle_vals()`

Keep the method and its signature, which don't depend on any interface. Two
things change:

- **Prompting for a missing value moves to `prompt=`.**
  `WizCommand.handle_vals()` asks `app.ui.get_text()` for each prompted input
  that wasn't provided. An interface that can't ask, such as MCP, lists
  prompted inputs as required, which is the rule from #16.
- **What stays**: computed defaults (config lookups), validation, previews
  and confirmations. The rule is to reach the user only through
  `self.app.ui` (or `self.confirm()`, S7), and never through argparse,
  `print()` or `sys.stdin`.

S4 completes the UI contract that each interface implements. Later, MCP's
2026-07-28 multi-round-trip requests could turn a confirmation into a real
question put to the user, instead of an error the model has to read.

#### Outputs

These stay the same in substance. `execute()` returns the result and
`status` holds a short summary. S1 returns them instead of printing them.
Typed or structured results can come later.

#### Migration

1. **Bridge** (4.x, non-breaking). If a command family still overrides
   `add_args()`, WizLib translates its argparse actions into `Input`s at run
   time, using the table in section 2. So MCP and later interfaces work for
   apps that haven't migrated. The CLI keeps calling `add_args()` directly
   for those apps, so their CLI behaviour can't change. Migrate a family as a
   whole: a base class with `add_args()` under declared subclasses, or the
   reverse, isn't supported.
2. **Codemod**: `python -m wizlib.migrate busy:BusyApp` prints, for each
   command class, the declarations to paste in. It prints only what differs
   from the parent class, `NO_INPUT` for an input that was dropped, and a
   warning for anything it can't express. The prototype's output for Busy,
   verbatim apart from shortened help strings:

   ```python
   class QueueCommand(BusyCommand):
       queue_name: str = Input('tasks', name='queue', short='q')
       filter: list[str] = Input(positional=True)
   class CollectionCommand(QueueCommand):
       collection_state: str = Input('todo', name='state', short='s', choices=['done', 'todo', 'plan'])
   class MultiCollectionCommand(CollectionCommand):
       collection_state: str = Input('todo', name='state', short='s', choices=['done', 'todo', 'plan', 'multi'])
   class AddCommand(QueueCommand):
       pop: bool = Input(short='p')
       when: str = Input(short='w')
       markup: str = Input('', positional=True)
       filter = NO_INPUT
   class ViewCommand(MultiCollectionCommand):
       fixed: str = Input(short='f', help='comma-separated fields ...', group='group1')
       format: str = Input(short='t', help='Python str.format template ...', group='group1')
       jinja: str = Input(short='j', help='Jinja2 template ...', group='group1')
       list: bool = Input(False, short='i', help='List view ...', group='group1')
       unique: bool = Input(False, short='u', help='Performs a mildly fuzzy ...')
   class DoneCommand(Deferable):
       when: str = Input(name='defer', short='d')
       yes: bool = Input(short='y')
   class UpdateCommand(CollectionCommand):
       add_tags: list[str] = Input(name='add_tag', help='Add a tag ...')
       remove_tags: list[str] = Input(name='remove_tag', help='Remove a tag ...')
       set_vals: list[str] = Input(name='set_val', help='Set a data val ...')
   ```

   The developer then:
   - names groups
   - adds `prompt=`, `help=` and docstrings
   - deletes `add_args()` and the hand-written prompts
3. **Equivalence check**: the codemod also parses generated sample command
   lines through the old parser and the one rendered from the declarations,
   and reports every difference.
4. **Removal** in 5.0, a major release: the bridge and `add_args()` go, and
   `WizParser` becomes internal to the CLI interface. This comes after the
   SteamWiz apps have migrated (Busy, Dyngle, Filez4Eva, Kwark, SwytchIt).
   All of them use plain argparse arguments.

#### What the prototype showed

The second prototype covered Busy 8.2.0's 28 command classes.

- **Equivalence**: translating every `add_args()` and rendering the CLI from
  the declarations gave the same parse result for 1288 of 1372 sample
  command lines. All 84 differences come from one quirk. Busy's `--queue` has
  `nargs='?'` (`busy/command/__init__.py:181`), so a bare `-q` means "queue
  `None`". The neutral model has no "option whose value is optional", and
  the translator warned about it. In the Busy story, Busy decides whether
  that's a bug (most likely, since a queue of `None` fails later) or needs
  `const=`.
- **Busy's tests**: with every Busy command's `add_args()` deleted and its
  CLI rendered from the generated declarations, all of Busy's 271 tests
  passed, the same as before.
- **Two lessons for the codemod**:
  - `CollectionCommand.add_args()` reads `cls.states`
    (`busy/command/__init__.py:258-265`), so `MultiCollectionCommand`
    changes its choices without overriding `add_args()`. The codemod must
    compare every class in the family with its parent, not only the classes
    that override `add_args()`.
  - Declared defaults must be argparse's (`None` for flags), not the old
    class attributes (`pop: bool = False`). `provided()` counts `False` as
    given (`wizlib/command.py:38-43`). A first attempt that used the class
    attributes changed behaviour.
- **A Python detail**: an input named `list` (`ViewCommand --list`) shadows
  the builtin inside the class body, so a later `list[str]` annotation in
  that class fails. Use `typing.List` there, or
  `from __future__ import annotations`.

#### Alternatives for the declaration form

| Form | Against |
|---|---|
| **`Input` descriptors with annotations** (above) | A small descriptor class (about 60 lines in the prototype) |
| `@dataclass` commands | WizLib moved away from dataclasses for commands (`wizlib/command.py:1`). A generated `__init__` conflicts with `WizCommand(app, **vals)`, and defaults in base classes force field-order rules on subclasses. |
| A list on the class, `inputs = [Input('queue', ...)]` | No annotation types. Overriding by name in subclasses is manual. Nothing links `self.queue_name` to its declaration. |
| Pydantic models | JSON Schema for free, but a heavy dependency for every CLI, and a second object model next to the command. |
| Keep argparse as the shared format (option 1 in section 2) | No change to apps, but every new interface has to read a CLI parser back, along with the CLI's quirks. |

#### Why

- **Interfaces become peers.** The CLI is one renderer among several, and no
  interface reads another's parser back.
- **Fidelity.** Types, required and prompted inputs, groups and help are
  declared, not inferred.
- **Readability.** A command's inputs sit at the top of the class like
  dataclass fields, and the hand-written prompt code goes away.
- **Tests stay the same**: `AddCommand(app, markup='x')` still works.

#### Impact

- **Non-breaking in 4.x**, thanks to the bridge. Apps migrate when they want
  to; Busy goes first, together with its MCP adoption.
- **Breaking in 5.0**, when `add_args()` is removed.
- **Costs**: a new module (about 250 lines in the prototype, translator
  included), a rewrite of `docs/command.md`, and one pass over every app.

#### When

First. The MCP server then reads `inputs()`, and the argparse mapping in
section 2 becomes the bridge rather than the design. The bridge also means
the order isn't forced: if MCP is wanted sooner, the server can ship on the
bridge and S0 can follow.

### S1. `run()` returns values; printing is separate (recommended, before the server)

- **Today**: `WizApp.run()` (`wizlib/app.py:103-122`) chooses and runs the
  command, then prints the result to stdout and the status to stderr. There
  is no way to get the values without capturing the process's streams. Busy
  overrides `run()` to release its storage lock (`busy/__init__.py:55-62`).
- **Proposed**: `WizApp.perform(name, values)` chooses and runs the command and
  returns `(result, status)`. `run(**vals)` calls `perform()` and prints, as
  before. The MCP server calls `perform()`. An app's per-run cleanup goes in
  `perform()`.
- **Why**: separates "do the command" from "present it on a terminal". The
  CLI and MCP become two presenters of one operation, and the server avoids
  swapping `sys.stdout`. It also helps tests (`parse_run`,
  `wizlib/app.py:124`).
- **Impact**: none for apps that don't override `run()`. Busy's override
  keeps working for the CLI but would be skipped by MCP. The Busy story
  moves it to `perform()`.
- **When**: before the server, since the server builds on it.

### S4. A UI interface and a non-interactive UI (recommended, before the server)

- **Today**: the base `UI` (`wizlib/ui/__init__.py:141-145`) defines only
  `send()`. `get_text()` and `get_option()` exist only on `ShellUI`
  (`wizlib/ui/shell_ui.py:63-86`), and running without a person is handled
  by the test-only global `TTY_OK` (`wizlib/io.py:14`).
- **Proposed**:
  - The base `UI` declares `send()`, `get_text()` and `get_option()`.
  - A new `NonInteractiveUI` collects `send()` messages and raises
    `InputRequired` (a `WizArgumentError` subclass) from `get_text()` and
    `get_option()`, with the prompt text.
  - It's selectable as `--ui noninteractive` on the CLI too (for scripts and
    CI), and the MCP server always uses it.
- **Why**: makes the UI contract explicit, gives MCP a clean way to turn
  prompts into errors, and gives the CLI a scripted mode that fails fast
  instead of waiting for a keystroke.
- **Impact**: none. `ShellUI` is unchanged and `TTY_OK` stays for tests.
- **When**: before the server.

### S5. `StreamHandler` reads stdin only when asked (independent, any time)

- **Today**: `StreamHandler.__init__` (`wizlib/stream_handler.py:17-29`)
  reads all of stdin at start-up, whether or not the command uses it, and
  rebinds `sys.stdin` to the terminal. Any WizLib CLI started from a script
  with stdin inherited as an open pipe hangs, even for commands that never
  read it. That's the same hang as under MCP.
- **Proposed**: read on first access to `.text`. Accept an explicit value
  (`StreamHandler.setup('')` or a `text=` argument) meaning "no stream, don't
  touch stdin".
- **Why**: fixes the CLI hang and makes the server's empty stream an API
  rather than `os.devnull`.
- **Impact**: behaviour changes for a command that prompts before reading
  the stream while stdin is a pipe. Today the eager read has already
  rebound stdin to the tty. The story must keep that working, for example
  by having `ShellUI` read the tty explicitly, and test it (there's an empty
  placeholder, `test/test_20260115_stream_input_interactive_session.py`).
- **When**: not needed for MCP, because section 4 avoids the problem. Do it
  whenever it's convenient.

### S6. `interactive` attribute (recommended, with the server)

`interactive = False` on `WizCommand` (section 3). It's a one-line change
that belongs to the server story.

### S7. Confirmation and `--yes` in WizLib (optional, after the server)

- **Today**: Busy's `add_yes_arg()` and `confirm()`
  (`busy/command/__init__.py:85-109`) each carry "TODO: Move to wizlib".
- **Proposed**: move them into `WizCommand`.
- **Why**: WizLib would know which commands confirm, so the MCP description
  could say "without `yes`, returns a preview and asks for confirmation".
- **Impact**: none for WizLib apps. Busy removes its copy.
- **When**: after the server, since S4's error result already covers
  confirmations.

### Considered and not recommended

- **Dropping argparse for the CLI.** S0 changes how inputs are declared, not
  how the CLI parses them. argparse stays as the CLI interface's engine.
- **Async commands.** They aren't needed (section 5).
- **A framework-defined `mcp` command.** See section 4, option B.

---

## 7. Proposed split

Draft stories, in order. All WizLib changes are minor releases.

**1. WizLib: `perform()` returns values (S1).**
AC:
- `WizApp.perform(name, values)` returns `(result, status)`.
- `run()` prints exactly as today.
- Tests cover both.
- `docs/wiz-app.md` documents `perform()` and says per-run cleanup goes
  there.

**2. WizLib: UI interface and non-interactive UI (S4).**
AC:
- The base `UI` declares `send`, `get_text` and `get_option`.
- `NonInteractiveUI` (`--ui noninteractive`) collects messages and raises
  `InputRequired` with the prompt text from `get_text`/`get_option`.
- Tests: one for each method, and the test app's `eat` and `talk` under it.
- `docs/ui-handler.md` updated.

**3. WizLib: declared command inputs (S0).**
AC:
- `wizlib/inputs.py` with `Input`, `NO_INPUT` and `inputs(cls)`: types from
  annotations, inheritance, overrides, `name=`, `short=`, `positional=`,
  `help=`, `default=`, `choices=` (list or callable), `required=`,
  `prompt=` and `group=`.
- The CLI moves out of `WizApp` into `wizlib/cli.py`. `WizApp.main()` and
  `start()` keep working.
- The CLI renders declared inputs into each subparser, with the command
  docstring as description.
- The bridge: families that override `add_args()` use it unchanged on the
  CLI and are translated for other interfaces.
- `WizCommand.handle_vals()` asks for unprovided prompted inputs through
  `ui.get_text`.
- `python -m wizlib.migrate module:App` prints declarations per class, with
  warnings and the parse-equivalence report.
- `test/dummy` is migrated, and the existing CLI tests pass unchanged.
- `docs/command.md` describes declarations, and `add_args()` as legacy.

**4. WizLib: local MCP server (sections 1-5, S6).**
AC:
- `wizlib[mcp]` extra with `mcp>=2.4,<3`.
- `wizlib/mcp.py` with the low-level server.
- `WizApp.mcp_main()`.
- `interactive` attribute.
- The mapping in section 2, from `inputs()`: schema table, required and
  prompted inputs, group sentence and check, jsonschema validation,
  result/status/messages, errors as `is_error`.
- The argv round-trip for bridged commands.
- Exposure and `--tools` as in section 3.
- Each call runs in a thread on a new app, one at a time.
- No `StreamHandler` read of stdin.
- In-memory tests on `test/dummy`, both declared and bridged commands,
  covering each item above.
- One stdio smoke test in both modes with stdin kept open.
- `WizLibTestCase.mcp_tools`/`mcp_call` helpers.
- A new docs page "MCP server" covering how an app adopts it and client
  configuration for OpenCode, Claude Code and GitLab Duo.

**5. Busy: declared inputs and the MCP server.**
AC:
- Every command class uses declarations from the codemod, and `add_args()`
  is gone.
- The bare `-q` quirk is resolved one way or the other, and the equivalence
  report is otherwise clean.
- `prompt='Item'` on `add`'s `markup`, replacing its hand-written prompt.
- User-facing docstrings and `help=` on every exposed command and input.
- Depends on `wizlib[mcp]` (or a `busy[mcp]` extra, per the open question),
  and `busy-mcp = "busy:BusyApp.mcp_main"`.
- `BusyApp.run` override moved to `perform`.
- `interactive = True` on `EditorCommandBase` and `PrintCommand`.
- Tests for `add`, `view`, `done`/`delete` (confirmation) and exclusion of
  `edit`/`manage`/`print` via the helpers. Busy's existing tests pass
  unchanged.
- A docs page for `busy-mcp`.
- Checked by hand in OpenCode: `busy-mcp` connects, lists tools, and `add`
  and `view` work.

**6. WizLib: `StreamHandler` reads lazily (S5).** Independent.
AC:
- `busy`-style CLI use with stdin an open pipe doesn't hang for commands
  that don't read the stream.
- An explicit "no stream" value exists.
- Prompting after piped input still reaches the terminal.
- Tests.

**7. WizLib: confirmation and `--yes` (S7).** Optional, after 4.
AC:
- `add_yes_arg`/`confirm` are in `WizCommand` (as a declared `yes` input).
- The MCP description mentions `yes` for commands that confirm.
- Busy uses them (a Busy follow-up).

**8. Later: WizLib 5.0.**
- The bridge and `add_args()` are removed, and handlers declare their
  inputs.
- This comes after Dyngle, Filez4Eva, Kwark and SwytchIt have migrated with
  the codemod (one story each).

Later and out of scope here: other apps; Dyngle onto the WizLib server
(removes Dyngle's `mcp` pin and server); configured subcommands as tools
(its own epic).

### Open questions

1. **Accept `mcp>=2.4,<3` as an optional extra** rather than a hard
   dependency? And should Busy depend on `wizlib[mcp]` directly (so
   `busy-mcp` always works, at the cost of 28 more packages in every Busy
   install), or offer `busy[mcp]`? My recommendation is the extra.
2. **Default on, with `interactive` and `--tools`**, or opt-in per command?
3. **Names**: `Input`, `NO_INPUT`, `prompt=`, `interactive`, and
   `noninteractive` as the UI's name. Should any be different?
4. **Busy's tool set**: should `null` and the deprecated `list` be tools?
5. **Stream text as a tool input**: should apps with `StreamHandler` get an
   optional `input` string per tool that becomes `app.stream.text`? Not
   needed for Busy. It matters for Dyngle later.
6. **Generic runner** (`python -m wizlib.mcp module:App`): include it in
   story 4, or leave it out?
7. **Order**: should stories 1-3 go first as separate PRs, as above, or be
   folded into story 4? In particular, should S0 come before the server (as
   proposed), or should the server ship on the bridge first?
8. **Adopt S0 at all?** The alternative is to keep `add_args()` as the
   definition and have MCP read argparse permanently (option 1 in
   section 2). That's less work now, but every future interface inherits
   the CLI's shape.
9. **Declaration form**: `Input` descriptors with annotations (proposed), or
   one of the alternatives in S0?
10. **`handle_vals()`**: keep the name, or rename it (for example to
    `prepare()`) now that prompting has moved out? A rename touches every
    app, so I'd keep it.
11. **When to cut 5.0** (removing `add_args()`): once all five SteamWiz apps
    have migrated, or keep the bridge indefinitely?
