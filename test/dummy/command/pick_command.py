from test.dummy.command import DummyCommand
from wizlib.inputs import Input

BASKET = ['apples', 'bananas', 'cherries']


class PickCommand(DummyCommand):
    """Take a fruit from the basket, by name or by number

    With no fruit, takes the first one. A number (or the default) selects by
    position."""

    name = 'pick'
    confirms = True
    fruit: str = Input(positional=True,
                       help='Name or number of the fruit; default 1')

    def prepare(self):
        super().prepare()
        fruit = self.fruit or '1'
        if fruit.isdigit():
            index = int(fruit) - 1
            self.selected = BASKET[index] \
                if 0 <= index < len(BASKET) else None
            if self.selected:
                self.by_position(
                    f"Selected by position; resubmit with fruit " +
                    f"{self.selected!r}")
        else:
            self.selected = fruit if fruit in BASKET else None
        if not self.selected:
            self.need('fruit', 'invalid', f"No {fruit} in the basket",
                      choices=BASKET)
        else:
            self.confirm(f"Take the {self.selected}?",
                         preview=self.selected)

    @DummyCommand.wrap
    def execute(self):
        self.status = f"Took {self.selected}"
        return f"Yummy {self.selected}"
