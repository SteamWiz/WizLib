import os
from pathlib import Path
import sys

from wizlib.handler import Handler
from wizlib.inputs import Input
import wizlib.io


class StreamHandler(Handler):
    """Handle non-interactive input, such as via a pipe in a shell. Only
    applies when not in a tty. Doesn't actually stream anything and should
    probably be called PipedInputHandler in a future major upgrade."""

    name = 'stream'
    stream: str = Input(short='s',
                        help='Read input from this file instead of stdin')

    @classmethod
    def setup(cls, val):
        """A handler for the --stream option's value (a file, or None for
        piped stdin), or the handler itself if val is one (protocol mode
        passes one built with from_text(), so stdin is never read)"""
        if isinstance(val, StreamHandler):
            return val
        return cls(val)

    def __init__(self, file=None):
        if file:
            self._text = Path(file).read_text()
        elif sys.stdin.isatty():
            self._text = ''
        else:
            self._text = sys.stdin.read()
            # Reset sys.stdin to tty for possible interactions
            # if os.path.exists(os.ctermid()):
            try:
                sys.stdin = open(os.ctermid(), 'r')
            except OSError:
                pass

    @classmethod
    def from_text(cls, text):
        """A handler with the given text, that doesn't touch stdin; used for
        the stream of a WizApp.perform() request, and in protocol mode"""
        handler = cls.__new__(cls)
        handler._text = text
        return handler

    @property
    def text(self):
        return self._text

    def read(self):
        return self.text
