from test.dummy.command import DummyCommand
from wizlib.inputs import Input


class TalkCommand(DummyCommand):
    """Talk about a topic

    The topic is required, with a label, so it's optional on the command line
    and missing it is a need."""

    name = 'talk'
    topic: str = Input(positional=True, required=True, label='Topic',
                       help='What to talk about')

    @DummyCommand.wrap
    def execute(self):
        return f'You said "{self.topic}"'
