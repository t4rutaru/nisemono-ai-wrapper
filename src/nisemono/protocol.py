"""Wire protocol for the ニセモノAI websocket API.

The web client (https://nisemono-ai.pages.dev) talks JSON over a websocket at
``/ws?dev=<device-id>&v=2``.  Plain ``ping`` text frames keep the connection
alive; the server answers with ``{"t":"pong"}``.
"""

from __future__ import annotations

import json
from typing import Any
from urllib.parse import urlencode

DEFAULT_HOST = "nisemono-ai.pages.dev"
DEFAULT_URL = f"wss://{DEFAULT_HOST}/ws"
PROTOCOL_VERSION = "2"

#: Answer modes supported by the service.
MODES = ("normal", "photo", "draw", "voice", "call")

#: Modes that return media instead of text.
MEDIA_MODES = ("photo", "draw", "voice")


def build_url(base: str = DEFAULT_URL, device_id: str = "", *, reconnect: bool = False) -> str:
    """Return the websocket URL with the query string the server expects."""
    params = {"dev": device_id, "v": PROTOCOL_VERSION}
    if reconnect:
        params["re"] = "1"
    sep = "&" if "?" in base else "?"
    return f"{base}{sep}{urlencode(params)}"


def encode(msg: dict[str, Any]) -> str:
    """Serialize an outgoing message."""
    return json.dumps(msg, ensure_ascii=False, separators=(",", ":"))


def decode(raw: str | bytes) -> dict[str, Any] | None:
    """Parse an incoming frame.  Returns ``None`` for pongs and junk."""
    try:
        msg = json.loads(raw)
    except (ValueError, TypeError):
        return None
    if not isinstance(msg, dict) or msg.get("t") == "pong":
        return None
    return msg


# ---- outgoing message builders -------------------------------------------------

def ask(text: str, mode: str = "normal") -> dict[str, Any]:
    return {"t": "ask", "text": text, "mode": mode}


def join(modes: tuple[str, ...] | list[str] = ("normal",), *, fresh: bool = False) -> dict[str, Any]:
    msg: dict[str, Any] = {"t": "join", "modes": list(modes)}
    if fresh:
        msg["fresh"] = True
    return msg


def leave(*, hidden: bool = False) -> dict[str, Any]:
    msg: dict[str, Any] = {"t": "leave"}
    if hidden:
        msg["hidden"] = True
    return msg


def answer(qid: str, *, text: str | None = None, image: str | None = None, audio: str | None = None) -> dict[str, Any]:
    msg: dict[str, Any] = {"t": "answer", "qid": qid}
    if text is not None:
        msg["text"] = text
    if image is not None:
        msg["image"] = image
    if audio is not None:
        msg["audio"] = audio
    return msg


def skip(qid: str) -> dict[str, Any]:
    return {"t": "skip", "qid": qid}


def rate(qid: str, value: str = "up") -> dict[str, Any]:
    return {"t": "rate", "qid": qid, "v": value}


def report(qid: str, reason: str) -> dict[str, Any]:
    return {"t": "report", "qid": qid, "reason": reason}


def set_name(name: str) -> dict[str, Any]:
    return {"t": "setName", "name": name}
