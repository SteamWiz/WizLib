from test.dummy.command import DummyCommand


class ThankCommand(DummyCommand):
    """Say thanks, after confirming"""

    name = 'thank'
    confirms = True

    def prepare(self):
        super().prepare()
        self.confirm('Feeling grateful?')

    @DummyCommand.wrap
    def execute(self):
        return "You said yes"
