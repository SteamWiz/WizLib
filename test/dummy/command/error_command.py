from . import DummyCommand


class ErrorCommand(DummyCommand):
    """Fail with an error"""

    name = 'error'

    @DummyCommand.wrap
    def execute(self):
        self.app.ui.send('About to divide')
        return 2/0
