from test.dummy.command import DummyCommand
from wizlib.app import AppCancellation
from wizlib.command import CommandCancellation
from wizlib.inputs import Input


class EatCommand(DummyCommand):
    """Eat a fruit, chosen from a list

    Eating nothing cancels the command, and everything cancels the app."""

    name = 'eat'
    fruit: str = Input(positional=True, required=True, label='Fruit',
                       choices=['apples', 'bananas', 'nothing',
                                'everything'],
                       help='The fruit to eat')

    def prepare(self):
        super().prepare()
        if self.fruit == 'nothing':
            raise CommandCancellation('Sad')
        elif self.fruit == 'everything':
            raise AppCancellation('Disappointed')

    @DummyCommand.wrap
    def execute(self):
        return f"Yummy {self.fruit}"
