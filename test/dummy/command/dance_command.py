from wizlib.inputs import Input

from . import DummyCommand


class DanceCommand(DummyCommand):
    """Dance in a style, from the stream if not given"""

    name = 'dance'
    style: str = Input(help='Style of dance')

    def handle_vals(self):
        super().handle_vals()
        if not self.provided('style'):
            self.style = self.app.stream.text

    @DummyCommand.wrap
    def execute(self):
        self.app.ui.send(f"Dancing {self.style}")
        new = self.app.ui.get_text('Next dance? ')
        if new:
            self.app.ui.send(f'Dancing {new}')
