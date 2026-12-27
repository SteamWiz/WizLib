
from test.dummy.command import DummyCommand
from wizlib.inputs import Input


class TalkCommand(DummyCommand):
    """Talk about a topic, asking for it if not given"""

    name = 'talk'
    topic: str = Input(positional=True, required=True, label='Topic',
                       help='What to talk about')

    def handle_vals(self):
        super().handle_vals()
        if not self.provided('topic'):
            self.topic = self.app.ui.get_text(
                'What? ', ['something', 'nothing', 'jo-first', 'jo-second'],
                'everything')

    @DummyCommand.wrap
    def execute(self):
        return f'You said "{self.topic}"'
