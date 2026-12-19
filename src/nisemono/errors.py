"""Exceptions raised by the client."""

from __future__ import annotations


class NisemonoError(Exception):
    """Base error."""


class ConnectionFailed(NisemonoError):
    """The websocket could not be opened or was lost."""


class AskFailed(NisemonoError):
    """The server rejected a question (``{"t":"askFailed"}``)."""

    def __init__(self, reason: str = "", code: str | None = None):
        super().__init__(reason or code or "question rejected")
        self.reason = reason
        self.code = code


class AskExpired(NisemonoError):
    """The question expired before anyone answered it."""

    def __init__(self, reason: str = "", refunded: bool = False):
        super().__init__(reason or "expired")
        self.reason = reason
        self.refunded = refunded


class NisemonoTimeout(NisemonoError):
    """Timed out waiting for a server message."""
