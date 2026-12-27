from wizlib.inputs import Input

from template.command import TemplateCommand


class DoCommand(TemplateCommand):
    """Do something"""

    name = 'do'
    # Declare inputs here, for example:
    # dir: str = Input(short='d', help='Directory to work in')

    def prepare(self):
        """Check and complete the inputs; no lasting side effects. Record
        problems with self.need() and ask with self.confirm()."""
        super().prepare()
        # if not self.provided('dir'):
        #     self.dir = self.app.config.get('filez4eva-source')

    @TemplateCommand.wrap
    def execute(self):
        self.status = 'Done'
        return "Hello, World!"
