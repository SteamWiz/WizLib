from . import CollectionCommand


class ShowCommand(CollectionCommand):
    """Inherits everything"""

    name = 'show'


class ArchiveCommand(CollectionCommand):
    """Changes the --state choices and default through cls.states only"""

    name = 'archive'
    states = ['done', 'archived']
