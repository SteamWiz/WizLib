from test.dummy.command import DummyCommand
from wizlib.inputs import Input


class DrawCommand(DummyCommand):
    """Draw a curve

    Its short option -c overlaps with the app's -c for --config."""

    name = 'draw'
    curve: str = Input(short='c', help='Kind of curve to draw')

    @DummyCommand.wrap
    def execute(self):
        return f"Curve was {self.curve}"
