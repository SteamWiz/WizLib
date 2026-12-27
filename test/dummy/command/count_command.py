from test.dummy.command import DummyCommand
from wizlib.inputs import Input


class CountCommand(DummyCommand):
    """Count the fruits in a basket

    The fruits are a list positional, like a filter, with an option beside
    them."""

    name = 'count'
    basket: str = Input('kitchen', short='b', help='Which basket')
    fruits: list[str] = Input(positional=True, help='The fruits to count')

    @DummyCommand.wrap
    def execute(self):
        return f"{len(self.fruits or [])} fruit(s) in the {self.basket} basket"
