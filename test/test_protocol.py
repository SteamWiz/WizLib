# Protocol mode (wizlib/protocol.py, docs/protocol.md): sessions run
# in-process with WizLibTestCase.protocol(), every response checked against
# the specification's JSON Schemas, and one session in a subprocess.

from io import BytesIO, StringIO, TextIOWrapper
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
from unittest.mock import Mock, patch

from test.dummy import DummyApp
from test.test_protocol_spec import validator
from wizlib import protocol
from wizlib.test_case import WizLibTestCase

ROOT = Path(__file__).parent.parent


def request(id, method, params=None):
    message = {'jsonrpc': '2.0', 'id': id, 'method': method}
    if params is not None:
        message['params'] = params
    return message


def run(id, command, inputs=None, **fields):
    params = {'command': command, **fields}
    if inputs is not None:
        params['inputs'] = inputs
    return request(id, 'run', params)


def strict(line):
    """Parse one line of output as strict JSON: no NaN or Infinity"""
    def reject(name):
        raise ValueError(f"Not JSON: {name}")
    return json.loads(line, parse_constant=reject)


def failing_new_app():
    """protocol.new_app(), but failing after the start-up check"""
    real = protocol.new_app
    calls = []

    def new_app(app_cls, vals):
        calls.append(1)
        if len(calls) > 1:
            raise PermissionError('Denied')
        return real(app_cls, vals)
    return new_app


class ProtocolTestCase(WizLibTestCase):

    def setUp(self):
        super().setUp()
        self.err = self.patcherr()
        self.err.start()

    def tearDown(self):
        self.err.stop()
        super().tearDown()

    def assertValid(self, name, instance):
        errors = list(validator(name).iter_errors(instance))
        self.assertFalse(errors, '\n'.join(
            f'{name}: {e.message} at {list(e.absolute_path)}'
            for e in errors))

    def check(self, requests, responses):
        """Every response validates, and so does its result, by the method
        of the request with the same id"""
        methods = {r['id']: r.get('method') for r in requests
                   if isinstance(r, dict) and 'id' in r and
                   isinstance(r['id'], (str, int))}
        for response in responses:
            self.assertValid('response.json', response)
            if 'result' in response:
                result = response['result']
                if methods.get(response['id']) == 'describe':
                    self.assertValid('describe-result.json', result)
                else:
                    self.assertValid(
                        f"outcome-{result['outcome']}.json", result)

    def session(self, *requests, options=None):
        responses = self.protocol(DummyApp, *requests, options=options)
        self.check(requests, responses)
        return responses

    def one(self, request, options=None):
        responses = self.session(request, options=options)
        self.assertEqual(1, len(responses))
        return responses[0]

    def error(self, request, code, options=None):
        response = self.one(request, options=options)
        self.assertNotIn('result', response)
        self.assertEqual(code, response['error']['code'])
        return response


class TestFraming(ProtocolTestCase):

    def test_responses_in_order(self):
        responses = self.session(
            run(1, 'sing', {'song': 'one'}),
            run(2, 'sing', {'song': 'two'}),
            request(3, 'describe'))
        self.assertEqual([1, 2, 3], [r['id'] for r in responses])
        self.assertEqual('Singing one', responses[0]['result']['result'])
        self.assertEqual('Singing two', responses[1]['result']['result'])
        self.assertEqual(1, responses[2]['result']['protocol'])

    def test_blank_lines_skipped(self):
        responses = self.session(
            '', '   ', run(1, 'sing'), '\t', run(2, 'sing'), '')
        self.assertEqual([1, 2], [r['id'] for r in responses])

    def test_ids(self):
        responses = self.session(
            run('a-1', 'sing'), run(7, 'sing'), run(2.5, 'sing'),
            run(0, 'sing'), run('', 'sing'))
        self.assertEqual(['a-1', 7, 2.5, 0, ''],
                         [r['id'] for r in responses])

    def test_response_members(self):
        response = self.one(run(1, 'sing'))
        self.assertEqual(['jsonrpc', 'id', 'result'], list(response))
        self.assertEqual('2.0', response['jsonrpc'])
        response = self.one(run(1, 'frobnicate'))
        self.assertEqual(['jsonrpc', 'id', 'error'], list(response))

    def test_one_line_per_response(self):
        stdout = StringIO()
        stdin = StringIO(json.dumps(run(1, 'sing', {'song': 'a\nb é'})) +
                         '\n' + json.dumps(request(2, 'describe')) + '\n')
        status = protocol.serve(DummyApp, {}, stdin, stdout, StringIO())
        self.assertEqual(0, status)
        text = stdout.getvalue()
        lines = text.split('\n')
        self.assertEqual(3, len(lines))
        self.assertEqual('', lines[2])
        self.assertIn('Singing a\\nb é', lines[0])
        self.assertEqual('Singing a\nb é',
                         json.loads(lines[0])['result']['result'])

    def test_bytes_lines(self):
        stdin = BytesIO(json.dumps(run(1, 'sing', {'song': 'é'}))
                        .encode('utf-8') + b'\n\xff\xfe\n\n')
        stdout = StringIO()
        protocol.serve(DummyApp, {}, stdin, stdout, StringIO())
        responses = [json.loads(x) for x in stdout.getvalue().splitlines()]
        self.check([run(1, 'sing')], responses)
        self.assertEqual('Singing é', responses[0]['result']['result'])
        self.assertEqual(-32700, responses[1]['error']['code'])
        self.assertEqual(2, len(responses))

    def test_eof_returns_0(self):
        status = protocol.serve(DummyApp, {}, StringIO(''), StringIO(),
                                StringIO())
        self.assertEqual(0, status)

    def test_crlf(self):
        responses = self.session(json.dumps(run(1, 'sing')) + '\r')
        self.assertEqual(1, responses[0]['id'])


class TestInvalidRequests(ProtocolTestCase):

    def test_parse_error(self):
        response = self.error(
            '{"jsonrpc":"2.0","id":15,"method":"describe"', -32700)
        self.assertIsNone(response['id'])
        self.assertEqual('Parse error', response['error']['message'])

    def test_parse_error_then_carries_on(self):
        responses = self.session('nonsense', run(2, 'sing'))
        self.assertEqual([None, 2], [r['id'] for r in responses])

    def test_batch(self):
        response = self.error([request(7, 'describe')], -32600)
        self.assertIsNone(response['id'])
        self.assertEqual('Batches are not supported',
                         response['error']['message'])

    def test_empty_batch(self):
        self.assertIsNone(self.error([], -32600)['id'])

    def test_not_an_object(self):
        for line in ('1', '"describe"', 'null', 'true'):
            with self.subTest(line=line):
                self.assertIsNone(self.error(line, -32600)['id'])

    def test_bad_jsonrpc(self):
        response = self.error(
            {'jsonrpc': '1.0', 'id': 3, 'method': 'describe'}, -32600)
        self.assertEqual(3, response['id'])

    def test_missing_jsonrpc(self):
        response = self.error({'id': 'x', 'method': 'describe'}, -32600)
        self.assertEqual('x', response['id'])

    def test_method_not_a_string(self):
        response = self.error(
            {'jsonrpc': '2.0', 'id': 4, 'method': 5}, -32600)
        self.assertEqual(4, response['id'])
        response = self.error({'jsonrpc': '2.0', 'id': 4}, -32600)
        self.assertEqual(4, response['id'])

    def test_invalid_without_id_is_answered(self):
        # Not a valid request, so not a notification either
        response = self.error({'jsonrpc': '2.0', 'method': 1}, -32600)
        self.assertIsNone(response['id'])

    def test_null_id(self):
        response = self.error(
            {'jsonrpc': '2.0', 'id': None, 'method': 'describe'}, -32600)
        self.assertIsNone(response['id'])

    def test_bad_ids(self):
        for id in (True, False, [1], {'a': 1}):
            with self.subTest(id=id):
                response = self.error(
                    {'jsonrpc': '2.0', 'id': id, 'method': 'describe'},
                    -32600)
                self.assertIsNone(response['id'])

    def test_nested_too_deeply(self):
        responses = self.session('[' * 100000, '{"a":' * 100000,
                                 run(2, 'sing'))
        self.assertEqual([None, None, 2], [r['id'] for r in responses])
        self.assertEqual([-32700, -32700],
                         [r['error']['code'] for r in responses[:2]])

    def test_not_json_constants(self):
        for constant in ('NaN', 'Infinity', '-Infinity'):
            with self.subTest(constant=constant):
                response = self.error(
                    '{"jsonrpc":"2.0","id":%s,"method":"describe"}' %
                    constant, -32700)
                self.assertIsNone(response['id'])
        response = self.error(
            '{"jsonrpc":"2.0","id":1,"method":"run",' +
            '"params":{"command":"sing","inputs":{"song":NaN}}}', -32700)
        self.assertIsNone(response['id'])

    def test_id_too_large(self):
        # Valid JSON, but Python reads it as infinity, which can't be
        # written back
        response = self.error(
            '{"jsonrpc":"2.0","id":1e999,"method":"describe"}', -32600)
        self.assertIsNone(response['id'])

    def test_lone_surrogate(self):
        # An escaped lone surrogate can't be written as UTF-8, so it's
        # written escaped, on a stdout that only takes UTF-8
        lines = ['{"jsonrpc":"2.0","id":2,"method":"run",' +
                 '"params":{"command":"\\ud800"}}',
                 '{"jsonrpc":"2.0","id":"\\udc00","method":"describe",' +
                 '"params":{"x":1}}',
                 json.dumps(run(4, 'sing', {'song': 'é'}))]
        buffer = BytesIO()
        stdout = TextIOWrapper(buffer, encoding='utf-8', newline='\n')
        stdin = StringIO(''.join(line + '\n' for line in lines))
        status = protocol.serve(DummyApp, {}, stdin, stdout, StringIO())
        self.assertEqual(0, status)
        stdout.flush()
        output = buffer.getvalue().decode('utf-8').splitlines()
        responses = [strict(line) for line in output]
        self.check([], responses)
        self.assertEqual([2, '\udc00', 4], [r['id'] for r in responses])
        self.assertEqual('Unknown command: \ud800',
                         responses[0]['error']['message'])
        self.assertIn('\\ud800', output[0])
        self.assertEqual(-32602, responses[1]['error']['code'])
        self.assertIn('Singing é', output[2])

    def test_unencodable_response(self):
        # A safety net: a response that can't be written at all becomes a
        # failed error with the same id
        line = protocol.encode(protocol.response(3, {'x': float('nan')}))
        response = strict(line)
        self.assertEqual(3, response['id'])
        self.assertEqual(-32002, response['error']['code'])
        self.assertEqual('ValueError', response['error']['data']['type'])

    def test_unknown_method(self):
        response = self.error(request(11, 'list'), -32601)
        self.assertEqual(11, response['id'])
        self.assertEqual('Unknown method: list', response['error']['message'])


class TestNotifications(ProtocolTestCase):

    def test_ignored(self):
        with patch.object(DummyApp, 'perform') as perform:
            responses = self.session(
                {'jsonrpc': '2.0', 'method': 'describe'},
                {'jsonrpc': '2.0', 'method': 'run',
                 'params': {'command': 'error'}},
                {'jsonrpc': '2.0', 'method': 'frobnicate'})
        self.assertEqual([], responses)
        perform.assert_not_called()

    def test_between_requests(self):
        responses = self.session(
            run(1, 'sing'), {'jsonrpc': '2.0', 'method': 'describe'},
            run(2, 'sing'))
        self.assertEqual([1, 2], [r['id'] for r in responses])


class TestInvalidParams(ProtocolTestCase):

    def check_message(self, request, message):
        response = self.error(request, -32602)
        self.assertEqual(request['id'], response['id'])
        self.assertEqual(message, response['error']['message'])
        self.assertNotIn('data', response['error'])

    def test_unknown_command(self):
        self.check_message(run(10, 'frobnicate'),
                           'Unknown command: frobnicate')

    def test_alias_not_accepted(self):
        # Commands are named in full; there are no aliases in run
        self.check_message(run(1, 'sin'), 'Unknown command: sin')

    def test_unknown_input(self):
        self.check_message(run(1, 'sing', {'tune': 'x'}),
                           'Unknown input for sing: tune')

    def test_attribute_name_isnt_an_input_name(self):
        self.check_message(run(1, 'eat', {'fruit': 'apples', 'app': 1}),
                           'Unknown input for eat: app')

    def test_unknown_field(self):
        self.check_message(run(1, 'sing', yes=True),
                           'Unknown field in params: yes')

    def test_missing_params(self):
        self.check_message(request(1, 'run'),
                           'run needs params, with a command')

    def test_params_not_an_object(self):
        self.check_message(request(1, 'run', ['sing']),
                           'Params must be an object')

    def test_missing_command(self):
        self.check_message(request(1, 'run', {'inputs': {}}),
                           'Missing command')

    def test_command_not_a_string(self):
        self.check_message(request(1, 'run', {'command': 3}),
                           'Command must be a string')

    def test_inputs_not_an_object(self):
        for inputs in (['x'], 'x', None):
            with self.subTest(inputs=inputs):
                self.check_message(
                    request(1, 'run', {'command': 'sing',
                                       'inputs': inputs}),
                    'Inputs must be an object')

    def test_confirm_not_a_boolean(self):
        self.check_message(run(1, 'thank', confirm='yes'),
                           'Confirm must be true or false')

    def test_stream_not_a_string(self):
        self.check_message(run(1, 'dance', stream=['x']),
                           'Stream must be a string')

    def test_describe_with_params(self):
        for params in ({'x': 1}, [], None, 'all'):
            with self.subTest(params=params):
                self.check_message(
                    {'jsonrpc': '2.0', 'id': 1, 'method': 'describe',
                     'params': params}, 'describe takes no params')

    def test_describe_with_empty_params(self):
        response = self.one(request(1, 'describe', {}))
        self.assertEqual(1, response['result']['protocol'])

    def test_params_before_interactive(self):
        self.check_message(run(1, 'edit', {'file': 'x'}),
                           'Unknown input for edit: file')

    def test_params_before_start(self):
        # Even when the app can't be created for the request
        with patch.object(protocol, 'new_app', failing_new_app()):
            self.check_message(run(1, 'frobnicate'),
                               'Unknown command: frobnicate')


class TestOutcomes(ProtocolTestCase):

    def test_ok(self):
        result = self.one(run(2, 'paint', {'colour': 'red'},
                              confirm=True))['result']
        self.assertEqual({'outcome': 'ok', 'result': 'The wall is red',
                          'status': 'Painted',
                          'messages': ['Painting red']}, result)

    def test_ok_without_result(self):
        result = self.one(run(1, 'dance', {'style': 'tango'}))['result']
        self.assertEqual({'outcome': 'ok', 'result': None, 'status': None,
                          'messages': ['Dancing tango']}, result)

    def test_ok_number_result_is_text(self):
        result = self.one(run(1, 'math', {'value': 5}))['result']
        self.assertEqual('3.0', result['result'])

    def test_needs_missing(self):
        result = self.one(run(1, 'talk', {}))['result']
        self.assertEqual({'outcome': 'needs', 'issues': [
            {'input': 'topic', 'problem': 'missing', 'message': 'Topic'}],
            'messages': []}, result)

    def test_needs_without_inputs(self):
        result = self.one(run(1, 'talk'))['result']
        self.assertEqual('needs', result['outcome'])

    def test_needs_invalid_choice(self):
        result = self.one(run(3, 'eat', {'fruit': 'kiwis'}))['result']
        issue = result['issues'][0]
        self.assertEqual('invalid', issue['problem'])
        self.assertEqual('fruit', issue['input'])
        self.assertIn('bananas', issue['choices'])

    def test_needs_invalid_type(self):
        result = self.one(run(1, 'paint', {'colour': 'red',
                                           'coats': 'two'}))['result']
        self.assertEqual('needs', result['outcome'])
        self.assertEqual('coats', result['issues'][0]['input'])

    def test_needs_exclusive(self):
        result = self.one(run(1, 'paint', {
            'colour': 'red', 'gloss': True, 'matte': True}))['result']
        self.assertEqual([{'input': 'matte', 'problem': 'invalid',
                           'message': "matte can't be given with gloss"}],
                         result['issues'])

    def test_needs_confirm_then_confirmed(self):
        responses = self.session(
            run(5, 'pick', {'fruit': 'cherries'}),
            run(6, 'pick', {'fruit': 'cherries'}, confirm=True))
        needs, ok = (r['result'] for r in responses)
        self.assertEqual([{'input': None, 'problem': 'confirm',
                           'message': 'Take the cherries?',
                           'preview': 'cherries'}], needs['issues'])
        self.assertEqual('Yummy cherries', ok['result'])
        self.assertEqual('Took cherries', ok['status'])

    def test_confirm_false(self):
        result = self.one(run(1, 'thank', confirm=False))['result']
        self.assertEqual('confirm', result['issues'][0]['problem'])

    def test_confirm_no_effect_on_command_that_doesnt_ask(self):
        result = self.one(run(1, 'sing', confirm=True))['result']
        self.assertEqual('Singing yum', result['result'])


class TestErrors(ProtocolTestCase):

    def test_incomplete(self):
        response = self.error(run(4, 'pick'), -32001)
        error = response['error']
        self.assertEqual("Selected by position; resubmit with fruit " +
                         "'apples'", error['message'])
        self.assertEqual('confirm', error['data']['issues'][0]['problem'])
        self.assertEqual([], error['data']['messages'])

    def test_positional_request_with_everything_runs(self):
        result = self.one(run(1, 'pick', {'fruit': '2'},
                              confirm=True))['result']
        self.assertEqual('Yummy bananas', result['result'])

    def test_failed_execute(self):
        error = self.error(run(13, 'error'), -32002)['error']
        self.assertEqual('division by zero', error['message'])
        self.assertEqual({'phase': 'execute', 'type': 'ZeroDivisionError',
                          'messages': ['About to divide']}, error['data'])

    def test_failed_prepare_when_app_fails(self):
        with patch.object(protocol, 'new_app', failing_new_app()):
            response = self.error(run(1, 'sing'), -32002)
        self.assertEqual({'code': -32002, 'message': 'Denied', 'data': {
            'phase': 'prepare', 'type': 'PermissionError',
            'messages': []}}, response['error'])

    def test_failed_from_system_exit(self):
        with patch('test.dummy.command.sing_command.SingCommand.execute',
                   side_effect=SystemExit(3)):
            error = self.error(run(1, 'sing'), -32002)['error']
        self.assertEqual('execute', error['data']['phase'])
        self.assertEqual('SystemExit', error['data']['type'])

    def test_failed_from_system_exit_in_prepare(self):
        with patch('test.dummy.command.paint_command.PaintCommand.prepare',
                   side_effect=SystemExit(3)):
            error = self.error(run(1, 'paint', {'colour': 'red'}),
                               -32002)['error']
        self.assertEqual({'phase': 'prepare', 'type': 'SystemExit',
                          'messages': []}, error['data'])

    def test_failed_from_system_exit_in_cleanup(self):
        with patch.object(DummyApp, 'cleanup', side_effect=SystemExit(3)):
            error = self.error(run(1, 'sing'), -32002)['error']
        self.assertEqual('execute', error['data']['phase'])
        self.assertEqual('SystemExit', error['data']['type'])

    def test_unexpected_error_is_answered(self):
        # A safety net: an exception that escapes a method still gets a
        # response, with the request's id, and the session carries on
        with patch.dict(protocol.METHODS,
                        {'run': Mock(side_effect=RuntimeError('Oops'))}):
            responses = self.session(run(5, 'sing'), request(6, 'describe'))
        self.assertEqual({'code': -32002, 'message': 'Oops', 'data': {
            'phase': 'execute', 'type': 'RuntimeError', 'messages': []}},
            responses[0]['error'])
        self.assertEqual(5, responses[0]['id'])
        self.assertEqual(1, responses[1]['result']['protocol'])

    def test_failed_in_cleanup(self):
        with patch.object(DummyApp, 'cleanup',
                          side_effect=RuntimeError('Locked')):
            error = self.error(run(1, 'sing'), -32002)['error']
        self.assertEqual({'phase': 'execute', 'type': 'RuntimeError',
                          'messages': []}, error['data'])

    def test_cancelled(self):
        response = self.error(run(14, 'eat', {'fruit': 'nothing'}), -32003)
        self.assertEqual('Sad', response['error']['message'])

    def test_cancelled_app(self):
        response = self.error(run(14, 'eat', {'fruit': 'everything'}),
                              -32003)
        self.assertEqual('Disappointed', response['error']['message'])

    def test_interactive(self):
        response = self.error(run(12, 'edit'), -32004)
        self.assertEqual('edit needs a person at a terminal',
                         response['error']['message'])

    def test_session_carries_on_after_errors(self):
        responses = self.session(
            run(1, 'error'), run(2, 'edit'), run(3, 'sing'))
        self.assertEqual('Singing yum', responses[2]['result']['result'])


class TestDescribe(ProtocolTestCase):

    def describe(self, options=None):
        return self.one(request(1, 'describe'), options=options)['result']

    def command(self, result, name):
        return next(c for c in result['commands'] if c['name'] == name)

    def test_app(self):
        result = self.describe()
        self.assertEqual(1, result['protocol'])
        self.assertEqual('dummy', result['app']['name'])
        self.assertEqual('A dummy app, for testing WizLib',
                         result['app']['description'])
        self.assertIsInstance(result['app']['version'], str)

    def test_options(self):
        options = self.describe()['options']
        self.assertEqual('object', options['type'])
        self.assertFalse(options['additionalProperties'])
        self.assertEqual(['stream', 'config', 'ui'],
                         list(options['properties']))
        self.assertEqual({'type': 'string',
                          'description': 'Path to a YAML config file'},
                         options['properties']['config'])
        self.assertEqual('shell', options['properties']['ui']['default'])
        self.assertNotIn('required', options)

    def test_required_option(self):
        from wizlib.handler import Handler
        from wizlib.inputs import Input

        class TokenHandler(Handler):
            name = 'token'
            token: str = Input(required=True, help='API token')

        class TokenApp(DummyApp):
            handlers = DummyApp.handlers + [TokenHandler]
        options = protocol.options_schema(TokenApp)
        self.assertEqual(['token'], options['required'])
        self.assertValid('describe-result.json', {
            'protocol': 1, 'app': {'name': 'x', 'version': '',
                                   'description': ''},
            'options': options, 'commands': []})

    def test_commands(self):
        result = self.describe()
        names = [c['name'] for c in result['commands']]
        self.assertEqual(sorted(names), sorted(set(names)))
        for name in ('sing', 'paint', 'edit', 'pick', 'talk', 'shout'):
            self.assertIn(name, names)

    def test_command(self):
        paint = self.command(self.describe(), 'paint')
        self.assertEqual('Paint the wall a colour, after confirming',
                         paint['description'])
        self.assertEqual(['colour'], paint['inputs']['required'])
        self.assertEqual(['red', 'green', 'blue'],
                         paint['inputs']['properties']['colour']['enum'])
        self.assertEqual([['gloss', 'matte']], paint['exclusive'])
        self.assertTrue(paint['confirms'])
        self.assertFalse(paint['interactive'])

    def test_interactive(self):
        result = self.describe()
        self.assertTrue(self.command(result, 'edit')['interactive'])
        self.assertFalse(self.command(result, 'sing')['interactive'])

    def test_description_full_docstring(self):
        count = self.command(self.describe(), 'count')
        self.assertTrue(count['description'].startswith(
            'Count the fruits in a basket\n\n'))

    def test_callable_choices_with_config(self):
        # describe is computed with the app's config loaded
        from test.dummy.command.sing_command import SingCommand
        from wizlib.inputs import Input
        choices = Input('yum', positional=True,
                        choices=lambda app: app.config.get('dummy-songs'))
        choices.__set_name__(SingCommand, 'song')
        with patch.object(SingCommand, 'song', choices):
            result = self.describe(
                options={'config': {'dummy': {'songs': ['la', 'yum']}}})
        sing = self.command(result, 'sing')
        self.assertEqual(['la', 'yum'],
                         sing['inputs']['properties']['song']['enum'])

    def test_failure_is_failed_prepare(self):
        with patch('wizlib.protocol.options_schema',
                   side_effect=TypeError('Bad input')):
            error = self.error(request(1, 'describe'), -32002)['error']
        self.assertEqual({'code': -32002, 'message': 'Bad input', 'data': {
            'phase': 'prepare', 'type': 'TypeError', 'messages': []}},
            error)

    def test_app_version_attribute(self):
        class VersionedApp(DummyApp):
            """Versioned"""
            version = '5.0.0'
            description = 'Set by attribute'
        self.assertEqual('5.0.0', protocol.app_version(VersionedApp))
        self.assertEqual('Set by attribute',
                         protocol.app_description(VersionedApp))

    def test_app_version_from_distribution(self):
        import importlib.metadata

        class YamlApp(DummyApp):
            pass
        YamlApp.__module__ = 'yaml.app'
        self.assertEqual(importlib.metadata.version('PyYAML'),
                         protocol.app_version(YamlApp))
        self.assertEqual('', protocol.app_description(YamlApp))

    def test_app_version_unknown(self):
        class LooseApp(DummyApp):
            pass
        LooseApp.__module__ = 'no_such_package_here'
        self.assertEqual('', protocol.app_version(LooseApp))


class TestStream(ProtocolTestCase):

    def test_stream_from_request(self):
        result = self.one(run(1, 'dance', stream='tango'))['result']
        self.assertEqual(['Dancing tango'], result['messages'])

    def test_stdin_never_read(self):
        stdin = StringIO('salsa')
        with patch('sys.stdin', stdin):
            result = self.one(run(1, 'dance'))['result']
        self.assertEqual(['Dancing '], result['messages'])
        self.assertEqual(0, stdin.tell())

    def test_stream_option(self):
        result = self.one(run(1, 'dance'), options={
            'stream': str(ROOT / 'test' / 'dummy' / 'input.txt')})['result']
        self.assertIn('celebration', result['messages'][0])

    def test_request_stream_over_option(self):
        result = self.one(run(1, 'dance', stream='waltz'), options={
            'stream': str(ROOT / 'test' / 'dummy' / 'input.txt')})['result']
        self.assertEqual(['Dancing waltz'], result['messages'])

    def test_stream_not_kept_between_requests(self):
        responses = self.session(run(1, 'dance', stream='tango'),
                                 run(2, 'dance'))
        self.assertEqual(['Dancing '], responses[1]['result']['messages'])


class TestConfig(ProtocolTestCase):

    def test_config_option(self):
        result = self.one(run(1, 'drive'), options={
            'config': str(ROOT / 'test' / 'dummy' / 'config.yml')})['result']
        self.assertEqual('Driving a motorcycle fast', result['result'])

    def test_config_injected(self):
        result = self.one(run(1, 'drive'), options={
            'config': {'dummy': {'vehicle': 'bus'}}})['result']
        self.assertEqual('Driving a bus fast', result['result'])

    def test_config_reread_for_each_request(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'dummy.yml'
            path.write_text('dummy:\n  vehicle: car\n')

            def lines():
                yield json.dumps(run(1, 'drive')) + '\n'
                path.write_text('dummy:\n  vehicle: tractor\n')
                yield json.dumps(run(2, 'drive')) + '\n'
                path.write_text('dummy: [\n')
                yield json.dumps(run(3, 'drive')) + '\n'
                yield json.dumps(request(4, 'describe')) + '\n'
            stdout = StringIO()
            status = protocol.serve(DummyApp, {'config': str(path)},
                                    lines(), stdout, StringIO())
        self.assertEqual(0, status)
        responses = [json.loads(x) for x in stdout.getvalue().splitlines()]
        self.check([run(1, 'drive'), run(2, 'drive'), run(3, 'drive'),
                    request(4, 'describe')], responses)
        self.assertEqual('Driving a car fast',
                         responses[0]['result']['result'])
        self.assertEqual('Driving a tractor fast',
                         responses[1]['result']['result'])
        # A config that can't be read fails the request, before any command
        # runs; describe too
        for response in responses[2:]:
            self.assertEqual(-32002, response['error']['code'])
            self.assertEqual('prepare', response['error']['data']['phase'])

    def test_config_env_reread(self):
        def lines():
            yield json.dumps(run(1, 'drive')) + '\n'
            os.environ['DUMMY_VEHICLE'] = 'scooter'
            yield json.dumps(run(2, 'drive')) + '\n'
        stdout = StringIO()
        try:
            protocol.serve(DummyApp, {'config': {}}, lines(), stdout,
                           StringIO())
        finally:
            os.environ.pop('DUMMY_VEHICLE', None)
        results = [json.loads(x)['result']['result']
                   for x in stdout.getvalue().splitlines()]
        self.assertEqual(['Stuck fast', 'Driving a scooter fast'], results)


class TestStartup(ProtocolTestCase):

    def test_failure(self):
        def lines():
            raise AssertionError('Read a request')
            yield  # pragma: nocover
        stdout, stderr = StringIO(), StringIO()
        status = protocol.serve(
            DummyApp, {'config': '/no/such/dir/dummy.yml'}, lines(),
            stdout, stderr)
        self.assertEqual(1, status)
        self.assertEqual('', stdout.getvalue())
        text = stderr.getvalue()
        self.assertTrue(text.startswith('dummy: '))
        self.assertIn('FileNotFoundError', text)
        self.assertEqual(1, len(text.splitlines()))

    def test_bad_stream_file(self):
        status = protocol.serve(
            DummyApp, {'stream': '/no/such/file'}, StringIO(), StringIO(),
            StringIO())
        self.assertEqual(1, status)

    def test_helper_fails(self):
        with self.assertRaises(AssertionError) as context:
            self.protocol(DummyApp, request(1, 'describe'),
                          options={'config': '/no/such/dummy.yml'})
        self.assertIn("didn't start", str(context.exception))

    def test_helper_unknown_option(self):
        with self.assertRaises(KeyError):
            self.protocol(DummyApp, request(1, 'describe'),
                          options={'verbose': True})

    def test_helper_is_strict(self):
        # The helper fails the test on output that isn't strict JSON or
        # can't be written as UTF-8
        for text in ('{"id":NaN}', '{"id":"\ud800"}'):
            with self.subTest(text=text), \
                    patch.object(protocol, 'encode', return_value=text), \
                    self.assertRaises(ValueError):
                self.protocol(DummyApp, request(1, 'describe'))

    def test_hint(self):
        stderr = StringIO()
        protocol.serve(DummyApp, {}, StringIO(), StringIO(), stderr,
                       hint=True)
        self.assertEqual(
            'dummy: reading protocol requests from stdin; see ' +
            '"dummy --help" for commands\n', stderr.getvalue())

    def test_no_hint(self):
        stderr = StringIO()
        protocol.serve(DummyApp, {}, StringIO(), StringIO(), stderr)
        self.assertEqual('', stderr.getvalue())

    def test_default_streams(self):
        line = json.dumps(run(1, 'sing')) + '\n'
        with patch('sys.stdin', StringIO(line)), \
                self.patchout() as out:
            protocol.serve(DummyApp)
        self.assertEqual(1, json.loads(out.getvalue())['id'])


class Kept(StringIO):
    """A StringIO that keeps its value when closed"""

    def close(self):
        self.closed_value = self.getvalue()
        super().close()


class TestMain(ProtocolTestCase):

    def main(self, *args, tty=False, stdin=b''):
        streams = (BytesIO(stdin), Kept())
        with patch('wizlib.protocol.private_streams',
                   return_value=streams), \
                patch('wizlib.protocol.os.isatty', return_value=tty), \
                self.patcherr() as err:
            status = None
            try:
                DummyApp.start(*args)
            except SystemExit as exit:
                status = exit.code
        return status, streams[1].closed_value, err.getvalue()

    def test_start_with_no_command(self):
        line = json.dumps(run(1, 'sing')).encode() + b'\n'
        status, out, err = self.main(stdin=line)
        self.assertIsNone(status)  # Exit 0: start() returns
        self.assertEqual('Singing yum',
                         json.loads(out)['result']['result'])
        self.assertEqual('', err)

    def test_start_with_options_only(self):
        line = json.dumps(run(1, 'drive')).encode() + b'\n'
        status, out, _ = self.main(
            '--config', str(ROOT / 'test' / 'dummy' / 'config.yml'),
            stdin=line)
        self.assertIsNone(status)
        self.assertEqual('Driving a motorcycle fast',
                         json.loads(out)['result']['result'])

    def test_start_tty_hint(self):
        _, _, err = self.main(tty=True)
        self.assertIn('reading protocol requests from stdin', err)

    def test_start_failure_exits_1(self):
        status, out, err = self.main('--config', '/no/such/dummy.yml')
        self.assertEqual(1, status)
        self.assertEqual('', out)
        self.assertIn("dummy: can't start: FileNotFoundError", err)

    def test_vals(self):
        with patch('wizlib.protocol.main', return_value=0) as main:
            DummyApp.start('--ui', 'shell')
        app_cls, vals = main.call_args.args
        self.assertIs(DummyApp, app_cls)
        self.assertEqual('shell', vals['ui'])
        self.assertIsNone(vals['command'])


class TestSubprocess(WizLibTestCase):

    def test_session(self):
        process = subprocess.Popen(
            [sys.executable, '-m', 'test.dummy'], cwd=ROOT,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, env={**os.environ, 'DEBUG': ''})
        watchdog = threading.Timer(60, process.kill)
        watchdog.start()
        try:
            def call(message):
                process.stdin.write(json.dumps(message).encode() + b'\n')
                process.stdin.flush()
                return json.loads(process.stdout.readline())

            # The pipe stays open between requests
            described = call(request(1, 'describe'))
            shouted = call(run(2, 'shout', {'word': 'hello'}))
            process.stdin.close()
            rest = process.stdout.read()
            err = process.stderr.read()
            status = process.wait()
        finally:
            watchdog.cancel()
        self.assertEqual(0, status)
        for response in (described, shouted):
            errors = list(validator('response.json').iter_errors(response))
            self.assertEqual([], [e.message for e in errors])
        self.assertEqual(1, described['id'])
        self.assertEqual('dummy', described['result']['app']['name'])
        self.assertEqual(2, shouted['id'])
        self.assertEqual('Shouted hello', shouted['result']['result'])
        # The command's print() went to stderr, not the protocol stream
        self.assertEqual(b'', rest)
        self.assertIn(b'HELLO!', err)


class TestRestInput(ProtocolTestCase):
    """An input that takes the rest of the command line is an array of
    strings in the protocol"""

    def test_describe(self):
        result = self.one(request(1, 'describe'))['result']
        wrap = next(c for c in result['commands'] if c['name'] == 'wrap')
        self.assertEqual(['times', 'app', 'args'],
                         list(wrap['inputs']['properties']))
        self.assertEqual({'type': 'array', 'items': {'type': 'string'},
                          'description': 'Arguments for the program'},
                         wrap['inputs']['properties']['args'])

    def test_run(self):
        result = self.one(run(1, 'wrap', {
            'app': 'busy', 'args': ['--config', 'x', '--', '-v']}))['result']
        self.assertEqual("busy ['--config', 'x', '--', '-v'] x1",
                         result['result'])

    def test_run_without_it(self):
        result = self.one(run(1, 'wrap', {'app': 'busy'}))['result']
        self.assertEqual("busy [] x1", result['result'])

    def test_run_invalid(self):
        for value in ('--config x', ['--config', 3], [None], {'a': 'b'},
                      True):
            with self.subTest(value=value):
                result = self.one(run(1, 'wrap', {
                    'app': 'busy', 'args': value}))['result']
                self.assertEqual('needs', result['outcome'])
                self.assertEqual([('args', 'invalid')], [
                    (i['input'], i['problem']) for i in result['issues']])
