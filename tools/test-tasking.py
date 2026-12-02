#!/usr/bin/env python3
"""Tests for the dashboard's web tasking endpoints, without running a real agent.

A stub `hermes` stands in for the real CLI on PATH, and the backend is started
with a throwaway workspace and token, so this exercises spawn, log capture,
status polling, concurrency refusal, timeout and cancel while spending nothing.

    python3 tools/test-tasking.py
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

WORKSPACE = Path("/data/home/osint-intelligence")
DASH = Path("/data/home/osint-intelligence-dashboard")
BACKEND = DASH / "backend"
PYTHON = BACKEND / "venv" / "bin" / "python"
TOKEN = "test-token-not-a-secret-0001"

SENDER_STUB = '''#!/usr/bin/env python3
"""Stub telegram-report.py: record argv, never post.

Exits 3 for the magic case FAILCASE so the endpoint's error path can be driven
without a real network failure.
"""
import json, os, sys

argv = sys.argv[1:]
with open(os.environ["TELEGRAM_STUB_RECORD"], "w", encoding="utf-8") as handle:
    json.dump({"argv": argv}, handle)

if "FAILCASE" in argv:
    print("stub sender: telegram said no", file=sys.stderr)
    sys.exit(3)

print("stub sender: sent")
'''


STUB = """#!/bin/sh
# Stub hermes: records argv, honours two scripted behaviours.
echo "hermes stub argv: $*"
case "$*" in
  *SLOW*) echo "sleeping"; sleep 30 ;;
  *FAIL*) echo "failing on purpose" >&2; exit 7 ;;
esac
echo "done"
exit 0
"""


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


class TaskingEndpoints(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        root = Path(cls.tmp.name)
        cls.workspace = root / "ws"
        (cls.workspace / "logs").mkdir(parents=True)
        cls.bin = root / "bin"
        cls.bin.mkdir()
        stub = cls.bin / "hermes"
        stub.write_text(STUB, encoding="utf-8")
        stub.chmod(0o755)

        # The backend shells out to WORKSPACE/tools/telegram-report.py, so a
        # stub there records the argv instead of posting anything.
        tools = cls.workspace / "tools"
        tools.mkdir(parents=True, exist_ok=True)

        # The backend renders the shared orchestration prompt from the
        # workspace, so the throwaway workspace needs the real renderer and
        # template -- copied, not stubbed, so the real contract is under test.
        import shutil as _shutil
        for name in ("lead_prompt.py", "lead-prompt.txt"):
            _shutil.copy2(WORKSPACE / "tools" / name, tools / name)

        sender = tools / "telegram-report.py"
        sender.write_text(SENDER_STUB, encoding="utf-8")
        sender.chmod(0o755)
        cls.sender_record = root / "sender-record.json"

        cls.port = free_port()
        env = {
            **os.environ,
            "PATH": f"{cls.bin}:{os.environ.get('PATH', '')}",
            "OSINT_WORKSPACE": str(cls.workspace),
            "OSINT_TASKING_TOKEN": TOKEN,
            "OSINT_TASK_TIMEOUT": "4",
            "OSINT_DASHBOARD_EVENT_FILE": str(root / "events.jsonl"),
            "TELEGRAM_STUB_RECORD": str(cls.sender_record),
            # Never let a test stop the gateway a real investigation is using.
            "OSINT_GATEWAY_RESTART": "0",
        }
        cls.proc = subprocess.Popen(
            [str(PYTHON), "-m", "uvicorn", "main:app",
             "--host", "127.0.0.1", "--port", str(cls.port)],
            cwd=str(BACKEND), env=env,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        cls.base = f"http://127.0.0.1:{cls.port}"
        for _ in range(60):
            try:
                urllib.request.urlopen(f"{cls.base}/health", timeout=1).read()
                break
            except Exception:
                time.sleep(0.25)
        else:
            cls.proc.kill()
            raise RuntimeError("backend did not start")

    @classmethod
    def tearDownClass(cls) -> None:
        cls.proc.terminate()
        try:
            cls.proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            cls.proc.kill()
        cls.tmp.cleanup()

    # ---- helpers ---------------------------------------------------------

    def call(self, method: str, path: str, body: dict | None = None,
             token: str | None = None) -> tuple[int, dict]:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(f"{self.base}{path}", data=data, method=method)
        if body is not None:
            request.add_header("Content-Type", "application/json")
        if token is not None:
            request.add_header("X-Tasking-Token", token)
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return response.status, json.loads(response.read() or b"{}")
        except urllib.error.HTTPError as exc:
            return exc.code, json.loads(exc.read() or b"{}")

    def wait_idle(self, limit: float = 20.0) -> dict:
        deadline = time.time() + limit
        while time.time() < deadline:
            _, state = self.call("GET", "/api/tasking")
            if not state.get("running"):
                return state
            time.sleep(0.2)
        self.fail("run did not finish in time")

    # ---- assertions ------------------------------------------------------

    def test_a_state_is_public_but_details_need_the_token(self):
        status, state = self.call("GET", "/api/tasking")
        self.assertEqual(status, 200)
        self.assertTrue(state["enabled"])
        self.assertNotIn(TOKEN, json.dumps(state))
        # status only: the prompt and the run log are investigation material
        self.assertFalse(state["detailed"])
        self.assertEqual(state["prompt"], "")
        self.assertEqual(state["log_tail"], [])
        self.assertIsNone(state["log"])

        status, detailed = self.call("GET", "/api/tasking", token=TOKEN)
        self.assertEqual(status, 200)
        self.assertTrue(detailed["detailed"])

    def test_b_requests_without_or_with_a_wrong_token_are_refused(self):
        status, _ = self.call("POST", "/api/tasking", {"prompt": "hello"})
        self.assertEqual(status, 401)
        status, _ = self.call("POST", "/api/tasking", {"prompt": "hello"}, token="wrong")
        self.assertEqual(status, 401)
        # and nothing started
        _, state = self.call("GET", "/api/tasking")
        self.assertFalse(state["running"])

    def test_c_a_run_starts_captures_output_and_finishes(self):
        status, payload = self.call("POST", "/api/tasking",
                                    {"prompt": "say hello"}, token=TOKEN)
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["started"])

        state = self.wait_idle()
        self.assertEqual(state["exit_code"], 0)
        self.assertFalse(state["timed_out"])
        log = (self.workspace / "logs")
        self.assertTrue(list(log.glob("web-task-*.log")), "no log file written")
        _, detailed = self.call("GET", "/api/tasking", token=TOKEN)
        self.assertTrue(any("hermes stub argv" in line for line in detailed["log_tail"]),
                        detailed["log_tail"])
        self.assertIn("say hello", detailed["prompt"])

        # the prompt and the usage path are recorded in the log header
        text = sorted(log.glob("web-task-*.log"))[-1].read_text()
        self.assertIn("say hello", text)
        self.assertIn("--usage-file", text)

    def test_d_a_second_run_is_refused_while_one_is_active(self):
        status, _ = self.call("POST", "/api/tasking", {"prompt": "SLOW"}, token=TOKEN)
        self.assertEqual(status, 200)
        try:
            status, payload = self.call("POST", "/api/tasking",
                                        {"prompt": "second"}, token=TOKEN)
            self.assertEqual(status, 409, payload)
            self.assertIn("already active", payload["detail"])
        finally:
            self.call("POST", "/api/tasking/cancel", token=TOKEN)
            self.wait_idle()

    def test_e_cancel_stops_a_running_agent(self):
        status, _ = self.call("POST", "/api/tasking", {"prompt": "SLOW"}, token=TOKEN)
        self.assertEqual(status, 200)
        time.sleep(0.6)
        status, payload = self.call("POST", "/api/tasking/cancel", token=TOKEN)
        self.assertEqual(status, 200, payload)

        # Stop must report what it did, not just what it intended: the worker
        # report is what the UI shows and what an operator checks.
        self.assertIn("workers", payload)
        for key in ("signalled", "force_killed", "gateway_restarted", "remaining"):
            self.assertIn(key, payload["workers"])

        state = self.wait_idle()
        self.assertFalse(state["running"])
        self.assertTrue(state["stopped"], "the run should be marked stopped by the user")
        self.assertEqual(state["exit_code"], -15, state)  # SIGTERM

    def test_e2_stop_is_refused_when_nothing_is_running(self):
        self.wait_idle()
        status, payload = self.call("POST", "/api/tasking/cancel", token=TOKEN)
        self.assertEqual(status, 409, payload)

    def test_f_a_run_past_the_timeout_is_killed_and_flagged(self):
        status, _ = self.call("POST", "/api/tasking", {"prompt": "SLOW"}, token=TOKEN)
        self.assertEqual(status, 200)
        state = self.wait_idle(limit=25)
        self.assertTrue(state["timed_out"], state)
        self.assertNotEqual(state["exit_code"], 0)

    def test_g_a_failing_run_reports_its_exit_code(self):
        status, _ = self.call("POST", "/api/tasking", {"prompt": "FAIL"}, token=TOKEN)
        self.assertEqual(status, 200)
        state = self.wait_idle()
        self.assertEqual(state["exit_code"], 7, state)
        self.assertFalse(state["timed_out"])

    def test_h_empty_prompt_is_rejected(self):
        status, _ = self.call("POST", "/api/tasking", {"prompt": "   "}, token=TOKEN)
        self.assertEqual(status, 422)


    def test_i_a_case_id_creates_the_skeleton_and_scopes_the_prompt(self):
        status, payload = self.call("POST", "/api/tasking",
                                    {"prompt": "look into it", "case_id": "TEST-NEW-2026"},
                                    token=TOKEN)
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["state"]["case_id"], "TEST-NEW-2026")

        case_dir = self.workspace / "cases" / "TEST-NEW-2026"
        for sub in ("collection", "analysis", "evidence", "reports"):
            self.assertTrue((case_dir / sub).is_dir(), f"missing {sub}/")

        state = self.wait_idle()
        self.assertEqual(state["case_id"], "TEST-NEW-2026")

        # the prompt the agent actually received names the case
        _, detailed = self.call("GET", "/api/tasking", token=TOKEN)
        self.assertEqual(detailed["prompt"], "look into it")
        log = sorted((self.workspace / "logs").glob("web-task-*.log"))[-1].read_text()
        self.assertIn("# case   : TEST-NEW-2026", log)

    def test_j_an_unsafe_case_id_is_refused(self):
        for bad in ("../escape", "bad/slash", "..", ".hidden", "with space"):
            status, payload = self.call(
                "POST", "/api/tasking",
                {"prompt": "x", "case_id": bad}, token=TOKEN)
            self.assertEqual(status, 422, f"{bad!r} was accepted: {payload}")
        self.assertFalse((self.workspace / "cases" / "escape").exists())

    def test_k_telegram_status_does_not_leak_secrets(self):
        status, body = self.call("GET", "/api/telegram")
        self.assertEqual(status, 200)
        self.assertIn("configured", body)
        self.assertTrue(body["sender_present"])
        self.assertNotIn(TOKEN, json.dumps(body))
        self.assertFalse(body["detailed"])

    def test_l_telegram_send_requires_the_tasking_token(self):
        status, _ = self.call("POST", "/api/telegram", {"case_id": "TEST-NEW-2026"})
        self.assertEqual(status, 401)
        status, _ = self.call("POST", "/api/telegram",
                              {"case_id": "TEST-NEW-2026"}, token="wrong")
        self.assertEqual(status, 401)
        self.assertFalse(self.sender_record.exists(), "sender must not have run")

    def test_m_telegram_send_passes_the_case_to_the_sender(self):
        if self.sender_record.exists():
            self.sender_record.unlink()
        status, body = self.call("POST", "/api/telegram",
                                 {"case_id": "TEST-NEW-2026"}, token=TOKEN)
        self.assertEqual(status, 200, body)
        self.assertTrue(body["sent"])
        record = json.loads(self.sender_record.read_text())
        self.assertEqual(record["argv"], ["--case", "TEST-NEW-2026"])

    def test_n_a_sender_failure_is_reported_as_502(self):
        # The stub exits 3 for this magic case, which is how a real "chat not
        # found" or "not enough rights" surfaces through the endpoint.
        status, body = self.call("POST", "/api/telegram",
                                 {"case_id": "FAILCASE"}, token=TOKEN)
        self.assertEqual(status, 502, body)
        self.assertIn("telegram said no", body["detail"])

    def test_o_dry_run_reports_that_nothing_was_sent(self):
        status, body = self.call("POST", "/api/telegram",
                                 {"case_id": "TEST-NEW-2026", "dry_run": True}, token=TOKEN)
        self.assertEqual(status, 200, body)
        self.assertFalse(body["sent"])
        record = json.loads(self.sender_record.read_text())
        self.assertIn("--dry-run", record["argv"])


class TaskingDisabled(unittest.TestCase):
    def test_endpoint_is_off_without_a_configured_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            port = free_port()
            env = {
                **os.environ,
                "OSINT_TASKING_TOKEN": "",
                "OSINT_TASKING_TOKEN_FILE": str(Path(tmp) / "missing.env"),
                "OSINT_DASHBOARD_EVENT_FILE": str(Path(tmp) / "events.jsonl"),
                "OSINT_GATEWAY_RESTART": "0",
            }
            proc = subprocess.Popen(
                [str(PYTHON), "-m", "uvicorn", "main:app",
                 "--host", "127.0.0.1", "--port", str(port)],
                cwd=str(BACKEND), env=env,
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
            try:
                base = f"http://127.0.0.1:{port}"
                for _ in range(60):
                    try:
                        urllib.request.urlopen(f"{base}/health", timeout=1).read()
                        break
                    except Exception:
                        time.sleep(0.25)

                state = json.loads(urllib.request.urlopen(f"{base}/api/tasking").read())
                self.assertFalse(state["enabled"])

                request = urllib.request.Request(
                    f"{base}/api/tasking",
                    data=json.dumps({"prompt": "x"}).encode(),
                    method="POST",
                    headers={"Content-Type": "application/json"},
                )
                try:
                    urllib.request.urlopen(request, timeout=10)
                    self.fail("tasking should be refused when no token is configured")
                except urllib.error.HTTPError as exc:
                    self.assertEqual(exc.code, 503)
                    self.assertIn("disabled", json.loads(exc.read())["detail"])
            finally:
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()


if __name__ == "__main__":
    unittest.main(verbosity=2)
