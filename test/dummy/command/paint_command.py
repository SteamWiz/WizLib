from test.dummy.command import DummyCommand
from wizlib.inputs import Input


class PaintCommand(DummyCommand):
    """Paint the wall a colour, after confirming"""

    name = 'paint'
    confirms = True
    colour: str = Input(positional=True, required=True, label='Colour',
                        choices=['red', 'green', 'blue'],
                        help='Colour to paint the wall')
    coats: int = Input(1, short='n', help='How many coats')
    gloss: bool = Input(group='finish', help='A gloss finish')
    matte: bool = Input(group='finish', help='A matte finish')

    def prepare(self):
        super().prepare()
        if self.coats < 1:
            self.need('coats', 'invalid', 'At least one coat', default=1)
        self.confirm(f"Paint the wall {self.colour}?",
                     preview=[f"{self.coats} coat(s) of {self.colour}"])

    @DummyCommand.wrap
    def execute(self):
        self.app.ui.send(f"Painting {self.colour}")
        self.status = 'Painted'
        return f"The wall is {self.colour}"
