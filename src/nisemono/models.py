"""Dataclasses mirroring the server's JSON payloads."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class State:
    """Snapshot of the account/connection state pushed as ``{"t":"state"}``."""

    credits: int = 0
    mode: str = "normal"
    name: str = ""
    adult: bool = False
    revealed: bool = False
    restricted: bool = False
    accept_dm: bool = True
    tickets: tuple[dict[str, Any], ...] = ()
    online: dict[str, Any] | None = None
    queue: dict[str, Any] | None = None
    raw: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    @classmethod
    def from_msg(cls, msg: dict[str, Any]) -> "State":
        return cls(
            credits=int(msg.get("credits") or 0),
            mode=msg.get("mode") or "normal",
            name=msg.get("name") or "",
            adult=bool(msg.get("adult")),
            revealed=bool(msg.get("revealed")),
            restricted=bool(msg.get("restricted")),
            accept_dm=msg.get("acceptDM", True) is not False,
            tickets=tuple(msg.get("tickets") or ()),
            online=msg.get("online"),
            queue=msg.get("queue"),
            raw=msg,
        )


@dataclass(frozen=True)
class Answer:
    """A delivered answer to a question we asked."""

    qid: str
    mode: str = "normal"
    text: str = ""
    image: str | None = None
    audio: str | None = None
    blur: bool = False
    ms: int | None = None
    raw: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    @classmethod
    def from_msg(cls, msg: dict[str, Any]) -> "Answer":
        return cls(
            qid=msg.get("qid", ""),
            mode=msg.get("mode") or "normal",
            text=msg.get("text") or "",
            image=msg.get("image"),
            audio=msg.get("audio"),
            blur=bool(msg.get("blur")),
            ms=msg.get("ms"),
            raw=msg,
        )


@dataclass(frozen=True)
class Question:
    """A question assigned to us while playing the AI role."""

    qid: str
    text: str
    mode: str = "normal"
    reward: int = 0
    deadline: int | None = None
    idle_ms: int = 0
    race: bool = False
    raw: dict[str, Any] = field(default_factory=dict, compare=False, repr=False)

    @classmethod
    def from_msg(cls, msg: dict[str, Any]) -> "Question":
        return cls(
            qid=msg.get("qid", ""),
            text=msg.get("text") or "",
            mode=msg.get("mode") or "normal",
            reward=int(msg.get("reward") or 0),
            deadline=msg.get("deadline"),
            idle_ms=int(msg.get("idleMs") or 0),
            race=bool(msg.get("race")),
            raw=msg,
        )
