# Protocol mode: the app protocol, version 1 (docs/protocol.md), as the app's
# side of it. An app started with no command (app-level options at most)
# reads JSON-RPC 2.0 requests from stdin, one per line, and writes one
# response per request, one per line, to stdout, until EOF.
#
#     busy --config ~/work/.busy.yml
#     → {"jsonrpc":"2.0","id":1,"method":"describe"}
#     ← {"jsonrpc":"2.0","id":1,"result":{"protocol":1,...}}
#
# main() is the entry point of a real process (cli.start() calls it): it
# keeps private copies of fd 0 and fd 1 for the protocol, points fd 0 at the
# null device and fd 1 at stderr, so that a command's print() or a
# subprocess can't corrupt the responses or swallow requests, and then calls
# serve(). serve() is the loop itself, on any pair of streams; the test
# helper WizLibTestCase.protocol() calls it in-process.
#
# Each request gets a new app instance from the session's parsed options, so
# no state carries over between requests and config is re-read for each.

import importlib.metadata
import json
import math
import os
import sys
from pathlib import Path

from wizlib.config_handler import ConfigHandler
from wizlib.inputs import exclusive
from wizlib.inputs import input_schema
from wizlib.inputs import inputs
from wizlib.outcome import Failed
from wizlib.outcome import Interactive
from wizlib.outcome import InvalidParams
from wizlib.outcome import PerformError
from wizlib.stream_handler import StreamHandler

# The protocol's major version that this module speaks
VERSION = 1

PARSE_ERROR = -32700
INVALID_REQUEST = -32600
METHOD_NOT_FOUND = -32601
INVALID_PARAMS = -32602

RUN_PARAMS = ('command', 'inputs', 'confirm', 'stream')


def main(app_cls, vals):
    """Protocol mode in this process, with the parsed app-level options in
    vals; called by cli.start() when no command is given. Swaps the streams
    (see private_streams()), writes a hint to stderr if stdin is a terminal,
    and serves requests until EOF. Returns the exit status: 0 at EOF, or 1
    if the app can't start."""
    hint = os.isatty(0)
    stdin, stdout = private_streams()
    try:
        return serve(app_cls, vals, stdin, stdout, hint=hint)
    finally:
        stdout.close()
        stdin.close()


def private_streams():  # pragma: nocover (test_protocol's subprocess test)
    """Keep private copies of fd 0 and fd 1 for the protocol, then point fd 0
    at the null device and fd 1 at stderr, and make sys.stdout line
    buffered (it now writes to stderr). Returns (stdin, stdout) for the
    protocol: binary stdin, and text stdout in UTF-8."""
    sys.stdout.flush()
    in_fd = os.dup(0)
    out_fd = os.dup(1)
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.close(null)
    os.dup2(2, 1)
    try:
        sys.stdout.reconfigure(line_buffering=True)
    except AttributeError:
        pass
    stdin = os.fdopen(in_fd, 'rb')
    stdout = os.fdopen(out_fd, 'w', encoding='utf-8', newline='\n')
    return stdin, stdout


def serve(app_cls, vals=None, stdin=None, stdout=None, stderr=None,
          hint=False):
    """Serve protocol requests from stdin (lines, as text or bytes) to
    stdout until EOF, and return 0. Before reading anything, check that the
    app starts (an app instance is built from vals, with its config
    loaded); if it doesn't, write a message to stderr and return 1. With
    hint, write a one-line hint to stderr once the app has started. The
    streams default to sys.stdin, sys.stdout and sys.stderr, without any
    swapping."""
    vals = dict(vals or {})
    stdin = sys.stdin if stdin is None else stdin
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    name = app_cls.name or app_cls.__name__
    try:
        new_app(app_cls, vals)
    except Exception as error:
        stderr.write(f"{name}: can't start: {error_text(error)}\n")
        stderr.flush()
        return 1
    if hint:
        stderr.write(f'{name}: reading protocol requests from stdin; ' +
                     f'see "{name} --help" for commands\n')
        stderr.flush()
    for line in stdin:
        message = handle_line(app_cls, vals, line)
        if message is not None:
            stdout.write(encode(message) + '\n')
            stdout.flush()
    return 0


def encode(message):
    """One response as one line of strict JSON (no NaN or Infinity) that
    encodes as UTF-8. Text is written as is, unless it has a lone surrogate
    (from an escape such as \\ud800 in a request), and then it's escaped. If
    the response can't be encoded at all, it becomes a failed error with
    the same id, so the session carries on."""
    try:
        text = json.dumps(message, ensure_ascii=False, allow_nan=False,
                          default=str)
        text.encode('utf-8')
        return text
    except UnicodeEncodeError:
        return json.dumps(message, allow_nan=False, default=str)
    except Exception as error:
        return json.dumps(response(message.get('id'),
                                   error=failed(error, 'execute')))


def failed(error, phase):
    """An unexpected exception as the error object of a failed error"""
    return Failed(str(error), phase, type(error).__name__).as_dict()


def error_text(error):
    text = str(error)
    return f"{type(error).__name__}{': ' if text else ''}{text}"


def new_app(app_cls, vals):
    """A new app instance for one request, from the session's parsed
    options. Its StreamHandler never reads stdin: its text is the --stream
    file's, if one was given, or else empty (a request's stream replaces it
    in perform()). Its config is loaded now, so that a config that can't be
    read fails here, before any command runs."""
    vals = dict(vals)
    for hcls in app_cls.handlers:
        if issubclass(hcls, StreamHandler):
            file = vals.get(hcls.name)
            if not isinstance(file, StreamHandler):
                text = Path(file).read_text() if file else ''
                vals[hcls.name] = hcls.from_text(text)
    app = app_cls(**vals)
    for hcls in app_cls.handlers:
        handler = getattr(app, hcls.name, None)
        if isinstance(handler, ConfigHandler):
            handler.data
    return app


def response(id, result=None, error=None):
    message = {'jsonrpc': '2.0', 'id': id}
    if error is not None:
        message['error'] = error
    else:
        message['result'] = result
    return message


def error(id, code, message):
    return response(id, error={'code': code, 'message': message})


def valid_id(value):
    """A request id: a string or a number, never null or a boolean, and
    never a number too large to write back (such as 1e999)"""
    if isinstance(value, float):
        return math.isfinite(value)
    return isinstance(value, (str, int)) and not isinstance(value, bool)


def reject_constant(name):
    """NaN, Infinity and -Infinity aren't JSON"""
    raise ValueError(f"Not JSON: {name}")


def handle_line(app_cls, vals, line):
    """The response to one line, as a dict, or None for a blank line or a
    notification"""
    if isinstance(line, bytes):
        try:
            line = line.decode('utf-8')
        except UnicodeDecodeError:
            return error(None, PARSE_ERROR, 'Parse error')
    if not line.strip():
        return None
    try:
        message = json.loads(line, parse_constant=reject_constant)
    except (ValueError, RecursionError):
        return error(None, PARSE_ERROR, 'Parse error')
    if isinstance(message, list):
        return error(None, INVALID_REQUEST, 'Batches are not supported')
    if not isinstance(message, dict):
        return error(None, INVALID_REQUEST,
                     'Invalid Request: not a request object')
    id = message['id'] if valid_id(message.get('id')) else None
    if message.get('jsonrpc') != '2.0':
        return error(id, INVALID_REQUEST,
                     'Invalid Request: jsonrpc must be "2.0"')
    method = message.get('method')
    if not isinstance(method, str):
        return error(id, INVALID_REQUEST,
                     'Invalid Request: method must be a string')
    if 'id' not in message:
        return None  # A notification
    if id is None:
        return error(None, INVALID_REQUEST,
                     'Invalid Request: id must be a string or a number')
    if method not in METHODS:
        return error(id, METHOD_NOT_FOUND, f"Unknown method: {method}")
    try:
        return response(id, METHODS[method](app_cls, vals, message))
    except PerformError as outcome:
        return response(id, error=outcome.as_dict())
    except Exception as unexpected:
        # A safety net, so that every request gets a response
        return response(id, error=failed(unexpected, 'execute'))


def describe(app_cls, vals, message):
    """The result of describe: the protocol version, the app, its options
    and its commands, computed with the app's config loaded. A failure
    (such as config that can't be read) is a failed error, phase
    prepare."""
    if message.get('params', {}) != {}:
        raise InvalidParams('describe takes no params')
    try:
        app = new_app(app_cls, vals)
        return {
            'protocol': VERSION,
            'app': {
                'name': app_cls.name,
                'version': app_version(app_cls),
                'description': app_description(app_cls),
            },
            'options': options_schema(app_cls),
            'commands': [command_description(c, app) for c in
                         app_cls.base.family_members('name')],
        }
    except Exception as error:
        raise Failed(str(error), 'prepare', type(error).__name__) \
            from error


def app_version(app_cls):
    """The app's version attribute, or else the version of the installed
    distribution that provides the app's top-level package, or ''"""
    if app_cls.version:
        return str(app_cls.version)
    package = app_cls.__module__.split('.')[0]
    try:
        names = importlib.metadata.packages_distributions().get(package)
        return importlib.metadata.version(names[0]) if names else ''
    except Exception:  # pragma: nocover
        return ''


def app_description(app_cls):
    """The app's description attribute, or else its own docstring, or
    ''"""
    from wizlib.cli import description
    return app_cls.description or description(app_cls) or ''


def options_schema(app_cls):
    """A JSON Schema object for the app-level options: the inputs that the
    handlers declare"""
    properties = {}
    required = []
    for hcls in app_cls.handlers:
        schema = input_schema(hcls)
        properties.update(schema['properties'])
        required += [r for r in schema['required'] if r not in required]
    result = {'type': 'object', 'properties': properties}
    if required:
        result['required'] = required
    result['additionalProperties'] = False
    return result


def command_description(ccls, app):
    """One command, as listed by describe"""
    from wizlib.cli import description
    return {
        'name': ccls.name,
        'description': description(ccls) or '',
        'inputs': input_schema(ccls, app),
        'exclusive': exclusive(ccls),
        'confirms': bool(ccls.confirms),
        'interactive': bool(ccls.interactive),
    }


def run(app_cls, vals, message):
    """The result of run: perform one command, on a new app instance, and
    return the ok or needs outcome. Errors are raised as PerformError (see
    wizlib/outcome.py); any other exception from perform() is a failed
    error, phase execute."""
    if 'params' not in message:
        raise InvalidParams('run needs params, with a command')
    params = message['params']
    if not isinstance(params, dict):
        raise InvalidParams('Params must be an object')
    unknown = [k for k in params if k not in RUN_PARAMS]
    if unknown:
        raise InvalidParams(f"Unknown field in params: {', '.join(unknown)}")
    if 'command' not in params:
        raise InvalidParams('Missing command')
    command = params['command']
    if not isinstance(command, str):
        raise InvalidParams('Command must be a string')
    values = params.get('inputs', {})
    if not isinstance(values, dict):
        raise InvalidParams('Inputs must be an object')
    confirm = params.get('confirm', False)
    if not isinstance(confirm, bool):
        raise InvalidParams('Confirm must be true or false')
    stream = params.get('stream')
    if stream is not None and not isinstance(stream, str):
        raise InvalidParams('Stream must be a string')
    # The checks that need no app come first, so that their errors don't
    # depend on whether the app starts
    ccls = app_cls.base.family_member('name', command)
    if not ccls:
        raise InvalidParams(f"Unknown command: {command}")
    names = {i.name for i in inputs(ccls).values()}
    unknown = [n for n in values if n not in names]
    if unknown:
        raise InvalidParams(
            f"Unknown input for {command}: {', '.join(unknown)}")
    if ccls.interactive:
        raise Interactive(f"{command} needs a person at a terminal")
    try:
        app = new_app(app_cls, vals)
    except Exception as error:
        raise Failed(str(error), 'prepare', type(error).__name__) \
            from error
    try:
        outcome = app.perform(command, values, confirm=confirm,
                              stream=stream)
    except PerformError:
        raise
    except (Exception, SystemExit) as error:
        raise Failed(str(error), 'execute', type(error).__name__) \
            from error
    return outcome.as_dict()


METHODS = {
    'describe': describe,
    'run': run,
}
