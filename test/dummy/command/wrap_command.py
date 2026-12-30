from test.dummy.command import DummyCommand
from wizlib.inputs import Input


class WrapCommand(DummyCommand):
    """Run another program with the rest of the command line"""

    name = 'wrap'
    times: int = Input(short='t', help='How many times to run it')
    program: str = Input(name='app', positional=True,
                         help='The program to run')
    args: list[str] = Input(rest=True, help='Arguments for the program')

    @DummyCommand.wrap
    def execute(self):
        return f"{self.program} {self.args!r} x{self.times or 1}"
