# Check the app protocol spec (docs/protocol.md) against its JSON Schemas
# (docs/protocol/v1): the schemas are valid, the page links to each of them,
# and every JSON example on the page validates.

import json
import re
from pathlib import Path
from unittest import TestCase

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

DOCS = Path(__file__).parent.parent / 'docs'
PAGE = DOCS / 'protocol.md'
SCHEMA_DIR = DOCS / 'protocol' / 'v1'
BASE = 'https://wizlib.steamwiz.io/protocol/v1/'

FENCE = re.compile(r'^```(\w*)[^\n]*\n(.*?)^```', re.M | re.S)
LINK = re.compile(r'\]\((protocol/v1/[^)#]+)\)')


def load_schemas():
    schemas = {}
    for path in sorted(SCHEMA_DIR.glob('*.json')):
        schemas[path.name] = json.loads(path.read_text())
    return schemas


SCHEMAS = load_schemas()
REGISTRY = Registry().with_resources(
    (s['$id'], Resource.from_contents(s)) for s in SCHEMAS.values())


def validator(name):
    return Draft202012Validator({'$ref': BASE + name}, registry=REGISTRY)


def json_blocks():
    """The contents of every ```json block on the page"""
    text = PAGE.read_text()
    return [m.group(2) for m in FENCE.finditer(text) if m.group(1) == 'json']


def is_transcript(block):
    lines = [x for x in block.splitlines() if x.strip()]
    return all(x.startswith(('→ ', '← ')) for x in lines)


class TestProtocolSchemas(TestCase):

    def test_schemas_are_valid(self):
        self.assertTrue(SCHEMAS)
        for name, schema in SCHEMAS.items():
            with self.subTest(schema=name):
                Draft202012Validator.check_schema(schema)
                self.assertEqual(schema['$id'], BASE + name)

    def test_refs_resolve(self):
        for name, schema in SCHEMAS.items():
            for ref in re.findall(r'"\$ref": "([^"#]+)', json.dumps(schema)):
                with self.subTest(schema=name, ref=ref):
                    if not ref.startswith('https://json-schema.org/'):
                        self.assertIn(ref, SCHEMAS)

    def test_page_links_every_schema(self):
        links = set(LINK.findall(PAGE.read_text()))
        for link in links:
            with self.subTest(link=link):
                self.assertTrue((DOCS / link).is_file())
        linked = {Path(x).name for x in links}
        self.assertEqual(linked, set(SCHEMAS))

    def test_schemas_reject(self):
        # A few things the schemas must not allow, so the examples' passing
        # means something.
        bad = [
            ('request.json', {'jsonrpc': '2.0', 'id': None,
                              'method': 'describe'}),
            ('request.json', {'jsonrpc': '2.0', 'id': 1, 'method': 'run'}),
            ('request.json', {'jsonrpc': '2.0', 'id': 1, 'method': 'run',
                              'params': {'command': 'add', 'alias': 'a'}}),
            ('request.json', {'jsonrpc': '2.0', 'id': 1,
                              'method': 'describe', 'params': {'x': 1}}),
            ('response.json', {'jsonrpc': '2.0', 'id': 1}),
            ('response.json', {'jsonrpc': '2.0', 'id': 1, 'result': {
                'outcome': 'ok', 'result': None, 'status': None,
                'messages': []}, 'error': {'code': -32003,
                                           'message': 'x'}}),
            ('response.json', {'jsonrpc': '2.0', 'id': 1, 'error': {
                'code': -32001, 'message': 'x'}}),
            ('response.json', {'jsonrpc': '2.0', 'id': 1, 'error': {
                'code': -32002, 'message': 'x',
                'data': {'phase': 'later', 'type': 'X', 'messages': []}}}),
            ('outcome-needs.json', {'outcome': 'needs', 'issues': [],
                                    'messages': []}),
            ('issue.json', {'input': 'x', 'problem': 'confirm',
                            'message': 'Sure?'}),
            ('issue.json', {'input': None, 'problem': 'missing',
                            'message': 'Item'}),
            ('describe-result.json', {'protocol': 1, 'app': {
                'name': 'a', 'version': '1', 'description': ''},
                'options': {'type': 'object'}, 'commands': [{
                    'name': 'c', 'description': '',
                    'inputs': {'type': 'array'}, 'exclusive': [],
                    'confirms': False, 'interactive': False}]}),
        ]
        for name, instance in bad:
            with self.subTest(schema=name, instance=instance):
                self.assertFalse(validator(name).is_valid(instance))


class TestProtocolExamples(TestCase):

    def assertValid(self, name, instance):
        errors = list(validator(name).iter_errors(instance))
        self.assertFalse(errors, '\n'.join(
            f'{name}: {e.message} at {list(e.absolute_path)}'
            for e in errors))

    def check_result(self, method, result):
        if method == 'describe':
            self.assertValid('describe-result.json', result)
        else:
            self.assertEqual(method, 'run')
            self.assertValid(f"outcome-{result['outcome']}.json", result)

    def check_standalone(self, value):
        if 'jsonrpc' in value and 'method' in value:
            self.assertValid('request.json', value)
        elif 'jsonrpc' in value:
            self.assertValid('response.json', value)
        elif 'protocol' in value:
            self.assertValid('describe-result.json', value)
        elif 'outcome' in value:
            self.assertValid(f"outcome-{value['outcome']}.json", value)
        else:
            self.fail(f'No schema for example: {value}')

    def check_transcript(self, block):
        # Each request expects one response, in order. A line that isn't
        # JSON expects a parse error, a batch an Invalid Request error, and a
        # notification nothing.
        expected = []
        for line in block.splitlines():
            if not line.strip():
                continue
            arrow, text = line[0], line[2:]
            if arrow == '→':
                try:
                    message = json.loads(text)
                except json.JSONDecodeError:
                    expected.append(('error', -32700))
                    continue
                if isinstance(message, list):
                    expected.append(('error', -32600))
                elif 'id' not in message:
                    self.assertEqual(message.get('jsonrpc'), '2.0')
                    self.assertIsInstance(message.get('method'), str)
                else:
                    self.assertValid('request.json', message)
                    expected.append(('request', message))
            else:
                message = json.loads(text)
                self.assertValid('response.json', message)
                self.assertTrue(expected, f'Response without request: {text}')
                kind, value = expected.pop(0)
                if kind == 'error':
                    self.assertIsNone(message['id'])
                    self.assertEqual(message['error']['code'], value)
                else:
                    self.assertEqual(message['id'], value['id'])
                    if 'result' in message:
                        self.check_result(value['method'], message['result'])
        self.assertFalse(expected, f'Requests without responses: {expected}')

    def test_examples(self):
        blocks = json_blocks()
        self.assertGreaterEqual(len(blocks), 10)
        for index, block in enumerate(blocks):
            with self.subTest(block=index, text=block[:60]):
                if is_transcript(block):
                    self.check_transcript(block)
                else:
                    self.check_standalone(json.loads(block))

    def test_busy_examples_from_design_note(self):
        # The worked Busy examples in the design note's section 7 all appear
        # on the page, line for line.
        note = (DOCS / 'design' / 'app-protocol.md').read_text()
        section = note.split('## 7. ')[1].split('\n## ')[0]
        lines = [x for b in FENCE.findall(section) for x in
                 b[1].splitlines() if x.startswith(('→', '←'))]
        self.assertEqual(len(lines), 12)
        page = PAGE.read_text().splitlines()
        for line in lines:
            with self.subTest(line=line):
                self.assertIn(line, page)
