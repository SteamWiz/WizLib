from test.dummy.command import DummyCommand


class EditCommand(DummyCommand):
    """Edit the notes in an editor (pretend), so it needs a person"""

    name = 'edit'
    interactive = True

    @DummyCommand.wrap
    def execute(self):
        return 'Edited'
