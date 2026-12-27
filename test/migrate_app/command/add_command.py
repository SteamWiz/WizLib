from . import QueueCommand


class AddCommand(QueueCommand):
    """Drops filter: its add_args() doesn't call super()"""

    name = 'add'
    pop = False

    @classmethod
    def add_args(cls, parser):
        parser.add_argument('--verbose', '-v', action='store_true',
                            help='Say more')
        parser.add_argument('--queue', '-q', dest='queue_name',
                            default='tasks', help='Queue to work on')
        parser.add_argument('--pop', '-p', action='store_true')
        parser.add_argument('--when', '-w', help='Plan it for this date')
        parser.add_argument('markup', help='The new item')
