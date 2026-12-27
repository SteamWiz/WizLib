from . import OldCommand


class MathCommand(OldCommand):
    """Types, required positionals, choices and a mutually exclusive
    group"""

    name = 'math'

    @classmethod
    def add_args(cls, parser):
        super().add_args(parser)
        parser.add_argument('--count', '-n', type=int, default=3)
        parser.add_argument('--ratio', type=float)
        parser.add_argument('--mode', choices=['sum', 'max'], default='sum')
        parser.add_argument('--label', required=True)
        group = parser.add_mutually_exclusive_group()
        group.add_argument('--up', action='store_true')
        group.add_argument('--down', action='store_true')
        parser.add_argument('op', choices=['add', 'mul'])
        parser.add_argument('numbers', nargs='+', type=float)
