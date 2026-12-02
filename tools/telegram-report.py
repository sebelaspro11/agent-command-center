#!/usr/bin/env python3
"""Send a case report to a Telegram channel through the Bot API.

    tools/telegram-report.py --check                 # verify token + channel access
    tools/telegram-report.py --dry-run               # show what would be sent
    tools/telegram-report.py                         # send the newest report
    tools/telegram-report.py --case MY-LEAK-2026
    tools/telegram-report.py --as-text               # message chunks instead of a .md file
    tools/telegram-report.py --watch 30 --send-now   # push whenever a report changes

The token is never accepted on the command line (it would land in shell history
and `ps`). Put it in the environment or in a private file:

    mkdir -p ~/.config/osint-intelligence && chmod 700 ~/.config/osint-intelligence
    cat > ~/.config/osint-intelligence/telegram.env <<'EOF'
    TELEGRAM_BOT_TOKEN=123456:AA...
    TELEGRAM_CHAT_ID=@your_channel
    EOF
    chmod 600 ~/.config/osint-intelligence/telegram.env

The bot must be an administrator of the channel before it can post to it.

Publication note: the reports are marked INTERNAL / human-review-required. A
Telegram channel is a third-party service, so sending a report publishes it
outside this machine. Do that only for a channel cleared to receive it.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import report_lib  # noqa: E402

DEFAULT_API_ROOT = "https://api.telegram.org"
API_ROOT = f"{DEFAULT_API_ROOT}/bot{{token}}/{{method}}"
CONFIG_PATH = Path.home() / ".config" / "osint-intelligence" / "telegram.env"
CAPTION_LIMIT = 1024
CHUNK_LIMIT = 3900


def load_config(path: Path = CONFIG_PATH) -> dict[str, str]:
    """KEY=VALUE lines, no shell evaluation. Existing env wins."""
    values: dict[str, str] = {}
    if path.is_file():
        mode = path.stat().st_mode & 0o777
        if mode & 0o077:
            print(
                f"warning: {path} is readable by others (mode {mode:o}); chmod 600 it",
                file=sys.stderr,
            )
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, value = line.split("=", 1)
            values[key.strip()] = value.strip().strip("'\"")
    for key in ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID"):
        if os.environ.get(key):
            values[key] = os.environ[key].strip()
    return values


def redact(text: str, secret: str | None) -> str:
    if secret:
        text = text.replace(secret, "***")
    return text


def api(token: str, method: str, data: dict | None = None,
        files: dict | None = None) -> dict:
    """One Bot API call. Raises RuntimeError with Telegram's own description."""
    url = API_ROOT.format(token=token, method=method)

    if files:
        boundary = f"----osint{uuid.uuid4().hex}"
        body = bytearray()
        for name, value in (data or {}).items():
            body += f"--{boundary}\r\n".encode()
            body += f'Content-Disposition: form-data; name="{name}"\r\n\r\n'.encode()
            body += str(value).encode("utf-8") + b"\r\n"
        for name, (filename, payload, ctype) in files.items():
            body += f"--{boundary}\r\n".encode()
            body += (
                f'Content-Disposition: form-data; name="{name}"; '
                f'filename="{filename}"\r\n'
            ).encode()
            body += f"Content-Type: {ctype}\r\n\r\n".encode()
            body += payload + b"\r\n"
        body += f"--{boundary}--\r\n".encode()
        request = urllib.request.Request(
            url, data=bytes(body), method="POST",
            headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        )
    elif data is not None:
        request = urllib.request.Request(
            url, data=json.dumps(data).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json"},
        )
    else:
        request = urllib.request.Request(url, method="GET")

    try:
        with urllib.request.urlopen(request, timeout=45) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            payload = json.loads(exc.read().decode("utf-8"))
            description = payload.get("description", str(exc))
        except Exception:
            description = str(exc)
        raise RuntimeError(f"{method}: HTTP {exc.code} — {description}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"{method}: network error — {exc.reason}") from exc

    if not payload.get("ok"):
        raise RuntimeError(f"{method}: {payload.get('description', 'not ok')}")
    return payload


def build_caption(report: Path, markdown: str, as_text: bool = False) -> str:
    case = report_lib.case_of(report)
    title = report_lib.title_of(markdown)
    updated = datetime.fromtimestamp(report.stat().st_mtime, tz=timezone.utc)
    lines = markdown.count("\n") + 1
    delivery = "Full report sent as text messages." if as_text else "Full report attached (.md)."
    caption = (
        f"{case} — {title}\n"
        f"Updated {updated:%Y-%m-%d %H:%M} UTC · {lines} lines · {len(markdown):,} chars\n"
        f"{delivery}"
    )
    return caption[:CAPTION_LIMIT]


def chunks(markdown: str, limit: int = CHUNK_LIMIT) -> list[str]:
    """Split on paragraph boundaries without cutting a paragraph if avoidable."""
    parts = markdown.split("\n\n")
    out: list[str] = []
    current = ""
    for part in parts:
        candidate = f"{current}\n\n{part}" if current else part
        if len(candidate) <= limit:
            current = candidate
            continue
        if current:
            out.append(current)
        while len(part) > limit:
            out.append(part[:limit])
            part = part[limit:]
        current = part
    if current:
        out.append(current)
    return out


def send_report(token: str, chat_id: str, report: Path, as_text: bool,
                dry_run: bool) -> None:
    markdown = report_lib.read_report(report)
    caption = build_caption(report, markdown, as_text=as_text)

    if dry_run:
        print("[dry-run] no request sent")
        print(f"  chat    : {chat_id}")
        print(f"  report  : {report} ({len(markdown):,} chars)")
        print(f"  mode    : {'text chunks' if as_text else 'document'}")
        if as_text:
            print(f"  chunks  : {len(chunks(markdown))}")
        print("  caption :")
        for line in caption.splitlines():
            print(f"    {line}")
        return

    if as_text:
        total = len(chunks(markdown))
        for index, chunk in enumerate(chunks(markdown), start=1):
            header = f"[{index}/{total}] " if total > 1 else ""
            result = api(token, "sendMessage", data={
                "chat_id": chat_id,
                "text": header + chunk,
                "disable_web_page_preview": True,
            })
            message = result.get("result", {})
            print(f"sent chunk {index}/{total} (message_id {message.get('message_id')})")
        return

    result = api(token, "sendDocument",
                 data={"chat_id": chat_id, "caption": caption},
                 files={"document": (report.name, markdown.encode("utf-8"),
                                     "text/markdown")})
    message = result.get("result", {})
    print(
        f"sent {report.name} to {chat_id} "
        f"(message_id {message.get('message_id')}, {len(markdown):,} chars)"
    )


def cmd_check(token: str, chat_id: str | None) -> int:
    me = api(token, "getMe")["result"]
    print(f"token ok    : @{me.get('username')} (id {me.get('id')})")
    if not chat_id:
        print("channel     : not configured (set TELEGRAM_CHAT_ID or pass --chat-id)")
        return 0
    chat = api(token, "getChat", {"chat_id": chat_id})["result"]
    title = chat.get("title") or chat.get("username") or chat.get("id")
    print(f"channel ok  : {title} ({chat.get('type')}, id {chat.get('id')})")

    # A very easy mistake: putting the bot's own @username in TELEGRAM_CHAT_ID.
    # getChat resolves it happily, then every send fails with 403
    # "the bot can't send messages to the bot".
    if chat.get("id") == me.get("id"):
        print()
        print("PROBLEM     : that is this bot's own id, not a channel or a chat.")
        print("              Sending would fail with 403.")
        print("              Add the bot to the channel as an administrator with")
        print("              'Post messages', then run --discover to get the real id.")
        return 1

    member = api(token, "getChatMember",
                 {"chat_id": chat_id, "user_id": me.get("id")})["result"]
    status = member.get("status")
    print(f"bot status  : {status} (can_post_messages: "
          f"{member.get('can_post_messages', 'n/a')})")

    if chat.get("type") == "channel" and status != "administrator":
        print()
        print("PROBLEM     : the bot is not an administrator of this channel.")
        print("              A channel post needs 'Post messages' admin rights.")
        return 1
    return 0


def cmd_watch(token: str, chat_id: str, case: str | None, as_text: bool,
              interval: int, send_now: bool) -> int:
    last_key: tuple[str, int] | None = None
    if not send_now:
        try:
            current = report_lib.resolve_report(case=case)
            last_key = (str(current), current.stat().st_mtime_ns)
            print(f"watching from: {current} (already on disk, not re-sent)")
        except report_lib.ReportError:
            print("watching: no report yet")

    print(f"watching every {interval}s for a new or rewritten report; Ctrl-C to stop")
    while True:
        try:
            report = report_lib.resolve_report(case=case)
            key = (str(report), report.stat().st_mtime_ns)
            if key != last_key:
                send_report(token, chat_id, report, as_text, dry_run=False)
                last_key = key
        except report_lib.ReportError as exc:
            print(f"waiting: {exc}", file=sys.stderr)
        except RuntimeError as exc:
            print(f"send failed: {redact(str(exc), token)}", file=sys.stderr)
        except KeyboardInterrupt:
            print("\nstopped")
            return 0
        try:
            time.sleep(interval)
        except KeyboardInterrupt:
            print("\nstopped")
            return 0


def cmd_discover(token: str) -> int:
    """Print every chat this bot can see, with the id to put in the config.

    Telegram only tells a bot about chats it has already met, so the bot must be
    added to the channel (or messaged) before anything appears here.
    """
    payload = api(token, "getUpdates", {"limit": 100, "allowed_updates": json.dumps(
        ["message", "channel_post", "my_chat_member", "edited_message"])})
    updates = payload.get("result", [])

    found: dict[int, tuple[str, str]] = {}
    for update in updates:
        for key in ("message", "channel_post", "edited_message"):
            chat = (update.get(key) or {}).get("chat")
            if chat:
                found[chat["id"]] = (
                    chat.get("type", "?"),
                    chat.get("title") or chat.get("username") or chat.get("first_name") or "?",
                )
        change = update.get("my_chat_member")
        if change:
            chat = change.get("chat") or {}
            status = (change.get("new_chat_member") or {}).get("status")
            found[chat.get("id")] = (
                f"{chat.get('type', '?')} (bot {status})",
                chat.get("title") or chat.get("username") or "?",
            )

    if not found:
        print("no chats yet. Telegram only reveals chats the bot already belongs to:")
        print("  1. create the channel (or open the existing one)")
        print("  2. Channel -> Administrators -> Add Administrator -> your bot")
        print("     enable 'Post messages', then save")
        print("  3. run this command again")
        print()
        print("for a private chat instead: open the bot, press Start, then rerun.")
        return 1

    print("chats this bot can see:")
    for chat_id, (kind, title) in sorted(found.items()):
        print(f"  {chat_id:<18} {kind:<28} {title}")

    channels = [(cid, t) for cid, (kind, t) in found.items() if "channel" in kind]
    if channels:
        best = channels[0][0]
        print()
        print("put this line in the config file:")
        print(f"  TELEGRAM_CHAT_ID={best}")
    else:
        print()
        print("no channel among them. Add the bot to the channel as an")
        print("administrator with 'Post messages', then rerun this command.")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Send an OSINT case report to a Telegram channel.")
    parser.add_argument("--case", help="pin to one case directory (default: newest report)")
    parser.add_argument("--file", help="send one specific Markdown file")
    parser.add_argument("--chat-id", help="channel/@username or numeric id (default: TELEGRAM_CHAT_ID)")
    parser.add_argument("--check", action="store_true", help="verify token and channel, send nothing")
    parser.add_argument("--discover", action="store_true",
                        help="list the chats the bot belongs to and print the chat id to use")
    parser.add_argument("--dry-run", action="store_true", help="print the plan, send nothing")
    parser.add_argument("--as-text", action="store_true",
                        help="send message chunks instead of a .md document")
    parser.add_argument("--watch", type=int, metavar="SECONDS",
                        help="keep running and send whenever the report changes")
    parser.add_argument("--send-now", action="store_true",
                        help="with --watch, send the current report immediately")
    parser.add_argument("--config", default=str(CONFIG_PATH),
                        help=f"env file (default {CONFIG_PATH})")
    parser.add_argument("--api-root", default=DEFAULT_API_ROOT,
                        help="Bot API base URL (default api.telegram.org; point it "
                             "at a local mock to test delivery without posting)")
    args = parser.parse_args(argv)

    # Tests aim this at a local mock. It only changes where the call goes, never
    # whether the token is required or redacted.
    global API_ROOT
    API_ROOT = f"{args.api_root.rstrip('/')}/bot{{token}}/{{method}}"

    config = load_config(Path(args.config).expanduser())
    token = config.get("TELEGRAM_BOT_TOKEN", "")
    chat_id = args.chat_id or config.get("TELEGRAM_CHAT_ID", "")

    if args.dry_run:
        try:
            report = report_lib.resolve_report(case=args.case, path=args.file)
        except report_lib.ReportError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        send_report(token or "dry-run", chat_id or "<TELEGRAM_CHAT_ID>",
                    report, args.as_text, dry_run=True)
        return 0

    if not token:
        print(
            "error: no bot token. Set TELEGRAM_BOT_TOKEN or write it to\n"
            f"       {CONFIG_PATH}\n"
            "       (see the docstring at the top of this file)",
            file=sys.stderr,
        )
        return 2

    try:
        if args.discover:
            return cmd_discover(token)

        if args.check:
            return cmd_check(token, chat_id or None)

        if not chat_id:
            print("error: no chat id. Set TELEGRAM_CHAT_ID, pass --chat-id, or use --check.",
                  file=sys.stderr)
            return 2

        if args.watch:
            interval = max(5, args.watch)
            return cmd_watch(token, chat_id, args.case, args.as_text,
                             interval, args.send_now)

        report = report_lib.resolve_report(case=args.case, path=args.file)
        send_report(token, chat_id, report, args.as_text, dry_run=False)
        return 0

    except report_lib.ReportError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except RuntimeError as exc:
        print(f"error: {redact(str(exc), token)}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nstopped")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
