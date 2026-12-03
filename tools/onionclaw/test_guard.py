#!/usr/bin/env python3
"""Tests for the guarded entry point — the policy this workspace enforces on the
vendored OnionClaw engine.

Run:  python3 tools/onionclaw/test_guard.py

These test the guard, not the engine. The engine has its own upstream suite
(`deploy/onionclaw-setup.sh --test`).
"""

from __future__ import annotations

import socket
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import oc  # noqa: E402

FAILS: list[str] = []


def check(name: str, got, want) -> None:
    if got == want:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name}: got {got!r}, want {want!r}")
        FAILS.append(name)


class FakeSocks(threading.Thread):
    """A TCP listener that answers the SOCKS greeting but never completes a
    CONNECT — the shape of a Tor whose relays are filtered."""

    def __init__(self, greet: bool = True):
        super().__init__(daemon=True)
        self.greet = greet
        self.sock = socket.socket()
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.sock.listen(8)
        self.stop = False

    def run(self) -> None:
        while not self.stop:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            try:
                conn.settimeout(30)
                if self.greet:
                    conn.recv(3)
                    conn.sendall(b"\x05\x00")
                    conn.recv(64)          # "CONNECT" request: never answered
            except OSError:
                pass
            finally:
                conn.close()

    def close(self) -> None:
        self.stop = True
        try:
            self.sock.close()
        except OSError:
            pass


def with_port(port: int):
    """Pin the guard to a single candidate port for a test.

    Probing (not TOR_PORT) is what tor_state() consults, so tests must narrow
    CANDIDATE_PORTS -- otherwise a real Tor on 9060 answers for a fake port and
    every assertion passes for the wrong reason.
    """
    oc.CANDIDATE_PORTS = [port]
    oc.TOR_PORT = port


def main() -> int:
    print("guard: analysis-mode allowlist")
    oc.check_mode(["--mode", "threat_intel"])          # allowed, must not raise
    print("  ok   threat_intel allowed")
    oc.check_mode(["--mode", "ransomware"])
    print("  ok   ransomware allowed")
    for refused in ("personal_identity", "corporate"):
        try:
            oc.check_mode(["--mode", refused])
            print(f"  FAIL {refused} was NOT refused")
            FAILS.append(refused)
        except SystemExit as e:
            check(f"{refused} refused (exit {e.code})", e.code, 2)
    try:
        oc.check_mode(["--mode=bogus"])
        print("  FAIL unknown mode was NOT refused")
        FAILS.append("bogus")
    except SystemExit as e:
        check("unknown mode refused", e.code, 2)

    print("\nguard: cloud provider keys are stripped")
    import os
    os.environ["OPENAI_API_KEY"] = "sk-should-not-survive"
    os.environ["ANTHROPIC_API_KEY"] = "sk-ant-should-not-survive"
    env = oc.child_env()
    check("OPENAI_API_KEY removed", "OPENAI_API_KEY" in env, False)
    check("ANTHROPIC_API_KEY removed", "ANTHROPIC_API_KEY" in env, False)
    check("LLM pinned to ollama", env.get("LLM_PROVIDER"), "ollama")

    print("\nguard: three Tor states, not two")
    original_ports = list(oc.CANDIDATE_PORTS)

    # DOWN: nothing listening on a closed port
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    closed_port = s.getsockname()[1]
    s.close()
    with_port(closed_port)
    check("no listener -> DOWN", oc.tor_state(timeout=2), "DOWN")

    # WEDGED: greeting answered, CONNECT never completed.
    # This is the regression: a bare TCP connect returns true here, and the
    # guard used to report AVAILABLE for a Tor that cannot carry a byte.
    fake = FakeSocks(greet=True)
    fake.start()
    time.sleep(0.15)
    with_port(fake.port)
    check("greeting only -> WEDGED", oc.tor_state(timeout=2), "WEDGED")
    check("WEDGED is not 'up'", oc.tor_up(), False)
    fake.close()

    # WEDGED with no greeting at all is still not "up"
    fake2 = FakeSocks(greet=False)
    fake2.start()
    time.sleep(0.15)
    with_port(fake2.port)
    check("silent listener -> WEDGED", oc.tor_state(timeout=2), "WEDGED")
    fake2.close()

    print("\nguard: multi-port selection skips a wedged daemon")
    # A host with a filtered system tor on one port and a working bridge instance
    # on another must select the working one, not the first that answers TCP.
    wedged = FakeSocks(greet=True); wedged.start()
    working = FakeSocks(greet=True); working.start()
    time.sleep(0.15)
    oc.CANDIDATE_PORTS = [wedged.port, working.port]
    # Both are fake, so neither can complete a CONNECT: WEDGED must win over DOWN.
    check("all wedged -> WEDGED", oc.tor_state(timeout=2), "WEDGED")
    oc.CANDIDATE_PORTS = [wedged.port, closed_port]
    check("wedged before dead -> WEDGED", oc.tor_state(timeout=2), "WEDGED")
    oc.CANDIDATE_PORTS = [closed_port, wedged.port]
    check("dead before wedged -> WEDGED", oc.tor_state(timeout=2), "WEDGED")
    wedged.close(); working.close()

    oc.CANDIDATE_PORTS = original_ports
    oc.TOR_PORT = original_ports[0]

    print()
    if FAILS:
        print(f"FAILED: {len(FAILS)} check(s): {', '.join(FAILS)}")
        return 1
    print("all guard checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
