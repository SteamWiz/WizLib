# A WizLib 4.x-style app, still on add_args(), for the codemod
# (wizlib/migrate.py). Its classes aren't usable on WizLib 5.0: their
# add_args() is never called. test/test_migrate.py runs the codemod on it.

from wizlib.app import WizApp
from wizlib.config_handler import ConfigHandler
from wizlib.handler import Handler
from wizlib.stream_handler import StreamHandler
from wizlib.ui_handler import UIHandler

from .command import OldCommand


class MoodHandler(Handler):
    """4.x style: no add_args(), so the base class's gave --mood/-m with
    the default"""

    name = 'mood'
    default = 'calm'


class LevelHandler(Handler):
    """4.x style, with its own add_args()"""

    name = 'level'

    @classmethod
    def add_args(cls, parser):
        parser.add_argument('--level', '-L', type=int, default=1,
                            help='How loud')


class OldApp(WizApp):

    base = OldCommand
    handlers = [StreamHandler, ConfigHandler, UIHandler, MoodHandler,
                LevelHandler]
    name = 'old'
