from wizlib.inputs import Input

from . import DummyCommand


class MathCommand(DummyCommand):
    """Multiply a value by 0.6"""

    name = 'math'
    value: float = Input(help='The value to multiply')

    @DummyCommand.wrap
    def execute(self):
        return self.value * 0.6
