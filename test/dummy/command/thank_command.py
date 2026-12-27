
from test.dummy.command import DummyCommand
from wizlib.ui import Choice, Chooser


class ThankCommand(DummyCommand):
    """Say thanks, or not"""

    name = 'thank'

    def prepare(self):
        super().prepare()
        if not self.provided('fruit'):
            chooser = Chooser('Feeling grateful?', 'yes', [
                Choice('yes', 'Yy'),
                Choice('no', 'Nn')
            ])
            self.choice = self.app.ui.get_option(chooser)

    @DummyCommand.wrap
    def execute(self):
        return f"You said {self.choice}"
