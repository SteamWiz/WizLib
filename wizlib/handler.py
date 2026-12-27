from wizlib.inputs import inputs


class Handler:
    """Base class for handlers. A handler declares its app-level option as
    an input with the handler's name as the attribute, for example:

        class ConfigHandler(Handler):
            name = 'config'
            config: str = Input(short='c', help='Path to a config file')

    The CLI renders the app's options from these declarations. The parsed
    value (or else the input's default) is passed to setup()."""

    app = None

    @classmethod
    def option(cls):
        """The handler's declared option: its input named like the handler,
        or None"""
        return inputs(cls).get(cls.name)

    @classmethod
    def option_default(cls):
        """The default value of the handler's option, or None"""
        option = cls.option()
        return option.default if option else None

    @classmethod
    def setup(cls, val):
        return cls(val)

    def __init__(self, val=None):
        pass
