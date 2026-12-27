from test.dummy.command import DummyCommand
from wizlib.inputs import Input


class SingCommand(DummyCommand):
    """Sing a song"""

    name = 'sing'
    song: str = Input('yum', positional=True, help='The song to sing')

    @DummyCommand.wrap
    def execute(self):
        return f"Singing {self.song}"
