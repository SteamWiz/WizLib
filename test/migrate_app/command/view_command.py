from . import QueueCommand


class ViewCommand(QueueCommand):
    """An input named list, then a list[str] one"""

    name = 'view'

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        parser.add_argument('--list', '-l', action='store_true',
                            help='One per line')
        parser.add_argument('--tag', '-t', action='append',
                            choices=['red', 'green'])
        parser.add_argument('--width', action='append', type=int)
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--top', action='store_true', default=True)
