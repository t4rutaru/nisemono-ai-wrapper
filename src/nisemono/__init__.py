"""Python client and CLI for ニセモノAI."""

from .client import NisemonoClient
from .errors import AskExpired, AskFailed, ConnectionFailed, NisemonoError, NisemonoTimeout
from .models import Answer, Question, State
from .protocol import DEFAULT_URL, MODES
from .device import get_device_id

__version__ = "0.1.0"

__all__ = [
    "Answer",
    "AskExpired",
    "AskFailed",
    "ConnectionFailed",
    "DEFAULT_URL",
    "MODES",
    "NisemonoClient",
    "NisemonoError",
    "NisemonoTimeout",
    "Question",
    "State",
    "get_device_id",
]
