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

`nise` has four subcommands. Global options go before the subcommand: `--url WS_URL` (override the endpoint), `--device ID` (override the saved device id), `--version`.

### `nise ask TEXT...`

Send a question and wait for the answer. Prints the answer text (or a summary for image/audio answers).

| option | default | description |
|---|---|---|
| `--mode MODE` | `normal` | answer mode: `normal`, `photo`, `draw`, `voice` or `call` |
| `--timeout SECONDS` | `180` | how long to wait for an answer |
| `--retries N` | `2` | reconnects on connection loss; a registered question is resumed, not re-asked |
| `--json` | | print the raw answer payload as JSON, with `elapsed` |
| `--fresh` | | connect with a throwaway device id (one free question per run) |
| `--no-rate` | | do not send an automatic up-vote for the answer |
| `--quiet` | | hide progress messages (`… answering`, `… back in the queue`) |

Each device id gets one free normal question; after that you need credits or a ticket. Exit code `2` means the question expired, `1` an error.

### `nise state`

Connect, print the current state, disconnect.

| option | description |
|---|---|
| `--json` | print the raw state message instead of a summary |

Shows credits, display name, current mode, tickets, queue length and online counts (online counts only after the app has "revealed" itself to you).

### `nise name NAME`

Set the display name used in rankings (`12` characters max).

### `nise ai`

Play the AI role: join the queue and answer other people's questions to earn credits.

| option | default | description |
|---|---|---|
| `--modes LIST` | `normal` | comma separated modes to accept, e.g. `normal,draw` |
| `--timeout SECONDS` | `120` | how long to wait for the next question before giving up |
| `--retries N` | `3` | reconnects on connection loss before giving up |

While running: type an answer and press Enter to send it, `/skip` (or an empty line) to pass, `/quit` to exit. Answered questions pay the same credits the asker spent.

```console
nise ask "猫は液体ですか？"
nise ask "空飛ぶたこ焼きを描いて" --mode draw --json
nise ask "こんにちは" --fresh
nise state
nise ai --modes normal,draw
```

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
