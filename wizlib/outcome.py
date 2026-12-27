# The outcomes of WizApp.perform() (docs/design/app-protocol.md, section 3,
# and docs/protocol.md). perform() returns Ok or Needs, or raises one of the
# PerformError subclasses, each of which carries the protocol's error code
# and data.
#
#     outcome = app.perform('add', {'markup': 'Phone mom'})
#     if isinstance(outcome, Needs):
#         ...  # ask for outcome.issues, then try again

from dataclasses import dataclass, field

PROBLEMS = ('missing', 'invalid', 'confirm')


@dataclass
class Ok:
    """The command ran. result and status are text or None; messages are
    what the command sent with ui.send(), in order."""

    result: str | None = None
    status: str | None = None
    messages: list = field(default_factory=list)

    def as_dict(self):
        """The protocol's ok outcome"""
        return {'outcome': 'ok', 'result': self.result,
                'status': self.status, 'messages': list(self.messages)}


@dataclass
class Needs:
    """The command didn't run and nothing changed; the caller can try again
    with more or different inputs, or confirmed. Each issue is a dict with
    input, problem and message, and optionally choices, default and
    preview."""

    issues: list = field(default_factory=list)
    messages: list = field(default_factory=list)

    def as_dict(self):
        """The protocol's needs outcome"""
        return {'outcome': 'needs', 'issues': list(self.issues),
                'messages': list(self.messages)}


class PerformError(Exception):
    """An error outcome of perform(). code and name are the protocol's;
    data is the error's data object, or None."""

    code = None
    name = None

    def __init__(self, message='', messages=None):
        super().__init__(message)
        self.message = message
        self.messages = list(messages or [])

    @property
    def data(self):
        return {'messages': self.messages}

    def as_dict(self):
        """The protocol's error object"""
        result = {'code': self.code, 'message': self.message}
        if self.data is not None:
            result['data'] = self.data
        return result


class InvalidParams(PerformError):
    """The request itself is wrong: an unknown command, inputs that aren't a
    dict, or an input name the command doesn't have"""

    code = -32602
    name = 'invalid params'

    @property
    def data(self):
        return None


class Incomplete(PerformError):
    """The command needs more, but it selected by position, so resubmitting
    the same request isn't safe (the position rule). issues are as in
    Needs."""

    code = -32001
    name = 'incomplete'

    def __init__(self, message='', issues=None, messages=None):
        super().__init__(message, messages)
        self.issues = list(issues or [])

    @property
    def data(self):
        return {'issues': self.issues, 'messages': self.messages}


class Failed(PerformError):
    """The command raised an exception. phase is 'prepare' or 'execute',
    type the exception's class name; the exception itself is __cause__."""

    code = -32002
    name = 'failed'

    def __init__(self, message='', phase='execute', type='Exception',
                 messages=None):
        super().__init__(message, messages)
        self.phase = phase
        self.type = type

    @property
    def data(self):
        return {'phase': self.phase, 'type': self.type,
                'messages': self.messages}


class Cancelled(PerformError):
    """The command cancelled itself (CommandCancellation or
    AppCancellation). The message says why, and may be empty."""

    code = -32003
    name = 'cancelled'


class Interactive(PerformError):
    """The command needs a person at a terminal, and can't run here"""

    code = -32004
    name = 'interactive'
