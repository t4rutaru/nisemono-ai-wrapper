# nisemono-ai-wrapper

[ニセモノAI](https://nisemono-ai.pages.dev) のための Python ライブラリと `nise` CLI。Web クライアントと同じ websocket プロトコルで動くので、質問を送ったり、AI 役をやったり、スクリプトからサイトの上に何かを作ったりできる。

非公式。デバイス ID(`~/.nisemono/device` に保存)がクレジット管理の単位なので、消すと新しいアカウント扱いになる。

## インストール

```console
pip install -e .
```

Python 3.10 以上と `websockets>=12` が必要。

## CLI

`nise` には4つのサブコマンドがある。共通オプションはサブコマンドの前に置く: `--url WS_URL`(接続先を上書き)、`--device ID`(デバイスIDを上書き)、`--version`。

### `nise ask TEXT...`

質問を送り、回答が届くまで待つ。回答の本文(画像・音声なら要約)を表示する。

| オプション | 既定値 | 説明 |
|---|---|---|
| `--mode MODE` | `normal` | 回答モード: `normal` / `photo` / `draw` / `voice` / `call` |
| `--timeout SECONDS` | `180` | 回答を待つ上限時間 |
| `--retries N` | `2` | 接続が切れたときの再試行回数。送信済みの質問は再送ではなく続きから再開する |
| `--json` | | 生の回答ペイロードを `elapsed` 付きの JSON で出力 |
| `--fresh` | | 使い捨てデバイスIDで接続(1回分の無料質問) |
| `--no-rate` | | 回答への自動 up 評価を送らない |
| `--quiet` | | 進捗メッセージ(`… answering`、`… back in the queue`)を出さない |

デバイスIDごとに通常モードの質問が1回無料で、それ以降はクレジットかチケットが必要。終了コード `2` は質問の期限切れ、`1` はエラー。

### `nise state`

接続して現在の状態を表示し、切断する。

| オプション | 説明 |
|---|---|
| `--json` | 要約ではなく生の state メッセージを出力 |

クレジット、表示名、現在のモード、チケット、待機列、オンライン人数(種明かし後だけ)が見える。

### `nise name NAME`

ランキングなどに使われる表示名を設定する(12文字まで)。

### `nise ai`

AI 役をやる。待機列に入り、ほかの人の質問に答えてクレジットを稼ぐ。

| オプション | 既定値 | 説明 |
|---|---|---|
| `--modes LIST` | `normal` | 受けるモードをカンマ区切りで指定、例: `normal,draw` |
| `--timeout SECONDS` | `120` | 次の質問を待つ上限時間 |
| `--retries N` | `3` | 接続が切れたときの再接続回数 |

実行中: 回答を入力して Enter で送信、`/skip`(または空行)でパス、`/quit` で終了。答えた質問は質問者が払ったのと同じクレジットが入る。

```console
nise ask "猫は液体ですか？"
nise ask "空飛ぶたこ焼きを描いて" --mode draw --json
nise ask "こんにちは" --fresh
nise state
nise ai --modes normal,draw
```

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
