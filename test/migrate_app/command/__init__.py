from wizlib.command import WizCommand


class OldCommand(WizCommand):
    """The app's base command, with a flag for every command"""

    default = 'show'

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        parser.add_argument('--verbose', '-v', action='store_true',
                            help='Say more')


class QueueCommand(OldCommand):
    """An intermediate class with no name"""

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        parser.add_argument('--queue', '-q', dest='queue_name',
                            default='tasks', help='Queue to work on')
        parser.add_argument('filter', nargs='*', help='Items to act on')


class CollectionCommand(QueueCommand):
    """Its subclasses change the choices through cls.states, without their
    own add_args()"""

    states = ['todo', 'plan']

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        parser.add_argument('--state', choices=cls.states,
                            default=cls.states[0])
