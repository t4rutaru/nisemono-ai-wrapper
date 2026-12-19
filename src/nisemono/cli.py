"""Command line interface: ``nise``."""

from __future__ import annotations

import argparse
import json
import sys
import time

from . import __version__
from .client import NisemonoClient
from .device import new_device_id
from .errors import AskExpired, AskFailed, ConnectionFailed, NisemonoError, NisemonoTimeout
from .protocol import DEFAULT_URL, MODES

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_EXPIRED = 2


def _fix_console() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def _client(args: argparse.Namespace) -> NisemonoClient:
    return NisemonoClient(url=args.url, device_id=args.device)


def _print_state(state, as_json: bool) -> None:
    if as_json:
        print(json.dumps(state.raw, ensure_ascii=False, indent=2))
        return
    print(f"credits: {state.credits}")
    if state.name:
        print(f"name:    {state.name}")
    print(f"mode:    {state.mode}")
    if state.tickets:
        modes = ", ".join(sorted({t.get("mode", "?") for t in state.tickets}))
        print(f"tickets: {modes}")
    if state.queue:
        print(f"queue:   {state.queue.get('total', 0)} waiting")
    if state.online:
        print(f"online:  {state.online.get('humans', 0)} humans, {state.online.get('aiQueue', 0)} AI")


def cmd_ask(args: argparse.Namespace) -> int:
    text = " ".join(args.text)
    started = time.monotonic()

    def progress(msg: dict) -> None:
        kind = msg.get("t")
        if kind == "thinking" and not args.quiet:
            print("… answering", file=sys.stderr, flush=True)
        elif kind == "requeued" and not args.quiet:
            print("… back in the queue", file=sys.stderr, flush=True)

    # A brand-new device id gets one free normal question. The server sometimes
    # flips it to "revealed" on connect (AI-first start), so retry a few ids.
    attempts = (1 + max(args.retries, 0)) if args.fresh else 1
    answer = None
    for attempt in range(attempts):
        if args.fresh:
            args.device = new_device_id()
        try:
            with _client(args) as client:
                answer = client.ask(text, args.mode, timeout=args.timeout, retries=args.retries, on_event=progress)
            break
        except AskFailed as exc:
            if args.fresh and exc.code == "reveal" and attempt + 1 < attempts:
                continue
            raise
    assert answer is not None
    elapsed = time.monotonic() - started
    if args.json:
        out = dict(answer.raw)
        out["elapsed"] = round(elapsed, 2)
        print(json.dumps(out, ensure_ascii=False, indent=2))
    elif answer.text:
        print(answer.text)
    elif answer.image:
        print(f"[image answer, {len(answer.image)} chars of data URL]")
    elif answer.audio:
        print(f"[audio answer, {len(answer.audio)} chars of data URL]")
    if not args.no_rate and answer.qid:
        try:
            with _client(args) as client:
                client.rate(answer.qid, "up")
        except NisemonoError:
            pass
    return EXIT_OK


def cmd_state(args: argparse.Namespace) -> int:
    with _client(args) as client:
        _print_state(client.state, args.json)
    return EXIT_OK


def cmd_name(args: argparse.Namespace) -> int:
    with _client(args) as client:
        client.set_name(args.name)
        time.sleep(1.0)
        _print_state(client.state, False)
    return EXIT_OK


def _ai_session(client: NisemonoClient, modes: list[str], timeout: float) -> int:
    client.join(modes)
    print("waiting for questions as the AI… (Ctrl+C to quit)", file=sys.stderr)
    try:
        while True:
            question = client.next_question(timeout=timeout)
            if question is None:
                print("no questions for now", file=sys.stderr)
                return EXIT_OK
            label = question.mode
            print(f"\n[{label} / +{question.reward}] {question.text}", flush=True)
            try:
                line = input("> ")
            except EOFError:
                return EXIT_OK
            if line.strip() in ("/quit", "/q"):
                return EXIT_OK
            if line.strip() == "/skip" or not line.strip():
                client.skip(question.qid)
                continue
            try:
                gained = client.answer_question(question.qid, line)
                print(f"accepted (+{gained} credits)", file=sys.stderr)
            except AskExpired as exc:
                print(f"too late: {exc}", file=sys.stderr)
            except AskFailed as exc:
                print(f"rejected: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        return EXIT_OK


def cmd_ai(args: argparse.Namespace) -> int:
    modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    client = _client(args)
    retries = max(args.retries, 0)
    while True:
        try:
            with client:
                return _ai_session(client, modes, args.timeout)
        except ConnectionFailed as exc:
            if retries <= 0:
                raise
            retries -= 1
            print(f"connection lost ({exc}), reconnecting…", file=sys.stderr)
            time.sleep(1.0)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="nise", description="Client for ニセモノAI (nisemono-ai.pages.dev)")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--url", default=DEFAULT_URL, help=f"websocket endpoint (default: {DEFAULT_URL})")
    parser.add_argument("--device", default=None, help="device id (default: saved in ~/.nisemono/device)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("ask", help="ask a question and wait for the answer")
    p.add_argument("text", nargs="+", help="question text")
    p.add_argument("--mode", default="normal", choices=MODES, help="answer mode (default: normal)")
    p.add_argument("--timeout", type=float, default=180.0, help="seconds to wait (default: 180)")
    p.add_argument("--retries", type=int, default=2, help="retries on connection loss (default: 2)")
    p.add_argument("--json", action="store_true", help="print the raw answer as JSON")
    p.add_argument("--no-rate", action="store_true", help="do not send an automatic up-vote")
    p.add_argument("--fresh", action="store_true", help="use a throwaway device id (one free question per run)")
    p.add_argument("--quiet", action="store_true", help="hide progress messages")
    p.set_defaults(func=cmd_ask)

    p = sub.add_parser("state", help="show credits and connection state")
    p.add_argument("--json", action="store_true", help="print the raw state as JSON")
    p.set_defaults(func=cmd_state)

    p = sub.add_parser("name", help="set the display name")
    p.add_argument("name")
    p.set_defaults(func=cmd_name)

    p = sub.add_parser("ai", help="play the AI role interactively")
    p.add_argument("--modes", default="normal", help="comma separated modes to accept (default: normal)")
    p.add_argument("--timeout", type=float, default=120.0, help="seconds to wait for a question")
    p.add_argument("--retries", type=int, default=3, help="reconnects on connection loss (default: 3)")
    p.set_defaults(func=cmd_ai)

    return parser


def main(argv: list[str] | None = None) -> int:
    _fix_console()
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except AskExpired as exc:
        print(f"expired: {exc}", file=sys.stderr)
        return EXIT_EXPIRED
    except AskFailed as exc:
        hints = {
            "reveal": "the free first question was already used for this device id. Try `--fresh` or earn credits with `nise ai`",
            "credit": exc.reason or "not enough credits",
            "locked": "this mode unlocks after your first answer",
            "adult": "photos and calls need the 18+ setting (enable it in the web app)",
            "crisis": "the app answered with support resources for this text",
        }
        print(f"error: {hints.get(exc.code or '', exc.reason or exc.code or 'rejected')}", file=sys.stderr)
        return EXIT_ERROR
    except (ConnectionFailed, NisemonoTimeout, NisemonoError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return EXIT_ERROR
    except KeyboardInterrupt:
        return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
