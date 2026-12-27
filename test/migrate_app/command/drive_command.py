from . import OldCommand


class DriveCommand(OldCommand):
    """The old class attribute isn't the default: argparse's is"""

    name = 'drive'
    speed = 'lazily'

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        parser.add_argument('speed', default='fast', nargs='?')
