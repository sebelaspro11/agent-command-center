#!/usr/bin/env python3
"""Tests for run-case.sh's Telegram hand-off, without running an investigation.

The script is pointed at a throwaway workspace (OSINT_WORKSPACE) with stub
`hermes`, `curl` and `present-report.sh`, so it exercises the real argument
parsing and the real end-of-run branch while spending nothing and sending
nothing anywhere.

    python3 tools/test-run-case-telegram.py
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent
SCRIPT = WORKSPACE / "tools" / "run-case.sh"
CASE = "TESTCASE-2026"
REPORT_NAME = "testcase-2026-report.md"

HERMES_STUB = """#!/bin/sh
# Stub hermes: echo the prompt it was handed, then write the report the real
# Reporting Specialist would write. Echoing the prompt lets a test assert what
# the Lead actually receives.
echo "PROMPT-BEGINS"
printf '%%s\\n' "$2"
echo "PROMPT-ENDS"
mkdir -p "cases/%s/reports"
printf '# Test report\\n\\nA stub report for the delivery test.\\n' \\
  > "cases/%s/reports/%s"
echo "stub hermes ran"
exit 0
""" % (CASE, CASE, REPORT_NAME)

CURL_STUB = """#!/bin/sh
# Stub curl: every health check succeeds, so ensure() never tries to start a server.
exit 0
"""

PRESENT_STUB = """#!/bin/sh
echo "stub present-report: $*"
exit 0
"""

SENDER_STUB = '''#!/usr/bin/env python3
"""Stub telegram-report.py: record how it was called, never post anything."""
import json
import os
import sys

record = {"argv": sys.argv[1:], "cwd": os.getcwd()}
path = os.environ["TELEGRAM_STUB_RECORD"]
with open(path, "w", encoding="utf-8") as handle:
    json.dump(record, handle)
print("stub sender: sent")
sys.exit(int(os.environ.get("TELEGRAM_STUB_EXIT", "0")))
'''


class RunCaseTelegram(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ws = self.root / "ws"
        self.bin = self.root / "bin"
        self.bin.mkdir(parents=True)

        # minimum workspace the script touches
        for sub in ("logs", "tools", "skills/lead-analyst"):
            (self.ws / sub).mkdir(parents=True, exist_ok=True)
        (self.ws / "cases" / CASE / "collection").mkdir(parents=True, exist_ok=True)
        self.brief = self.ws / "cases" / CASE / "collection" / "tasking-brief.md"
        self.brief.write_text("# brief\n\nInvestigate the test subject.\n", encoding="utf-8")

        for name, body in (("hermes", HERMES_STUB), ("curl", CURL_STUB)):
            path = self.bin / name
            path.write_text(body, encoding="utf-8")
            path.chmod(0o755)

        # The runner renders the shared orchestration prompt from the workspace,
        # so copy the real renderer and template in (not stubs: the real contract
        # is what should be exercised).
        import shutil as _shutil
        for name in ("lead_prompt.py", "lead-prompt.txt"):
            _shutil.copy2(WORKSPACE / "tools" / name, self.ws / "tools" / name)

        present = self.ws / "tools" / "present-report.sh"
        present.write_text(PRESENT_STUB, encoding="utf-8")
        present.chmod(0o755)

        sender = self.ws / "tools" / "telegram-report.py"
        sender.write_text(SENDER_STUB, encoding="utf-8")
        sender.chmod(0o755)

        self.record = self.root / "sender-record.json"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_case(self, *args: str, sender_exit: int = 0,
                 stdin: str = "") -> subprocess.CompletedProcess:
        env = {
            **os.environ,
            "OSINT_WORKSPACE": str(self.ws),
            "PATH": f"{self.bin}:{os.environ.get('PATH', '')}",
            "TELEGRAM_STUB_RECORD": str(self.record),
            "TELEGRAM_STUB_EXIT": str(sender_exit),
        }
        return subprocess.run(
            ["bash", str(SCRIPT), str(self.brief), *args],
            capture_output=True, text=True, timeout=120,
            env=env, stdin=subprocess.DEVNULL if not stdin else None,
            input=stdin or None,
        )

    # ---- assertions ------------------------------------------------------

    def test_default_run_without_a_terminal_does_not_send(self):
        result = self.run_case()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("telegram: skipped", result.stdout)
        self.assertFalse(self.record.exists(), "sender must not be called")

    def test_no_telegram_never_prompts_or_sends(self):
        result = self.run_case("--no-telegram")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn("telegram: skipped", result.stdout)
        self.assertNotIn("sending the report", result.stdout)
        self.assertFalse(self.record.exists())

    def test_telegram_flag_sends_with_the_case_id(self):
        result = self.run_case("--telegram")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("sending the report to Telegram", result.stdout)
        self.assertIn(f"delivered: {CASE} -> Telegram", result.stdout)

        self.assertTrue(self.record.exists(), "sender was not called")
        record = json.loads(self.record.read_text())
        self.assertEqual(record["argv"], ["--case", CASE])
        self.assertEqual(Path(record["cwd"]).resolve(), self.ws.resolve())

    def test_a_failed_send_warns_but_does_not_fail_the_run(self):
        result = self.run_case("--telegram", sender_exit=2)
        self.assertEqual(result.returncode, 0,
                         "a delivery failure must not fail the investigation")
        self.assertIn("telegram delivery failed", result.stderr)

    def test_flag_after_the_brief_is_still_parsed(self):
        result = self.run_case("--telegram")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.record.exists())

    def test_the_lead_receives_the_shared_orchestration_contract(self):
        """run-case.sh must send the role boundaries, not a bare instruction."""
        result = self.run_case("--no-telegram")
        self.assertEqual(result.returncode, 0, result.stderr)

        logs = sorted((self.ws / "logs").glob("run-*.log"))
        self.assertTrue(logs, "runner wrote no log")
        text = logs[-1].read_text(encoding="utf-8", errors="replace")

        for marker in (
            "Batch 1, collection",
            "Role boundaries",
            "Reporting      consolidates",
            "You are the Reporting Specialist.",
            # The Lead must never author the report, whatever goes wrong.
            "Authoring boundary",
            "You do not write",
            "Do not write the report to get past a failure",
            # The runtime's own budget error tells the agent to do the work
            # itself; the contract must close that loophole by name.
            "Do the remaining work yourself in this session",
            "no budget condition under which the Lead authors the report",
        ):
            self.assertIn(marker, text, f"runner prompt is missing {marker!r}")
        # the case must be named in the prompt it renders
        self.assertIn(CASE, text)

    def test_unknown_option_is_refused(self):
        result = self.run_case("--nonsense")
        self.assertEqual(result.returncode, 2)
        self.assertIn("unknown option", result.stderr)

    def test_help_lists_the_telegram_flags(self):
        env = {**os.environ, "OSINT_WORKSPACE": str(self.ws),
               "PATH": f"{self.bin}:{os.environ.get('PATH', '')}"}
        result = subprocess.run(["bash", str(SCRIPT), "--help"],
                                capture_output=True, text=True, env=env, timeout=60)
        self.assertEqual(result.returncode, 0)
        self.assertIn("--telegram", result.stdout)
        self.assertIn("--no-telegram", result.stdout)


if __name__ == "__main__":
    unittest.main(verbosity=2)
