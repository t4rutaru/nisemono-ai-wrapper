import threading
import time

import pytest

from nisemono.client import NisemonoClient
from nisemono.errors import AskFailed, ConnectionFailed, NisemonoError
from nisemono.models import Answer


def make_client() -> NisemonoClient:
    return NisemonoClient(device_id="dtest")


def test_dispatch_routes_ask_messages_while_asking():
    client = make_client()
    client._ask_lock.acquire()
    try:
        client._dispatch({"t": "answer", "qid": "q1", "text": "hi"})
        assert client._ask_q.get_nowait()["t"] == "answer"
    finally:
        client._ask_lock.release()


def test_dispatch_routes_prompt_to_question_queue():
    client = make_client()
    client._dispatch({"t": "prompt", "qid": "q1", "text": "why?", "reward": 1})
    question = client.next_question(timeout=0.1)
    assert question is not None
    assert question.qid == "q1"


def test_ask_rejects_unknown_mode():
    client = make_client()
    with pytest.raises(ValueError):
        client.ask("hi", mode="nope")


def test_ask_rejects_concurrent_asks(monkeypatch):
    client = make_client()
    monkeypatch.setattr(client, "_ensure_connected", lambda: None)
    client._ask_lock.acquire()
    try:
        with pytest.raises(NisemonoError):
            client.ask("hi")
    finally:
        client._ask_lock.release()


def test_ask_retries_connection_loss_and_resumes(monkeypatch):
    client = make_client()
    monkeypatch.setattr(client, "_ensure_connected", lambda: None)
    monkeypatch.setattr(client, "connect", lambda timeout=None: None)
    calls = []

    def fake_ask_once(text, mode, timeout, on_event, holder):
        calls.append(holder[0])
        if len(calls) == 1:
            holder[0] = "q1"  # server registered the question before the drop
            raise ConnectionFailed("boom")
        return Answer(qid="q1", text="ok")

    monkeypatch.setattr(client, "_ask_once", fake_ask_once)
    answer = client.ask("hi", retries=1)
    assert answer.text == "ok"
    assert calls == [None, "q1"]  # second attempt reattaches to the same question


def test_ask_gives_up_after_retries(monkeypatch):
    client = make_client()
    monkeypatch.setattr(client, "_ensure_connected", lambda: None)
    monkeypatch.setattr(client, "connect", lambda timeout=None: None)

    def always_drop(text, mode, timeout, on_event, holder):
        raise ConnectionFailed("boom")

    monkeypatch.setattr(client, "_ask_once", always_drop)
    with pytest.raises(ConnectionFailed):
        client.ask("hi", retries=1)


def test_ask_failed_is_not_retried(monkeypatch):
    client = make_client()
    monkeypatch.setattr(client, "_ensure_connected", lambda: None)
    calls = []

    def reject(text, mode, timeout, on_event, holder):
        calls.append(1)
        raise AskFailed("ng", "credit")

    monkeypatch.setattr(client, "_ask_once", reject)
    with pytest.raises(AskFailed):
        client.ask("hi", retries=5)
    assert calls == [1]


def test_close_wakes_next_question():
    client = make_client()
    result = {}

    def waiter():
        try:
            client.next_question()
        except ConnectionFailed as exc:
            result["err"] = exc

    thread = threading.Thread(target=waiter)
    thread.start()
    time.sleep(0.1)
    client.close()
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert "err" in result
