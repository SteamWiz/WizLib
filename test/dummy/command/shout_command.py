from test.dummy.command import DummyCommand
from wizlib.inputs import Input


class ShoutCommand(DummyCommand):
    """Shout a word, with print(), which a command shouldn't do

    In protocol mode, what it prints goes to stderr, not to the responses."""

    name = 'shout'
    word: str = Input('hey', positional=True, help='The word to shout')

    @DummyCommand.wrap
    def execute(self):
        print(f"{self.word.upper()}!")
        return f"Shouted {self.word}"
