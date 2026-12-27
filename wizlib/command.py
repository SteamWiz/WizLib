# Note that commands once used dataclass, but no longer.
#
# Commands run in two phases (docs/design/app-protocol.md, section 4):
# prepare() checks and completes the inputs, with no lasting side effects,
# and reports what's missing or wrong with need() and confirm(); execute()
# does the work. WizApp.perform() runs them.

from wizlib.class_family import ClassFamily
from wizlib.inputs import Input
from wizlib.inputs import inputs
from wizlib.outcome import PROBLEMS
from wizlib.super_wrapper import SuperWrapper


class CommandCancellation(BaseException):
    pass


# Attributes a command has besides its declared inputs: set in __init__, or
# read by WizLib from a command class. Members defined on WizCommand and its
# bases are added below the class.
RESERVED = {'app', 'confirmed', '_issues', '_by_position', 'name', 'key',
            'aliases'}


class WizCommand(ClassFamily, SuperWrapper):
    """Declare inputs as annotated Input attributes (wizlib/inputs.py); the
    CLI is rendered from them. The command's docstring is its description."""

    status = ''

    # True if the command needs a person at a terminal (an editor, a
    # viewer). It runs on the CLI, and is refused elsewhere. Inherited.
    interactive = False

    # True if the command may ask for confirmation with confirm(). The CLI
    # renders --yes/-y for it. Inherited.
    confirms = False

    # Set while the codemod (wizlib/migrate.py) imports a 4.x app, whose
    # commands may still define handle_vals()
    _allow_legacy = False

    def __init_subclass__(cls, **kwargs):
        """Refuse inputs that would hide a member of WizCommand (such as an
        input named issues or confirm), and WizLib 4's handle_vals(), which
        is no longer called."""
        super().__init_subclass__(**kwargs)
        for attr, value in vars(cls).items():
            if isinstance(value, Input) and attr in RESERVED:
                raise TypeError(
                    f"Input {cls.__name__}.{attr} hides WizCommand's " +
                    f"{attr!r}: give the attribute another name (use " +
                    f"Input(name={attr!r}) to keep the external name)")
        if 'handle_vals' in vars(cls) and not WizCommand._allow_legacy:
            raise TypeError(
                f"{cls.__name__} defines handle_vals(), which WizLib 5 " +
                "doesn't call: rename it to prepare(), move anything that " +
                "saves into execute(), and replace prompts with need() and " +
                "confirm()")

    def __init__(self, app=None, **vals):
        self.app = app
        self._issues = []
        self._by_position = None
        self.confirmed = False
        for key in vals:
            setattr(self, key, vals[key])

    def prepare(self):
        """Compute defaults, resolve selections, validate, and record what's
        missing or wrong with need() and confirm(). No lasting side effects:
        it may read storage and change things in memory, but saves nothing.
        Override this and call super().prepare(). WizApp.perform() calls it
        after checking the declared constraints, and runs execute() only if
        no issues were recorded."""
        pass

    def need(self, input, problem, message, choices=None, default=None):
        """Record that an input is 'missing' or 'invalid'. input is the
        input's attribute or external name. message is text for a person: a
        label to ask with, or what's wrong."""
        if problem not in PROBLEMS or problem == 'confirm':
            raise ValueError(
                f"Problem {problem!r} isn't 'missing' or 'invalid'; " +
                "use confirm() to ask for confirmation")
        declared = inputs(type(self))
        if input in declared:
            input = declared[input].name
        issue = {'input': input, 'problem': problem, 'message': message}
        if choices is not None:
            issue['choices'] = list(choices)
        if default is not None:
            issue['default'] = default
        self._issues.append(issue)

    def confirm(self, message, preview=None):
        """Ask for confirmation, unless the request confirmed. preview shows
        what would happen: text, or a list of lines. Returns whether the
        request confirmed. Only a command with confirms = True may call it
        (TypeError otherwise), so that --yes is offered where it's needed."""
        if not type(self).confirms:
            raise TypeError(
                f"{type(self).__name__} calls confirm() but doesn't " +
                "declare confirms = True")
        if not self.confirmed:
            issue = {'input': None, 'problem': 'confirm', 'message': message}
            if preview is not None:
                if isinstance(preview, (list, tuple)):
                    preview = '\n'.join(str(p) for p in preview)
                issue['preview'] = str(preview)
            self._issues.append(issue)
        return self.confirmed

    def by_position(self, message=None):
        """Mark that the command resolved a selection by position (a number
        in a list, or a default such as the top item). If there are issues,
        the outcome is then the incomplete error instead of needs. message
        says how to select the same things stably, such as by their IDs."""
        self._by_position = message or \
            'Selected by position; resubmit with stable references'

    @property
    def issues(self):
        """The issues recorded so far"""
        return list(self._issues)

    def provided(self, argument):
        """Was an argument provided?"""
        value = None
        if hasattr(self, argument):
            value = getattr(self, argument)
        return True if (value is False) else bool(value)

    def execute(self, method, *args, **kwargs):
        """Actually perform the command - override and wrap this via
        SuperWrapper"""
        return method(self, *args, **kwargs)


RESERVED |= {a for k in WizCommand.__mro__[:-1] for a in vars(k)
             if not a.startswith('__')}
