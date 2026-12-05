import os
from subprocess import CompletedProcess
from unittest import TestCase
from unittest.mock import patch

from wizlib.app import WizApp
from wizlib.config_handler import ConfigHandler

from test.dummy import DummyApp


DATA = {
    'a': {
        'b-c': {'d': 'literal'},
        'b': {'c': {'d': 'nested'}},
    },
    'tool-use': 'top',
    'tool': {'use': 'split'},
    'filez4eva': {'classify': {'auto-threshold': 0.8}},
}


class DottedApp(WizApp):
    name = 'dotted'
    config_separator = '.'


def dotted(data=None):
    handler = ConfigHandler(data=data)
    handler.app = DottedApp()
    return handler


class TestConfigHandlerSeparator(TestCase):

    def test_default_attribute(self):
        self.assertEqual('-', WizApp.config_separator)
        self.assertEqual('-', DummyApp.config_separator)

    def test_dotted_lookup(self):
        c = dotted(DATA)
        self.assertEqual(
            0.8, c.get('filez4eva.classify.auto-threshold'))

    def test_hyphenated_key_is_literal(self):
        c = dotted(DATA)
        self.assertEqual('literal', c.get('a.b-c.d'))

    def test_matches_multi_arg(self):
        self.assertEqual(dotted(DATA).get('a', 'b-c', 'd'),
                         dotted(DATA).get('a.b-c.d'))

    def test_single_part_is_literal(self):
        c = dotted(DATA)
        self.assertEqual('top', c.get('tool-use'))

    def test_multi_arg_unchanged(self):
        c = dotted(DATA)
        self.assertEqual('nested', c.get('a', 'b', 'c', 'd'))
        self.assertEqual('literal', c.get('a', 'b-c', 'd'))

    def test_returns_dict(self):
        c = dotted(DATA)
        self.assertEqual({'d': 'literal'}, c.get('a.b-c'))

    def test_missing_returns_none(self):
        c = dotted(DATA)
        self.assertIsNone(c.get('a.b-c.nope'))
        self.assertIsNone(c.get('nope'))
        self.assertEqual({}, c.cache)

    @patch.dict(os.environ, {'A_B_C_D': 'env'})
    def test_env_override(self):
        c = dotted(DATA)
        self.assertEqual('env', c.get('a.b-c.d'))
        self.assertEqual('env', dotted(DATA).get('a', 'b-c', 'd'))

    @patch.dict(os.environ, {'TOOL_USE': 'env'})
    def test_env_override_single_part(self):
        c = dotted(DATA)
        self.assertEqual('env', c.get('tool-use'))

    def test_cache_shared_with_multi_arg(self):
        data = {'a': {'b-c': {'d': 'first'}}}
        c = dotted(data)
        self.assertEqual('first', c.get('a.b-c.d'))
        self.assertIn(('a', 'b-c', 'd'), c.cache)
        data['a']['b-c']['d'] = 'second'
        self.assertEqual('first', c.get('a', 'b-c', 'd'))
        self.assertEqual('first', c.get('a.b-c.d'))

    @patch('wizlib.config_handler.subprocess.run')
    def test_op_reference_resolved(self, run):
        run.return_value = CompletedProcess([], 0, stdout='secret\n',
                                            stderr='')
        c = dotted({'a': {'b-c': {'d': 'op://V/i/f'}}})
        self.assertEqual('secret', c.get('a.b-c.d'))
        run.assert_called_once_with(['op', 'read', 'op://V/i/f'],
                                    capture_output=True, text=True)

    def test_fake(self):
        c = ConfigHandler.fake(a_b_c_d=5, tool_use='x')
        c.app = DottedApp()
        self.assertEqual(5, c.get('a.b-c.d'))
        self.assertEqual(5, c.get('a', 'b-c', 'd'))
        self.assertEqual('x', c.get('tool-use'))

    def test_separator_from_app_class(self):
        c = ConfigHandler(data=DATA)
        c.app = DottedApp
        self.assertEqual('literal', c.get('a.b-c.d'))

    def test_app_init_attaches_separator(self):
        class App(DottedApp):
            handlers = [ConfigHandler]
        app = App(config=DATA)
        self.assertEqual('literal', app.config.get('a.b-c.d'))


class TestConfigHandlerDefaultSeparator(TestCase):

    def test_no_app_splits_on_hyphen(self):
        c = ConfigHandler(data=DATA)
        self.assertEqual('split', c.get('tool-use'))
        self.assertIsNone(c.get('a.b-c.d'))

    def test_default_app_splits_on_hyphen(self):
        c = ConfigHandler(data=DATA)
        c.app = DummyApp()
        self.assertEqual('split', c.get('tool-use'))
        self.assertEqual('nested', c.get('a-b-c-d'))
        self.assertEqual('literal', c.get('a', 'b-c', 'd'))
        self.assertIn('a-b-c-d', c.cache)

    @patch.dict(os.environ, {'TOOL_USE': 'env'})
    def test_default_app_env(self):
        c = ConfigHandler(data=DATA)
        c.app = DummyApp()
        self.assertEqual('env', c.get('tool-use'))

    def test_empty_separator_means_default(self):
        class App(WizApp):
            config_separator = ''
        c = ConfigHandler(data=DATA)
        c.app = App()
        self.assertEqual('split', c.get('tool-use'))
