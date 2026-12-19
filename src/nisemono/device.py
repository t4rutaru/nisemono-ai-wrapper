"""Persistent device identity.

The web client keeps a random id in ``localStorage`` under ``nise.dev`` and
sends it as the ``dev`` query parameter.  Credits, tickets and settings are all
tied to it, so we keep it in a small file between runs.
"""

from __future__ import annotations

import os
import random
import time
from pathlib import Path


def _default_dir() -> Path:
    override = os.environ.get("NISEMONO_HOME")
    if override:
        return Path(override).expanduser()
    return Path.home() / ".nisemono"


def device_file() -> Path:
    return _default_dir() / "device"


def new_device_id() -> str:
    """Mimic the web client: ``d`` + base36 noise + base36 timestamp."""
    alphabet = "0123456789abcdefghijklmnopqrstuvwxyz"

    def b36(n: int) -> str:
        out = ""
        while n:
            n, r = divmod(n, 36)
            out = alphabet[r] + out
        return out or "0"

    noise = "".join(random.choice(alphabet) for _ in range(13))
    return "d" + noise + b36(int(time.time() * 1000))


def get_device_id() -> str:
    """Return the saved device id, creating it on first use.

    ``NISEMONO_DEVICE`` overrides the file without touching it.
    """
    env = os.environ.get("NISEMONO_DEVICE")
    if env:
        return env.strip()
    path = device_file()
    try:
        value = path.read_text(encoding="utf-8").strip()
        if value:
            return value
    except FileNotFoundError:
        pass
    value = new_device_id()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value + "\n", encoding="utf-8")
    return value
