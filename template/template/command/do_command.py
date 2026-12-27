from wizlib.inputs import Input

from template.command import TemplateCommand


class DoCommand(TemplateCommand):
    """Do something"""

    name = 'do'
    # Declare inputs here, for example:
    # dir: str = Input(short='d', help='Directory to work in')

    def handle_vals(self):
        super().handle_vals()
        # if not self.provided('dir'):
        #     self.dir = self.app.config.get('filez4eva-source')

    @TemplateCommand.wrap
    def execute(self):
        self.status = 'Done'
        return "Hello, World!"
