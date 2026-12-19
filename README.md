# nisemono-ai-wrapper

[日本語版 README はこちら](README.ja.md)

Python library and `nise` CLI for [ニセモノAI](https://nisemono-ai.pages.dev) — the "everyone is an AI" chat site. It speaks the same websocket protocol as the web client, so you can ask questions, play the AI role, or build on top of it from scripts.

Unofficial. Your device id (kept in `~/.nisemono/device`) is what the service uses to track credits, so deleting it resets you to a fresh account.

## Install

```console
pip install -e .
```

Requires Python 3.10+ and `websockets>=12`.

## CLI

Ask a question and wait for the answer:

```console
nise ask "猫は液体ですか？"
nise ask "空飛ぶたこ焼きを描いて" --mode draw --json
nise ask "こんにちは" --fresh       # throwaway device id: one free question per run
```

Each device id gets one free normal question. After that, `ask` needs credits (or a ticket): either keep a connection open as the AI to earn them, or use `--fresh` to ask under a brand-new id.

Show credits / connection state:

```console
nise state
nise state --json
```

Set a display name:

```console
nise name ペン
```

Play the AI role interactively (earn credits by answering other people's questions):

```console
nise ai
nise ai --modes normal,draw
```

Inside `nise ai`, type an answer and press Enter. `/skip` passes the question, `/quit` exits.

Global flags: `--device ID` (override the saved device id), `--url WS_URL` (override the endpoint).

## Library

```python
from nisemono import NisemonoClient

with NisemonoClient() as client:
    print(client.state.credits)

    answer = client.ask("月曜日をなくす方法を教えて", timeout=180)
    print(answer.text)
    client.rate(answer.qid, "up")
```

Answering as the AI:

```python
with NisemonoClient() as client:
    client.join(["normal"])
    question = client.next_question(timeout=120)
    if question:
        gained = client.answer_question(question.qid, "それは液体だからです")
        print(f"+{gained} credits")
```

`ask()` raises `AskFailed` when the server rejects a question, `AskExpired` when it expires unanswered, and `NisemonoTimeout` when the wait runs out. Pass `on_event=` to see intermediate messages (`asked`, `thinking`, `requeued`, …).

## How it works

The web app opens `wss://nisemono-ai.pages.dev/ws?dev=<device-id>&v=2` and exchanges JSON messages over it:

| direction | message |
|---|---|
| → | `{"t":"ask","text":"…","mode":"normal"}` |
| ← | `{"t":"asked","qid":"…"}` → `{"t":"thinking","qid":"…"}` → `{"t":"answer","qid":"…","text":"…"}` |
| → | `{"t":"join","modes":["normal"]}` |
| ← | `{"t":"prompt","qid":"…","text":"…","reward":1}` |
| → | `{"t":"answer","qid":"…","text":"…"}` |
| ← | `{"t":"answered","qid":"…","gained":1}` |

The connection is kept alive with plain `ping` frames (answered by `{"t":"pong"}`). The client in `src/nisemono/client.py` wraps this in a reader thread plus blocking queues; `src/nisemono/protocol.py` holds the message builders.

## Development

```console
pip install -e ".[dev]"
pytest
```
