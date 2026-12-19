"""Threaded, synchronous client for the ニセモノAI websocket API."""

from __future__ import annotations

import queue
import threading
import time
from typing import Any, Callable, Iterable

from . import protocol
from .device import get_device_id
from .errors import AskExpired, AskFailed, ConnectionFailed, NisemonoError, NisemonoTimeout
from .models import Answer, Question, State

PING_INTERVAL = 25.0

#: Messages that belong to a question we asked.
_ASK_TYPES = frozenset({"asked", "thinking", "requeued", "answer", "expired", "askFailed"})
#: Messages that belong to a question we are answering as the AI.
_JOB_TYPES = frozenset({"answered", "answerFailed", "raceLost", "timeout", "jobGone", "autoPass", "toast"})


class NisemonoClient:
    """One websocket connection to ニセモノAI.

    Thread-safe for the usual pattern of asking from one thread while reading
    state from another.  Only one :meth:`ask` may be in flight per client.
    """

    def __init__(
        self,
        url: str = protocol.DEFAULT_URL,
        device_id: str | None = None,
        *,
        open_timeout: float = 10.0,
    ):
        self.url = url
        self.device_id = device_id or get_device_id()
        self._open_timeout = open_timeout
        self._ws: Any = None
        self._reader: threading.Thread | None = None
        self._pinger: threading.Thread | None = None
        self._closing = threading.Event()
        self._connected = threading.Event()
        self._send_lock = threading.Lock()
        self._state_cond = threading.Condition()
        self._state = State()
        self._ask_q: queue.Queue[dict[str, Any]] = queue.Queue()
        self._ask_lock = threading.Lock()
        self._prompt_q: queue.Queue[dict[str, Any] | None] = queue.Queue()
        self._job_waiters: dict[str, queue.Queue[dict[str, Any]]] = {}
        self._waiters_lock = threading.Lock()
        #: Text of the most recent ``toast`` message, if any.
        self.last_toast: str | None = None

    # ---- lifecycle ---------------------------------------------------------

    def connect(self, timeout: float | None = None) -> State:
        """Open the connection and wait for the initial state snapshot."""
        if self._ws is not None:
            return self.state
        from websockets.sync.client import connect as ws_connect

        self._closing.clear()
        try:
            ws = ws_connect(
                protocol.build_url(self.url, self.device_id),
                open_timeout=timeout or self._open_timeout,
                max_size=None,
                ping_interval=20,
                ping_timeout=20,
            )
        except Exception as exc:
            raise ConnectionFailed(f"could not connect: {exc}") from exc
        self._ws = ws
        with self._state_cond:
            self._state = State()
        self._connected.set()
        self._reader = threading.Thread(target=self._read_loop, args=(ws,), name="nisemono-reader", daemon=True)
        self._reader.start()
        self._pinger = threading.Thread(target=self._ping_loop, name="nisemono-ping", daemon=True)
        self._pinger.start()
        return self.wait_state(timeout)

    def close(self) -> None:
        """Close the connection.  Safe to call more than once."""
        self._closing.set()
        ws, self._ws = self._ws, None
        if ws is not None:
            try:
                ws.close()
            except Exception:
                pass
        self._connected.clear()
        self._wake_waiters()

    def __enter__(self) -> "NisemonoClient":
        self.connect()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    @property
    def state(self) -> State:
        with self._state_cond:
            return self._state

    def _ensure_connected(self) -> None:
        if self._ws is None:
            self.connect()

    # ---- raw io ------------------------------------------------------------

    def send(self, msg: dict[str, Any]) -> None:
        """Send one JSON message."""
        ws = self._ws
        if ws is None:
            raise ConnectionFailed("not connected")
        with self._send_lock:
            try:
                ws.send(protocol.encode(msg))
            except Exception as exc:
                raise ConnectionFailed(f"send failed: {exc}") from exc

    def _send_raw(self, data: str) -> None:
        ws = self._ws
        if ws is None:
            return
        with self._send_lock:
            ws.send(data)

    def _ping_loop(self) -> None:
        while not self._closing.wait(PING_INTERVAL):
            try:
                self._send_raw("ping")
            except Exception:
                return

    def _read_loop(self, ws: Any) -> None:
        try:
            for raw in ws:
                msg = protocol.decode(raw)
                if msg is not None:
                    self._dispatch(msg)
        except Exception:
            pass
        finally:
            if self._ws is ws:  # only the current connection may wake waiters
                self._ws = None
                self._connected.clear()
                self._closing.set()
                self._wake_waiters()

    def _wake_waiters(self) -> None:
        self._ask_q.put({"_closed": True})
        self._prompt_q.put(None)
        with self._waiters_lock:
            waiters = list(self._job_waiters.values())
        for waiter in waiters:
            waiter.put({"_closed": True})
        with self._state_cond:
            self._state_cond.notify_all()

    def _dispatch(self, msg: dict[str, Any]) -> None:
        kind = msg.get("t")
        if kind == "state":
            with self._state_cond:
                self._state = State.from_msg(msg)
                self._state_cond.notify_all()
            return
        if kind == "toast":
            self.last_toast = msg.get("text")
        qid = msg.get("qid")
        if kind == "prompt":
            with self._waiters_lock:
                self._job_waiters.setdefault(qid, queue.Queue())
            self._prompt_q.put(msg)
            return
        if kind in _ASK_TYPES and self._ask_lock.locked():
            self._ask_q.put(msg)
            return
        if kind in _JOB_TYPES and qid:
            with self._waiters_lock:
                waiter = self._job_waiters.get(qid)
            if waiter is not None:
                waiter.put(msg)

    # ---- asking ------------------------------------------------------------

    def ask(
        self,
        text: str,
        mode: str = "normal",
        *,
        timeout: float = 180.0,
        retries: int = 0,
        on_event: Callable[[dict[str, Any]], None] | None = None,
    ) -> Answer:
        """Ask a question and block until the answer arrives.

        ``retries`` is how many times a lost connection is retried.  If the
        question was already registered before the drop, the retry reattaches
        to it with ``resumeAsk`` instead of asking (and paying) again.

        ``on_event`` receives every intermediate message (``asked``,
        ``thinking``, ``requeued``…).  Raises :class:`AskFailed` if the server
        rejects the question and :class:`AskExpired` if nobody answered in time.
        """
        if mode not in protocol.MODES:
            raise ValueError(f"unknown mode: {mode!r} (expected one of {', '.join(protocol.MODES)})")
        self._ensure_connected()
        if not self._ask_lock.acquire(blocking=False):
            raise NisemonoError("another ask is already in progress")
        holder: list[str | None] = [None]  # qid, once the server assigned one
        attempt = 0
        try:
            while True:
                try:
                    return self._ask_once(text, mode, timeout, on_event, holder)
                except ConnectionFailed:
                    if attempt >= max(retries, 0):
                        raise
                    attempt += 1
                    if on_event is not None:
                        on_event({"t": "retry", "attempt": attempt, "qid": holder[0]})
                    self.connect()
        finally:
            self._ask_lock.release()

    def _ask_once(
        self,
        text: str,
        mode: str,
        timeout: float,
        on_event: Callable[[dict[str, Any]], None] | None,
        holder: list[str | None],
    ) -> Answer:
        while True:  # drop stale events from a previous attempt
            try:
                self._ask_q.get_nowait()
            except queue.Empty:
                break
        if holder[0] is not None:
            self.send({"t": "resumeAsk", "qid": holder[0]})
        else:
            self.send(protocol.ask(text, mode))
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise NisemonoTimeout("timed out waiting for an answer")
            try:
                msg = self._ask_q.get(timeout=remaining)
            except queue.Empty:
                raise NisemonoTimeout("timed out waiting for an answer") from None
            if msg.get("_closed"):
                raise ConnectionFailed("connection closed while waiting")
            if on_event is not None:
                on_event(msg)
            kind = msg.get("t")
            if kind == "asked":
                holder[0] = msg.get("qid")
            elif kind == "answer":
                return Answer.from_msg(msg)
            elif kind == "expired":
                raise AskExpired(msg.get("reason") or "", bool(msg.get("refunded")))
            elif kind == "askFailed":
                raise AskFailed(msg.get("reason") or "", msg.get("code"))

    def rate(self, qid: str, value: str = "up") -> None:
        """Rate an answer (``up`` / ``down``)."""
        self._ensure_connected()
        self.send(protocol.rate(qid, value))

    def report(self, qid: str, reason: str) -> None:
        self._ensure_connected()
        self.send(protocol.report(qid, reason))

    def set_name(self, name: str) -> None:
        self._ensure_connected()
        self.send(protocol.set_name(name))

    # ---- playing the AI role ------------------------------------------------

    def join(self, modes: Iterable[str] = ("normal",), *, fresh: bool = False) -> None:
        """Enter the queue as the AI."""
        self._ensure_connected()
        self.send(protocol.join(tuple(modes), fresh=fresh))

    def leave(self) -> None:
        self.send(protocol.leave())

    def next_question(self, timeout: float | None = None) -> Question | None:
        """Block until a question is assigned to us, or ``None`` on timeout."""
        deadline = None if timeout is None else time.monotonic() + timeout
        while True:
            if deadline is None:
                msg = self._prompt_q.get()
            else:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                try:
                    msg = self._prompt_q.get(timeout=remaining)
                except queue.Empty:
                    return None
            if msg is None:  # marker from a closed connection
                if not self.connected:
                    raise ConnectionFailed("connection closed")
                continue
            return Question.from_msg(msg)

    def answer_question(self, qid: str, text: str, *, timeout: float = 60.0) -> int:
        """Answer an assigned question.  Returns the credits gained."""
        with self._waiters_lock:
            waiter = self._job_waiters.setdefault(qid, queue.Queue())
        self.send(protocol.answer(qid, text=text))
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise NisemonoTimeout("timed out waiting for the answer to be accepted")
            try:
                msg = waiter.get(timeout=remaining)
            except queue.Empty:
                raise NisemonoTimeout("timed out waiting for the answer to be accepted") from None
            if msg.get("_closed"):
                raise ConnectionFailed("connection closed")
            kind = msg.get("t")
            if kind == "answered":
                with self._waiters_lock:
                    self._job_waiters.pop(qid, None)
                return int(msg.get("gained") or 0)
            if kind == "answerFailed":
                raise AskFailed(msg.get("reason") or "", "answerFailed")
            if kind in ("raceLost", "timeout", "jobGone", "autoPass"):
                raise AskExpired(kind)
            if kind == "toast":
                raise AskFailed(msg.get("text") or "", "toast")

    def skip(self, qid: str) -> None:
        self.send(protocol.skip(qid))

    # ---- state -------------------------------------------------------------

    def wait_state(self, timeout: float | None = None) -> State:
        """Wait until at least one state snapshot has arrived."""
        deadline = None if timeout is None else time.monotonic() + timeout
        with self._state_cond:
            while not self._state.raw:
                if self._ws is None:
                    raise ConnectionFailed("not connected")
                if deadline is None:
                    self._state_cond.wait(1.0)
                    continue
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise NisemonoTimeout("no state message from server")
                self._state_cond.wait(remaining)
            return self._state
