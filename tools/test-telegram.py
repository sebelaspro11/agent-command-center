#!/usr/bin/env python3
"""End-to-end test for tools/telegram-report.py against a local mock Bot API.

No Telegram account, token or network access is needed, and nothing is posted
to a real channel. A local HTTP server stands in for api.telegram.org, so the
sender's real code path runs: config loading, token redaction, --check, the
multipart sendDocument upload, the --as-text chunking and every error branch.

    python3 tools/test-telegram.py

Exit code 0 means every assertion passed.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parent
SENDER = TOOLS / "telegram-report.py"

TOKEN = "123456789:AAFakeTokenForTestsOnly_notARealSecret"
CHANNEL = "-1001234567890"

# Every request the mock saw: (method, headers, body bytes)
REQUESTS: list[tuple[str, dict, bytes]] = []


class MockBotAPI(BaseHTTPRequestHandler):
    """The handful of Bot API methods the sender calls, with fixed answers."""

    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # keep the test output clean
        return

    def _reply(self, payload: dict, code: int = 200) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _record(self) -> bytes:
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        REQUESTS.append((self.command, dict(self.headers), body))
        return body

    def _dispatch(self, method: str) -> None:
        """Answer by method name. The sender may use GET or POST for the same
        method (it POSTs when it has a body), so both verbs route here."""
        if method == "getMe":
            self._reply({"ok": True, "result": {
                "id": 42, "is_bot": True, "username": "osint_test_bot",
                "first_name": "OSINT Test",
            }})
        elif method == "getChat":
            if "/botselfbot:" in self.path:
                # what real Telegram does when the bot's own @username is used
                self._reply({"ok": True, "result": {
                    "id": 42, "username": "osint_test_bot", "type": "private",
                }})
            else:
                self._reply({"ok": True, "result": {
                    "id": int(CHANNEL), "title": "OSINT Test Channel", "type": "channel",
                }})
        elif method == "getChatMember":
            self._reply({"ok": True, "result": {
                "status": "administrator", "can_post_messages": True,
            }})
        elif method == "sendDocument":
            self._reply({"ok": True, "result": {"message_id": 101}})
        elif method == "sendMessage":
            self._reply({"ok": True, "result": {"message_id": 102}})
        elif method == "getUpdates":
            if self.path.startswith("/botemptybot/"):
                self._reply({"ok": True, "result": []})
            else:
                self._reply({"ok": True, "result": [
                    {"update_id": 1, "my_chat_member": {
                        "chat": {"id": int(CHANNEL), "type": "channel",
                                 "title": "OSINT Test Channel"},
                        "new_chat_member": {"status": "administrator"},
                    }},
                    {"update_id": 2, "message": {
                        "chat": {"id": 555, "type": "private", "first_name": "Analyst"},
                    }},
                ]})
        else:
            self._reply({"ok": False, "description": "Not Found"}, 404)

    def do_GET(self) -> None:  # noqa: N802 - BaseHTTPRequestHandler API
        self._record()
        self._dispatch(self.path.rsplit("/", 1)[-1].split("?")[0])

    def do_POST(self) -> None:  # noqa: N802
        self._record()
        if self.path.startswith("/botbadtoken/"):
            self._reply({"ok": False, "description": "Unauthorized"}, 401)
            return
        self._dispatch(self.path.rsplit("/", 1)[-1].split("?")[0])


class TelegramDeliveryTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), MockBotAPI)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

        cls.tmp = tempfile.TemporaryDirectory()
        cls.env = Path(cls.tmp.name) / "telegram.env"
        cls.env.write_text(
            f"TELEGRAM_BOT_TOKEN={TOKEN}\nTELEGRAM_CHAT_ID={CHANNEL}\n",
            encoding="utf-8",
        )
        cls.env.chmod(0o600)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()
        cls.server.server_close()
        cls.tmp.cleanup()

    # ---- helpers ---------------------------------------------------------

    def run_sender(self, *args: str, env_file: Path | None = None) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, str(SENDER),
             "--api-root", f"http://127.0.0.1:{self.port}",
             "--config", str(env_file or self.env), *args],
            capture_output=True, text=True, timeout=60,
        )

    def newest_report(self) -> Path:
        reports = sorted((WORKSPACE / "cases").glob("*/reports/*.md"),
                         key=lambda p: p.stat().st_mtime, reverse=True)
        self.assertTrue(reports, "no report on disk to test with")
        return reports[0]

    def assert_secret_never_leaks(self, result: subprocess.CompletedProcess) -> None:
        self.assertNotIn(TOKEN, result.stdout)
        self.assertNotIn(TOKEN, result.stderr)

    # ---- checks ----------------------------------------------------------

    def test_check_reports_token_channel_and_admin_rights(self):
        REQUESTS.clear()
        result = self.run_sender("--check")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("@osint_test_bot", result.stdout)
        self.assertIn("OSINT Test Channel", result.stdout)
        self.assertIn("channel", result.stdout)
        self.assertIn("administrator", result.stdout)
        self.assertIn("can_post_messages: True", result.stdout)
        self.assert_secret_never_leaks(result)

    def test_dry_run_sends_nothing(self):
        REQUESTS.clear()
        result = self.run_sender("--dry-run")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("[dry-run] no request sent", result.stdout)
        self.assertEqual(REQUESTS, [], "dry-run must not touch the network")

    def test_send_document_uploads_the_report_with_a_caption(self):
        REQUESTS.clear()
        report = self.newest_report()
        result = self.run_sender()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sent", result.stdout)
        self.assertIn(report.name, result.stdout)

        sends = [r for r in REQUESTS if r[0] == "POST"]
        self.assertEqual(len(sends), 1, f"expected one POST, saw {len(sends)}")
        _, headers, body = sends[0]
        self.assertIn("multipart/form-data", headers.get("Content-Type", ""))
        self.assertIn(report.name.encode(), body)
        self.assertIn(b'name="caption"', body)
        self.assertIn(b"Full report attached", body)
        self.assertIn(b'name="document"', body)
        self.assertIn(b"text/markdown", body)
        # the file's own bytes must be inside the upload, not just its name
        head = report.read_bytes()[:200]
        self.assertIn(head, body)
        self.assert_secret_never_leaks(result)

    def test_as_text_sends_chunks_not_a_file(self):
        REQUESTS.clear()
        result = self.run_sender("--as-text")
        self.assertEqual(result.returncode, 0, result.stderr)
        posts = [r for r in REQUESTS if r[0] == "POST"]
        self.assertGreaterEqual(len(posts), 1)
        self.assertNotIn("sendDocument", " ".join(r[0] for r in REQUESTS))
        for _, headers, body in posts:
            self.assertIn("application/json", headers.get("Content-Type", ""))
            payload = json.loads(body)
            self.assertEqual(str(payload["chat_id"]), CHANNEL)
            self.assertLessEqual(len(payload["text"]), 3900)
        self.assert_secret_never_leaks(result)

    def test_bad_token_fails_cleanly_and_is_not_printed(self):
        bad = Path(self.tmp.name) / "bad.env"
        bad.write_text("TELEGRAM_BOT_TOKEN=badtoken\nTELEGRAM_CHAT_ID=@x\n",
                       encoding="utf-8")
        bad.chmod(0o600)
        result = self.run_sender("--check", env_file=bad)
        self.assertEqual(result.returncode, 1)
        self.assertIn("error:", result.stderr)
        self.assertNotIn("badtoken", result.stderr)

    def test_missing_token_exits_two_with_instructions(self):
        empty = Path(self.tmp.name) / "empty.env"
        empty.write_text("TELEGRAM_CHAT_ID=@x\n", encoding="utf-8")
        empty.chmod(0o600)
        result = self.run_sender("--check", env_file=empty)
        self.assertEqual(result.returncode, 2)
        self.assertIn("no bot token", result.stderr)
        self.assertIn("telegram.env", result.stderr)

    def test_check_rejects_the_bots_own_id_as_the_chat(self):
        # A bot whose getChat resolves its own @username to its own id, which is
        # what real Telegram does and what the live config here ran into.
        selfbot = Path(self.tmp.name) / "selfbot.env"
        selfbot.write_text("TELEGRAM_BOT_TOKEN=selfbot:AAnotreal\n"
                           "TELEGRAM_CHAT_ID=@selfbot\n", encoding="utf-8")
        selfbot.chmod(0o600)
        result = self.run_sender("--check", env_file=selfbot)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("PROBLEM", result.stdout)
        self.assertIn("own id, not a channel", result.stdout)
        self.assertIn("Sending would fail with 403", result.stdout)
        self.assertIn("--discover", result.stdout)

    def test_discover_lists_chats_and_suggests_the_channel(self):
        result = self.run_sender("--discover")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("OSINT Test Channel", result.stdout)
        self.assertIn("Analyst", result.stdout)
        self.assertIn(f"TELEGRAM_CHAT_ID={CHANNEL}", result.stdout)
        self.assert_secret_never_leaks(result)

    def test_discover_explains_what_to_do_when_no_chats_exist(self):
        empty = Path(self.tmp.name) / "emptybot.env"
        empty.write_text("TELEGRAM_BOT_TOKEN=emptybot\nTELEGRAM_CHAT_ID=@x\n",
                         encoding="utf-8")
        empty.chmod(0o600)
        result = self.run_sender("--discover", env_file=empty)
        self.assertEqual(result.returncode, 1)
        self.assertIn("no chats yet", result.stdout)
        self.assertIn("Administrators", result.stdout)

    def test_world_readable_config_warns(self):
        loose = Path(self.tmp.name) / "loose.env"
        loose.write_text("TELEGRAM_BOT_TOKEN=x\nTELEGRAM_CHAT_ID=@x\n", encoding="utf-8")
        loose.chmod(0o644)
        result = self.run_sender("--dry-run", env_file=loose)
        self.assertIn("readable by others", result.stderr)
        self.assertRegex(result.stderr, re.compile(r"chmod 600", re.I))


if __name__ == "__main__":
    unittest.main(verbosity=2)
