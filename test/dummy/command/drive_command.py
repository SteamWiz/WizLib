
from test.dummy.command import DummyCommand
from wizlib.inputs import Input


class DriveCommand(DummyCommand):
    """Drive the vehicle from the config (the default command)"""

    name = 'drive'
    speed: str = Input('fast', positional=True, help='How fast to drive')

    def execute(self):
        val = self.app.config.get('dummy-vehicle')
        if val:
            return f"Driving a {val} {self.speed}"
        else:
            return f"Stuck {self.speed}"
