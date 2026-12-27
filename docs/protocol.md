# App protocol

This page specifies **version 1** of the app protocol: how a program (the **caller**) runs the commands of a command-line program (the **app**) without going through its command-line interface. The caller starts the app, sends it requests on stdin and reads responses on stdout.

WizLib apps speak this protocol, and ThaumWyre is the first caller. Nothing here depends on Python or on WizLib: any program that follows this page is an app, and any program that follows it is a caller. Servers built on the protocol (MCP, HTTP and others), and how they handle timeouts and restarts, are specified by those servers, not here.

Messages are JSON-RPC 2.0. Each request runs one command, and the command either runs (`ok`), says what it needs before it can run (`needs`), or fails with an error. The design behind it is in the [design note](design/app-protocol.md).

## JSON Schemas

The messages are described by these JSON Schemas (draft 2020-12). Each has an `$id` under `https://wizlib.steamwiz.io/protocol/v1/`, and they refer to each other by relative `$ref`.

| Schema | Describes |
|---|---|
| [request.json](protocol/v1/request.json) | A request (`describe` or `run`) |
| [run-params.json](protocol/v1/run-params.json) | The `params` of `run` |
| [response.json](protocol/v1/response.json) | A response, with a result or an error |
| [describe-result.json](protocol/v1/describe-result.json) | The result of `describe` |
| [outcome-ok.json](protocol/v1/outcome-ok.json) | The `ok` outcome of `run` |
| [outcome-needs.json](protocol/v1/outcome-needs.json) | The `needs` outcome of `run` |
| [issue.json](protocol/v1/issue.json) | One issue, in `needs` and in the `incomplete` error |
| [messages.json](protocol/v1/messages.json) | The messages a command sent |
| [error.json](protocol/v1/error.json) | The error object, with its codes |
| [error-incomplete.json](protocol/v1/error-incomplete.json) | The `data` of error `-32001` (`incomplete`) |
| [error-failed.json](protocol/v1/error-failed.json) | The `data` of error `-32002` (`failed`) |
| [error-cancelled.json](protocol/v1/error-cancelled.json) | The `data` of error `-32003` (`cancelled`) |
| [error-interactive.json](protocol/v1/error-interactive.json) | The `data` of error `-32004` (`interactive`) |

## Starting protocol mode

The caller starts the app **with app-level options only, and no command**:

```sh
busy --config ~/work/.busy.yml
```

- App-level options are the options that apply to the whole app rather than to one command, such as the path of a config file. They're given as command-line arguments, as they would be on the command line, and they apply to every request in the session. They're never sent in requests. `describe` lists them (see [`describe`](#describe)).
- An app is in protocol mode **only because of its arguments**: it has app-level options at most, and no command. Whether stdin is a terminal or a pipe makes no difference.
- If stdin is a terminal, the app should write a one-line hint to stderr, such as `busy: reading protocol requests from stdin; see "busy help" for commands`, and then read requests as usual. A person can type requests by hand to try things out.

## Transport and framing

- **Requests** are JSON-RPC 2.0 request objects, one per line ([JSON Lines](https://jsonlines.org/)), on the app's stdin.
- **Responses** are JSON-RPC 2.0 response objects, one per line, on the app's stdout.
- Text is UTF-8. Every message is one line: a message never contains a raw line break (line breaks inside strings are escaped, as JSON requires). Each response ends with a line feed (`\n`). The app skips lines that are empty or contain only whitespace.
- **One response per request, in the order the requests arrived.** Notifications get no response (see [Notifications and batches](#notifications-and-batches)).
- **Sequential**: the app handles one request at a time and writes its response before it reads the next one. A caller that wants calls to run in parallel starts more processes.
- **stdout carries only protocol responses.** Anything else the app or its commands write goes to stderr. Callers may log stderr but don't parse it.
- At **EOF on stdin**, the app finishes the request in hand, writes its response and exits with status 0.

## Sessions and atomic requests

A **session** is one run of the app in protocol mode, from start to EOF. A caller may send one request and close stdin (one process per call), or keep the process for many requests to avoid start-up cost. Both are the same to the app.

**Each request is atomic.** No state carries over from one request to the next except what's on disk. The app re-reads its config for each request, so edits to the config are picked up during a session. Two identical requests in a session behave as they would in two sessions.

## Requests and responses

A request has these members:

| Member | Meaning |
|---|---|
| `jsonrpc` | Always `"2.0"`. |
| `id` | Chosen by the caller and copied into the response. A string or a number (an integer is best), never `null`. |
| `method` | `describe` or `run`. |
| `params` | An object. Required for `run`. For `describe`, omitted or `{}`. |

A response has `jsonrpc` (`"2.0"`), the request's `id`, and either `result` or `error`, never both. When the app can't read the request's `id` (the line isn't JSON, or isn't a request object), the response's `id` is `null`.

Results and error data are JSON objects. Callers ignore fields they don't know in them (see [Versioning](#versioning)).

### Notifications and batches

- **Notifications**, request objects without an `id` member, are ignored: the app doesn't run them and sends no response.
- **Batches**, JSON arrays of requests, aren't supported. The app answers the line with one `-32600` (Invalid Request) error, with `id` `null`, and runs none of its requests.

```json
→ {"jsonrpc":"2.0","method":"describe"}
→ [{"jsonrpc":"2.0","id":7,"method":"describe"}]
← {"jsonrpc":"2.0","id":null,"error":{"code":-32600,"message":"Batches are not supported"}}
```

In the examples on this page, `→` is a line the caller writes to the app's stdin and `←` a line the app writes to its stdout. The arrows and the space after them aren't part of the line.

## `describe`

`describe` returns what the app offers: its protocol version, its app-level options and its commands with their inputs.

```json
{"jsonrpc": "2.0", "id": 1, "method": "describe"}
```

The result ([describe-result.json](protocol/v1/describe-result.json)), here for Busy, with only some of its commands:

```json
{
  "protocol": 1,
  "app": {
    "name": "busy",
    "version": "9.0.0",
    "description": "Personal task and plan manager"
  },
  "options": {
    "type": "object",
    "properties": {
      "config": {"type": "string", "description": "Path to the config file"}
    },
    "additionalProperties": false
  },
  "commands": [
    {
      "name": "add",
      "description": "Add an item to the end of a queue",
      "inputs": {
        "type": "object",
        "properties": {
          "queue": {"type": "string", "default": "tasks", "description": "Queue to work on"},
          "pop": {"type": "boolean", "description": "Add it at the top instead"},
          "when": {"type": "string", "description": "Plan it for this date instead"},
          "markup": {"type": "string", "description": "The new item, in BusyML"}
        },
        "required": ["markup"],
        "additionalProperties": false
      },
      "exclusive": [],
      "confirms": false,
      "interactive": false
    },
    {
      "name": "done",
      "description": "Mark items as done",
      "inputs": {
        "type": "object",
        "properties": {
          "queue": {"type": "string", "default": "tasks", "description": "Queue to work on"},
          "filter": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Item IDs (id:...), numbers, ranges or tags"
          },
          "when": {"type": "string", "description": "Date to plan the next one, for repeating items"}
        },
        "additionalProperties": false
      },
      "exclusive": [],
      "confirms": true,
      "interactive": false
    },
    {
      "name": "view",
      "description": "List items in a queue",
      "inputs": {
        "type": "object",
        "properties": {
          "queue": {"type": "string", "default": "tasks", "description": "Queue to work on"},
          "filter": {
            "type": "array",
            "items": {"type": "string"},
            "description": "Item IDs (id:...), numbers, ranges or tags"
          },
          "state": {
            "type": "string",
            "enum": ["done", "todo", "plan", "multi"],
            "default": "todo",
            "description": "Collection to view"
          }
        },
        "additionalProperties": false
      },
      "exclusive": [],
      "confirms": false,
      "interactive": false
    },
    {
      "name": "edit",
      "description": "Edit items in an editor",
      "inputs": {
        "type": "object",
        "properties": {
          "queue": {"type": "string", "default": "tasks", "description": "Queue to work on"},
          "filter": {"type": "array", "items": {"type": "string"}}
        },
        "additionalProperties": false
      },
      "exclusive": [],
      "confirms": false,
      "interactive": true
    }
  ]
}
```

| Field | Meaning |
|---|---|
| `protocol` | The protocol's major version that the app speaks, an integer. Callers check it before anything else (see [Versioning](#versioning)). |
| `app` | The app's `name`, `version` and `description` (the description may be empty). |
| `options` | A JSON Schema of type `object` for the app-level options. A property `NAME` is given on the command line as `--NAME VALUE`; a `boolean` as `--NAME` alone, when true; an `array` as `--NAME VALUE` once per item. A server can offer them as its own launch options. |
| `commands` | The commands, each as below. |

Each command has:

| Field | Meaning |
|---|---|
| `name` | The name to give as `command` in `run`. |
| `description` | What the command does, for people and for other programs choosing a command. |
| `inputs` | A JSON Schema of type `object` for the command's inputs. Property names are the inputs' external names, the names used in `run`. Each property has a `type` and may have a `description`, `default` and `enum` (the choices). `required` lists the inputs that must be given. |
| `exclusive` | Groups of input names, each an array, of which at most one may be given in a request. For example `[["pop", "when"]]`. Often `[]`. |
| `confirms` | `true` if the command may ask for confirmation with a `confirm` issue. |
| `interactive` | `true` if the command needs a person at a terminal (an editor or a viewer, for example). `run` refuses it with error `-32004`. |

`inputs` and `options` are JSON Schema draft 2020-12. `describe` is computed when it's called, with the app's config loaded, so an app whose commands depend on its config can list them.

## `run`

`run` performs one command.

```json
{"jsonrpc": "2.0", "id": 2, "method": "run",
 "params": {"command": "add", "inputs": {"markup": "Phone mom"}}}
```

`params` ([run-params.json](protocol/v1/run-params.json)):

| Field | Meaning |
|---|---|
| `command` | The command's name, as listed by `describe`. Required. Aliases or abbreviations of the name aren't accepted. |
| `inputs` | An object of input values, keyed by the inputs' external names. Optional, default `{}`. |
| `confirm` | `true` confirms a command that asks for confirmation. Optional, default `false`. It has no effect on a command that doesn't ask. |
| `stream` | Text the command reads as its input, in place of the piped stdin it would read on the command line. Optional. |

`confirm` and `stream` sit outside `inputs`, so they can't clash with any command's input names. Any other field in `params` is an error `-32602`.

The app handles a `run` request in this order:

1. **Params**: a missing or unknown `command`, `inputs` that isn't an object, an input name the command doesn't have, or an unknown field in `params` is error `-32602` (Invalid params).
2. **Interactive commands** are refused with error `-32004`, whatever the inputs.
3. **Checking**: the app checks the inputs against the command's declared constraints (required inputs, types, choices and exclusive groups), then the command checks and completes them itself. This step has no lasting side effects. If it finds anything missing or wrong, or the command asks for confirmation and `confirm` isn't `true`, the command doesn't run, and the response is the `needs` outcome, or the `incomplete` error if the request selects by position (see [The position rule](#the-position-rule)).
4. **Running**: the command does its work, and the response is the `ok` outcome.

The command may cancel itself in step 3 or 4 (error `-32003`). An unexpected failure in step 3 or 4 is error `-32002`.

## Outcomes

The result of a successful `run` is an object whose `outcome` says which of the two it is.

### `ok`

The command ran ([outcome-ok.json](protocol/v1/outcome-ok.json)).

```json
{"outcome": "ok", "result": "", "status": "Phone mom", "messages": []}
```

| Field | Meaning |
|---|---|
| `result` | The command's result, as text (what it would print to stdout on the command line), or `null` if it has none. An empty string and `null` are both possible. |
| `status` | The command's short status line, or `null`. |
| `messages` | Messages for a person that the command sent while it ran, in order. Each is a string. |

### `needs`

The command didn't run and nothing changed ([outcome-needs.json](protocol/v1/outcome-needs.json)). The caller can resubmit the same request with more or different inputs, or with `confirm: true`. Resubmitting is always safe.

```json
{"outcome": "needs", "issues": [
  {"input": "markup", "problem": "missing", "message": "Item"}
], "messages": []}
```

`issues` lists every issue found, at least one, together, so that a form can show them at once. `messages` is as in `ok`.

Each issue ([issue.json](protocol/v1/issue.json)) has:

| Field | Meaning |
|---|---|
| `input` | The input's external name, or `null` for a confirmation. |
| `problem` | `missing` (a required input wasn't given), `invalid` (an input's value isn't acceptable) or `confirm` (the command asks for confirmation). |
| `message` | Text for a person: the short label to ask for the input with, the validation error, or the confirmation question. |
| `choices` | Optional. The values the input accepts, of the input's type. |
| `default` | Optional. A suggested value for the input. |
| `preview` | Optional, for a confirmation. Text that shows what would happen, such as the items that would be changed. |

A caller answers `missing` and `invalid` issues by giving the input in `inputs`, and a `confirm` issue by setting `confirm` to `true`, after showing the `message` and `preview` to whoever decides, if anyone.

## Errors

Errors use JSON-RPC's error object ([error.json](protocol/v1/error.json)): `code`, `message` (text for a person) and, for some codes, `data`. The standard codes keep their JSON-RPC meaning:

| Code | Name | When |
|---|---|---|
| `-32700` | Parse error | The line isn't valid JSON. `id` is `null`. |
| `-32600` | Invalid Request | The line is JSON but not a valid request: not an object, a batch, a missing or wrong `jsonrpc`, a `method` that isn't a string, or an `id` that's `null` or not a string or number. `id` is `null` unless the request's `id` could be read. |
| `-32601` | Method not found | `method` isn't `describe` or `run`. |
| `-32602` | Invalid params | `params` is wrong: for `run`, see step 1 above. For `describe`, any params other than `{}`. |

The protocol adds four codes for `run`:

| Code | Name | Meaning | `data` |
|---|---|---|---|
| `-32001` | `incomplete` | The command needs more, but the request selects by position ([The position rule](#the-position-rule)). The `message` says how to select stably. | Required ([error-incomplete.json](protocol/v1/error-incomplete.json)): `issues`, as in `needs`, and optional `messages`. |
| `-32002` | `failed` | The command failed with an unexpected error. | Required ([error-failed.json](protocol/v1/error-failed.json)): `phase` (`prepare` if it failed while checking, step 3, `execute` if while running, step 4), `type` (the kind of failure, such as an exception's class name, for people and logs) and `messages` (what the command sent before it failed). |
| `-32003` | `cancelled` | The command cancelled itself. The `message` says why. | Optional ([error-cancelled.json](protocol/v1/error-cancelled.json)): `messages`. |
| `-32004` | `interactive` | The command needs a person at a terminal, and can't run here. | Optional ([error-interactive.json](protocol/v1/error-interactive.json)): `messages`. |

What a caller may do after each response to `run`:

| Response | Did anything happen? | Safe to resubmit as is? |
|---|---|---|
| `ok` | Yes, the command ran. | Only if running the command again is what's wanted. |
| `needs` | No. | Yes, with more or different inputs, or `confirm: true`. |
| `-32001` `incomplete` | No. | No. Resubmit with stable references instead of positions. |
| `-32002` `failed`, `phase` `prepare` | No. | Yes, though it will probably fail again. |
| `-32002` `failed`, `phase` `execute` | Some work may have been done. | Not without checking what was done. |
| `-32003` `cancelled` | No. | Yes, though it will probably be cancelled again. |
| `-32004` `interactive` | No. | No. The command can't run in protocol mode. |
| `-32600`, `-32601`, `-32602` | No. | No. The request has to be fixed. |

Error examples:

```json
→ {"jsonrpc":"2.0","id":10,"method":"run","params":{"command":"frobnicate"}}
← {"jsonrpc":"2.0","id":10,"error":{"code":-32602,"message":"Unknown command: frobnicate"}}
→ {"jsonrpc":"2.0","id":11,"method":"list"}
← {"jsonrpc":"2.0","id":11,"error":{"code":-32601,"message":"Unknown method: list"}}
→ {"jsonrpc":"2.0","id":12,"method":"run","params":{"command":"edit"}}
← {"jsonrpc":"2.0","id":12,"error":{"code":-32004,"message":"edit needs a person at a terminal"}}
→ {"jsonrpc":"2.0","id":13,"method":"run","params":{"command":"add","inputs":{"markup":"Call the bank"}}}
← {"jsonrpc":"2.0","id":13,"error":{"code":-32002,"message":"Permission denied: '/home/sam/work/.busy/tasks.psv'","data":{"phase":"execute","type":"PermissionError","messages":[]}}}
→ {"jsonrpc":"2.0","id":14,"method":"run","params":{"command":"done","inputs":{"filter":["id:A009ZZ"]}}}
← {"jsonrpc":"2.0","id":14,"error":{"code":-32003,"message":"No items selected"}}
→ {"jsonrpc":"2.0","id":15,"method":"describe"
← {"jsonrpc":"2.0","id":null,"error":{"code":-32700,"message":"Parse error"}}
```

## The position rule

Some commands select things by **position**: by their number in a list (`done 3`), or by a default such as "the top item" when nothing is selected. Positions can change between one request and the next, if anything else changes the data. A caller that got `needs` for "done 3" and resubmitted with `confirm: true` could then complete a different item.

So **a request that selects by position never gets `needs`.** If the command would answer `needs`, it answers error `-32001` (`incomplete`) instead. Its `data.issues` are the issues it would have returned, and its `message` says how to select the same things stably, for example by naming their IDs. Nothing happened.

What this means for a caller:

- After `incomplete`, resubmit with stable references (such as IDs) in place of positions, adding what the issues ask for. Don't resubmit the positional request with the missing inputs or `confirm: true` added.
- A positional request that gives every input, and `confirm: true` if the command confirms, can't need anything, so it runs at once, against whatever is at that position when it runs.
- `describe` doesn't say which commands or inputs select by position. A caller learns it from `incomplete`.

## Start-up failures

If the app can't start, for example because its config file can't be read, it writes a message to stderr and exits with status 1 **before reading any request**, writing nothing to stdout.

Once it has started, the app answers every request with a response, including failures (`-32002`), until EOF. A failure while loading config for a request (config is re-read for each request) is a `-32002` error with `phase` `prepare`.

## Versioning

The protocol has its own major version, separate from the versions of WizLib and of any app. This page is version 1.

- `describe` reports the version as `protocol`, an integer. A caller calls `describe` and checks `protocol` before relying on anything else. The `describe` request, and the `protocol` field of its result, keep their form in every version, so that any caller can find out what an app speaks.
- A change that an existing caller can ignore keeps the version: a new optional field in a result, an issue or error data, or a new field in a command's description. Callers ignore fields they don't know.
- Anything else bumps the version: a new required field, a new outcome, a new error code, a new kind of `problem`, or a changed meaning.
- A WizLib release states which protocol versions it speaks. A caller states which versions it accepts.

## Worked example: Busy

Busy, a task manager, started with `busy --config ~/work/.busy.yml`. Busy selects items by number, or the top item when no filter is given, and also by ID with the filter `id:A003KP`.

**Add, with the item missing, then given:**

```json
→ {"jsonrpc":"2.0","id":1,"method":"run","params":{"command":"add","inputs":{}}}
← {"jsonrpc":"2.0","id":1,"result":{"outcome":"needs","issues":[{"input":"markup","problem":"missing","message":"Item"}],"messages":[]}}
→ {"jsonrpc":"2.0","id":2,"method":"run","params":{"command":"add","inputs":{"markup":"Phone mom"}}}
← {"jsonrpc":"2.0","id":2,"result":{"outcome":"ok","result":null,"status":"Phone mom","messages":[]}}
```

**An invalid choice** (`state` has the choices `done`, `todo`, `plan` and `multi`):

```json
→ {"jsonrpc":"2.0","id":3,"method":"run","params":{"command":"view","inputs":{"state":"later"}}}
← {"jsonrpc":"2.0","id":3,"result":{"outcome":"needs","issues":[{"input":"state","problem":"invalid","message":"'later' is not one of done, todo, plan, multi","choices":["done","todo","plan","multi"]}],"messages":[]}}
```

**Done by position** (no filter means the top item), so `incomplete` instead of `needs`:

```json
→ {"jsonrpc":"2.0","id":4,"method":"run","params":{"command":"done"}}
← {"jsonrpc":"2.0","id":4,"error":{"code":-32001,"message":"Selected by position; resubmit with filter [\"id:A003KP\"] to confirm","data":{"issues":[{"input":null,"problem":"confirm","message":"Done 1 item?","preview":"Phone mom"}]}}}
```

**Done by ID**, confirmed on resubmission. The status shows the new top item:

```json
→ {"jsonrpc":"2.0","id":5,"method":"run","params":{"command":"done","inputs":{"filter":["id:A003KP"]}}}
← {"jsonrpc":"2.0","id":5,"result":{"outcome":"needs","issues":[{"input":null,"problem":"confirm","message":"Done 1 item?","preview":"Phone mom"}],"messages":[]}}
→ {"jsonrpc":"2.0","id":6,"method":"run","params":{"command":"done","inputs":{"filter":["id:A003KP"]},"confirm":true}}
← {"jsonrpc":"2.0","id":6,"result":{"outcome":"ok","result":null,"status":"Review PR","messages":[]}}
```
