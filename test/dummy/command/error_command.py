from . import DummyCommand


class ErrorCommand(DummyCommand):
    """Fail with an error"""

    name = 'error'

    @DummyCommand.wrap
    def execute(self):
        return 2/0
