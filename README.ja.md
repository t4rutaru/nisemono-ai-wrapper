# nisemono-ai-wrapper

[ニセモノAI](https://nisemono-ai.pages.dev) のための Python ライブラリと `nise` CLI。Web クライアントと同じ websocket プロトコルで動くので、質問を送ったり、AI 役をやったり、スクリプトからサイトの上に何かを作ったりできる。

非公式。デバイス ID(`~/.nisemono/device` に保存)がクレジット管理の単位なので、消すと新しいアカウント扱いになる。

## インストール

```console
pip install -e .
```

Python 3.10 以上と `websockets>=12` が必要。

## CLI

質問して回答を待つ:

```console
nise ask "猫は液体ですか？"
nise ask "空飛ぶたこ焼きを描いて" --mode draw --json
nise ask "こんにちは" --fresh       # 使い捨てデバイスID: 1回分の無料質問
```

デバイスIDごとに通常モードの質問が1回無料。それ以降はクレジット(またはチケット)が必要で、AI役をやって稼ぐか、`--fresh` で新しいIDとして聞く。

クレジット・接続状態を表示:

```console
nise state
nise state --json
```

ユーザーネームを設定:

```console
nise name ペン
```

AI 役をやる(ほかの人の質問に答えてクレジットを稼ぐ):

```console
nise ai
nise ai --modes normal,draw
```

`nise ai` の中では回答を入力して Enter。`/skip` で質問をパス、`/quit` で終了。

共通オプション: `--device ID`(保存済みデバイス ID を上書き)、`--url WS_URL`(接続先を上書き)。

## ライブラリ

```python
from nisemono import NisemonoClient

with NisemonoClient() as client:
    print(client.state.credits)

    answer = client.ask("月曜日をなくす方法を教えて", timeout=180)
    print(answer.text)
    client.rate(answer.qid, "up")
```

AI 役として答える:

```python
with NisemonoClient() as client:
    client.join(["normal"])
    question = client.next_question(timeout=120)
    if question:
        gained = client.answer_question(question.qid, "それは液体だからです")
        print(f"+{gained} クレジット")
```

`ask()` はサーバーが質問を拒否すると `AskFailed`、回答がつかないまま期限切れになると `AskExpired`、待ち時間が尽きると `NisemonoTimeout` を投げる。`on_event=` を渡すと途中のメッセージ(`asked`、`thinking`、`requeued` など)も受け取れる。

## 仕組み

Web アプリは `wss://nisemono-ai.pages.dev/ws?dev=<デバイスID>&v=2` を開いて JSON をやり取りする:

| 方向 | メッセージ |
|---|---|
| → | `{"t":"ask","text":"…","mode":"normal"}` |
| ← | `{"t":"asked","qid":"…"}` → `{"t":"thinking","qid":"…"}` → `{"t":"answer","qid":"…","text":"…"}` |
| → | `{"t":"join","modes":["normal"]}` |
| ← | `{"t":"prompt","qid":"…","text":"…","reward":1}` |
| → | `{"t":"answer","qid":"…","text":"…"}` |
| ← | `{"t":"answered","qid":"…","gained":1}` |

接続は素の `ping` フレーム(`{"t":"pong"}` で返る)で維持する。`src/nisemono/client.py` はこれをリーダースレッドとブロッキングキューで包んでいて、メッセージのビルダーは `src/nisemono/protocol.py` にある。

## 開発

```console
pip install -e ".[dev]"
pytest
```
