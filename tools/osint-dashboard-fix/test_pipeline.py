"""End-to-end check of the dashboard event pipeline.

Drives the REAL installed Hermes plugin hooks (with the kwargs Hermes passes),
writes to a scratch event file, starts the REAL backend against that file, and
asserts what /api/status reports.

Run: python3 test_pipeline.py
Exit 0 = every discipline classified, activity carried through to the API.
"""

import importlib.util
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from importlib.machinery import SourceFileLoader
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
LIVE = os.path.expanduser("~/.hermes/plugins/osint-dashboard/__init__.py")
DASH = os.path.expanduser("~/osint-intelligence-dashboard")
SCRATCH = Path("/tmp/cw-dashboard-events.jsonl")
LIVE_FEED = Path(DASH) / "backend" / "data" / "hermes-events.jsonl"
PORT = 8071

BRIEF_URL = "http://127.0.0.1:%d/api/status" % PORT

# (declaration, goal, expected agent)
DELEGATIONS = [
    (
        "You are the Web OSINT Specialist. Read skills/web-osint/SKILL.md, then open the "
        "publisher pages for the ransomware incident and write findings to "
        "cases/TEST/analysis/web-osint-findings.md.",
        "COLLECTION",
    ),
    (
        "You are the SOCMINT Specialist. Read skills/socmint/SKILL.md, then analyse public "
        "social-media accounts and hashtag narratives around the claim.",
        "SOCMINT",
    ),
    (
        "You are the Dark Web Specialist. Read skills/darkweb/SKILL.md, then report on public "
        "reporting about the leak-site claim. There is no Tor connectivity here.",
        "DARK WEB",
    ),
    (
        "You are the Verification Specialist. Read skills/verification/SKILL.md, then grade the "
        "Web OSINT collection findings for reliability and credibility.",
        "VERIFICATION",
    ),
    (
        "You are the Link Analysis Specialist. Read skills/link-analysis/SKILL.md, then build "
        "entity and link records from the graded verification findings.",
        "KNOWLEDGE GRAPH",
    ),
    (
        "You are the Reporting Specialist. Read skills/reporting/SKILL.md, then consolidate the "
        "collection, verification and link analysis handoffs into the final report.",
        "REPORTING",
    ),
]


def load_plugin():
    loader = SourceFileLoader("osint_dashboard_e2e", LIVE)
    spec = importlib.util.spec_from_loader("osint_dashboard_e2e", loader)
    module = importlib.util.module_from_spec(spec)
    sys.modules["osint_dashboard_e2e"] = module
    loader.exec_module(module)
    return module


def port_free(port):
    with socket.socket() as s:
        return s.connect_ex(("127.0.0.1", port)) != 0


def main() -> int:
    if SCRATCH.exists():
        SCRATCH.unlink()

    # Must be set BEFORE the plugin module is loaded: _event_file() resolves the
    # path on every write, but we also want the default never to be touched.
    os.environ["OSINT_DASHBOARD_EVENT_FILE"] = str(SCRATCH)
    plugin = load_plugin()

    live_before = LIVE_FEED.stat().st_size if LIVE_FEED.exists() else 0

    # --- drive the hooks exactly as Hermes calls them --------------------
    for i, (goal, _want) in enumerate(DELEGATIONS):
        sid = f"child-{i}"
        plugin._on_subagent_start(
            parent_session_id="parent-1",
            child_session_id=sid,
            child_role="leaf",
            child_goal=goal,
        )
        plugin._on_pre_tool_call(
            tool_name="read_file",
            session_id=sid,
            parent_session_id="parent-1",
        )

    # --- start the real backend against the scratch file -----------------
    if not port_free(PORT):
        print(f"port {PORT} already in use", file=sys.stderr)
        return 2

    env = dict(os.environ, OSINT_DASHBOARD_EVENT_FILE=str(SCRATCH))
    proc = subprocess.Popen(
        [os.path.join(DASH, "backend", "venv", "bin", "python"), "-m", "uvicorn",
         "main:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=os.path.join(DASH, "backend"),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    code = 0
    try:
        status = None
        for _ in range(50):
            try:
                with urllib.request.urlopen(BRIEF_URL, timeout=1) as resp:
                    status = json.load(resp)
                break
            except Exception:
                time.sleep(0.2)
        if status is None:
            print("backend did not come up", file=sys.stderr)
            return 2

        agents = status["agents"]
        failures = []

        for _goal, want in DELEGATIONS:
            agent = agents[want]
            if agent["status"] != "WORKING":
                failures.append(f"{want}: status {agent['status']!r}, expected WORKING")
            if not agent.get("activity"):
                failures.append(f"{want}: no activity text")

        print("agent                      status    activity")
        for _goal, want in DELEGATIONS:
            a = agents[want]
            print(f"{want:26s} {a['status']:9s} {a.get('activity')}")

        # Nothing should have landed on a discipline that was never tasked.
        for idle_id in ("COMMAND",):
            if agents[idle_id]["status"] != "IDLE":
                failures.append(f"{idle_id}: unexpectedly {agents[idle_id]['status']}")

        if failures:
            print("\nFAIL:")
            for f in failures:
                print("  " + f)
            code = 1
        else:
            print("\nPASS: all six disciplines active with a description")
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()

        live_after = LIVE_FEED.stat().st_size if LIVE_FEED.exists() else 0
        if live_after != live_before:
            print(
                f"TEST LEAKED INTO THE LIVE FEED: {LIVE_FEED} grew "
                f"{live_before} -> {live_after} bytes",
                file=sys.stderr,
            )
            code = 3

    return code


if __name__ == "__main__":
    sys.exit(main())
