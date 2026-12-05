from wizlib.app import WizApp
from wizlib.stream_handler import StreamHandler
from wizlib.config_handler import ConfigHandler
from wizlib.ui_handler import UIHandler

from template.command import TemplateCommand


class TemplateApp(WizApp):

    base = TemplateCommand
    name = 'template'
    handlers = [StreamHandler, ConfigHandler, UIHandler]

    # Separator for single-string config lookups. The default '-' means
    # config.get('template-host'). Set to '.' to use dotted keys instead, e.g.
    # config.get('template.some-section.some-key').
    config_separator = '-'
