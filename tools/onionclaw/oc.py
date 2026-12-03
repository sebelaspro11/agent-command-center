#!/usr/bin/env python3
"""Guarded entry point for the vendored OnionClaw engine.

The Dark Web Specialist calls this, never the vendor scripts directly. It exists
because prose rules in a skill file are not enforcement. Three things are
enforced here, at the process boundary, where a model cannot talk its way past
them:

1. **Analysis-mode allowlist.** `ask.py` ships four modes. Two of them
   (`personal_identity` for PII/breach exposure, `corporate` for "leaked
   credentials/code/docs") collect exactly what this workspace's public-sources
   rule forbids. They are not reachable through this wrapper.

2. **Local model only.** Scraped dark-web content must not leave this host for a
   third-party API. The wrapper pins the LLM to local Ollama and strips cloud
   provider keys from the child environment, so even an exported key in the
   operator's shell cannot be used by accident.

3. **Refuse, don't hang.** Every Tor-dependent command is pre-checked against the
   SOCKS port. If Tor is not up, the wrapper says so and exits, instead of
   spending 45 seconds per engine timing out and reporting an empty result the
   agent might mistake for "nothing found".

Usage:
    python3 tools/onionclaw/oc.py status
    python3 tools/onionclaw/oc.py doctor [--deep] [--json]
    python3 tools/onionclaw/oc.py check-tor
    python3 tools/onionclaw/oc.py search --query "..." [--max N] [--alive]
    python3 tools/onionclaw/oc.py fetch --url "..." [--links] [--json]
    python3 tools/onionclaw/oc.py crawl --url "..." [--depth N]
    python3 tools/onionclaw/oc.py renew
    python3 tools/onionclaw/oc.py swarm [--only kev] [--json]
    python3 tools/onionclaw/oc.py iocs   ...
    python3 tools/onionclaw/oc.py stix   ...
    python3 tools/onionclaw/oc.py ttp    ...
    python3 tools/onionclaw/oc.py ask --query "..." --mode threat_intel [--file F | --content C]

Exit codes: 0 ok, 2 refused by policy, 3 prerequisite missing (Tor), 4 engine error.
"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
from pathlib import Path

VENDOR = Path(__file__).resolve().parent / "vendor"
VENV_PY = Path(__file__).resolve().parent / "venv" / "bin" / "python"

# Analysis modes this workspace permits. Anything else is refused.
ALLOWED_MODES = {"threat_intel", "ransomware"}
REFUSED_MODES = {
    "personal_identity": "PII / breach-exposure analysis — the workspace forbids "
                         "breach data and private-individual data",
    "corporate": "'leaked credentials / code / docs' analysis — the workspace "
                 "forbids credentials and stolen material",
}

# Commands that cannot do anything without a live Tor circuit.
TOR_REQUIRED = {
    "search": "search.py",
    "fetch": "fetch.py",
    "crawl": "crawl.py",
    "renew": "renew.py",
    "check-engines": "check_engines.py",
}

# Cloud providers whose keys are stripped before the child runs.
CLOUD_KEY_VARS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "OPENROUTER_API_KEY",
    "TOGETHER_API_KEY",
    "PERPLEXITY_API_KEY",
)

TOR_HOST = os.environ.get("TOR_SOCKS_HOST", "127.0.0.1")

# Ports to try, in order. 9050 is the system tor service; 9060 is the
# user-space bridge instance started by deploy/tor-bridge-setup.sh. A host whose
# egress filters direct relays has a perfectly healthy-looking tor on 9050 that
# can never build a circuit, so the guard probes rather than assuming, and takes
# the first port that can actually carry a request.
#
# TOR_SOCKS_PORT pins one port and disables probing.
_PINNED_PORT = os.environ.get("TOR_SOCKS_PORT", "").strip()
CANDIDATE_PORTS = (
    [int(_PINNED_PORT)]
    if _PINNED_PORT
    else [int(p) for p in os.environ.get("OSINT_TOR_PORTS", "9050,9060").split(",") if p.strip()]
)

# The port currently selected. Kept as a module global so tests can override it,
# and so status output can name the port actually in use.
TOR_PORT = CANDIDATE_PORTS[0]

# Matches the bridge instance's ControlPort, so renew.py can rotate circuits.
TOR_CONTROL_PORT = os.environ.get("TOR_CONTROL_PORT", "9061")

OLLAMA_BASE = os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
OLLAMA_MODEL = os.environ.get("OLLAMA_MODEL", "qwen3.5:4b")


def interp() -> str:
    """Prefer the tool's own venv, so one entry point works from any shell."""
    if VENV_PY.is_file():
        return str(VENV_PY)
    return sys.executable


def deps_ok() -> bool:
    """True when the vendor engine's imports resolve under the chosen interpreter."""
    try:
        out = subprocess.run(
            [interp(), "-c", "import requests, bs4, stem, dotenv"],
            capture_output=True,
            timeout=30,
        )
        return out.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _tcp_open(timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((TOR_HOST, TOR_PORT), timeout=timeout):
            return True
    except OSError:
        return False


def _socks_connect(dest: str, port: int, timeout: float) -> int | None:
    """SOCKS5 CONNECT through the local Tor. Returns the reply code, or None.

    Reply code 0 means a circuit actually exists and carried the request.
    Any other value, or None, means it did not.
    """
    try:
        s = socket.create_connection((TOR_HOST, TOR_PORT), timeout=timeout)
    except OSError:
        return None
    try:
        s.settimeout(timeout)
        s.sendall(b"\x05\x01\x00")
        if s.recv(2) != b"\x05\x00":
            return None                      # Tor wedged: no greeting reply
        host = dest.encode()
        s.sendall(
            b"\x05\x01\x00\x03" + bytes([len(host)]) + host
            + port.to_bytes(2, "big")
        )
        reply = s.recv(10)
        return reply[1] if len(reply) > 1 else None
    except (OSError, socket.timeout):
        return None
    finally:
        s.close()


# Substituted by a test double. Real endpoint: Tor Project's own check host.
CIRCUIT_PROBE = ("check.torproject.org", 443)


def _state_on(port: int, timeout: float) -> str:
    """State of one port: DOWN | WEDGED | UP."""
    global TOR_PORT
    previous = TOR_PORT
    TOR_PORT = port
    try:
        if not _tcp_open(1.5):
            return "DOWN"
        if _socks_connect(*CIRCUIT_PROBE, timeout) == 0:
            return "UP"
        return "WEDGED"
    finally:
        TOR_PORT = previous


def tor_state(timeout: float = 12.0) -> str:
    """DOWN | WEDGED | UP, and selects the port that answers.

    A TCP connect to 9050 proves only that the daemon is listening. A Tor whose
    relays are unreachable listens, answers the SOCKS greeting, and never builds
    a circuit -- every request then hangs until the client times out. Reporting
    that as available sends the agent into a 45-second stall per engine and lets
    it record real access failures as "nothing found".

    WEDGED is therefore its own state, and it is the one an operator most often
    meets behind an egress filter.

    Probing several ports matters on a bridged host: the system tor on 9050 is
    WEDGED while the bridge instance on 9060 is UP. Preference order is strict --
    the first UP wins; failing any UP, the strongest state seen (WEDGED beats
    DOWN), so the message can distinguish "no daemon" from "daemon that cannot
    reach the network".
    """
    global TOR_PORT
    best, best_port = "DOWN", CANDIDATE_PORTS[0]
    for port in CANDIDATE_PORTS:
        st = _state_on(port, timeout)
        if st == "UP":
            TOR_PORT = port
            return "UP"
        if st == "WEDGED" and best != "WEDGED":
            best, best_port = "WEDGED", port
    TOR_PORT = best_port
    return best


def tor_up() -> bool:
    """True only when a circuit exists, not merely when the port is open."""
    return tor_state() == "UP"


def child_env() -> dict[str, str]:
    """Environment for the vendor script: local model, no cloud keys, right port.

    The Tor port matters. The vendor scripts read TOR_SOCKS_PORT themselves, so
    without this the guard could verify a circuit on 9060 and then hand the
    engine 9050 -- the wedged system daemon -- and every .onion lookup would
    hang. The port the guard selected is therefore forced into the child.
    """
    env = {k: v for k, v in os.environ.items() if k not in CLOUD_KEY_VARS}
    env["LLM_PROVIDER"] = "ollama"
    env["OLLAMA_BASE_URL"] = OLLAMA_BASE
    env["OLLAMA_MODEL"] = OLLAMA_MODEL
    env["TOR_SOCKS_HOST"] = TOR_HOST
    env["TOR_SOCKS_PORT"] = str(TOR_PORT)
    env["TOR_CONTROL_HOST"] = TOR_HOST
    env["TOR_CONTROL_PORT"] = TOR_CONTROL_PORT
    # The vendor scripts import sicry from their own directory.
    env["PYTHONPATH"] = str(VENDOR) + (
        os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else ""
    )
    return env


def refuse(msg: str, code: int = 2) -> "NoReturn":  # type: ignore[name-defined]
    print(f"REFUSED: {msg}", file=sys.stderr)
    raise SystemExit(code)


def check_mode(args: list[str]) -> None:
    """Block a disallowed --mode before the engine ever sees it."""
    mode = None
    for i, a in enumerate(args):
        if a == "--mode" and i + 1 < len(args):
            mode = args[i + 1]
        elif a.startswith("--mode="):
            mode = a.split("=", 1)[1]
    if mode is None:
        return
    if mode in REFUSED_MODES:
        refuse(f"analysis mode '{mode}' — {REFUSED_MODES[mode]}", 2)
    if mode not in ALLOWED_MODES:
        refuse(
            f"unknown analysis mode '{mode}'. Allowed: {', '.join(sorted(ALLOWED_MODES))}",
            2,
        )


def run(script: str, args: list[str]) -> "NoReturn":  # type: ignore[name-defined]
    target = VENDOR / script
    if not target.is_file():
        print(f"ERROR: vendor script missing: {target}", file=sys.stderr)
        raise SystemExit(4)
    proc = subprocess.run(
        [interp(), str(target), *args],
        cwd=str(VENDOR),
        env=child_env(),
    )
    raise SystemExit(proc.returncode)


def status() -> None:
    """One honest line per capability. No claim that something works untested."""
    print("OnionClaw engine — capability on this host")
    print(f"  vendor    : {VENDOR}")
    print(f"  python    : {interp()}")
    print(f"  deps      : {'OK' if deps_ok() else 'MISSING — run deploy/onionclaw-setup.sh'}")
    state = tor_state()
    detail = {
        "UP": "a circuit exists and carried a SOCKS CONNECT",
        "WEDGED": "daemon listening, no circuit — relay traffic is being dropped",
        "DOWN": "nothing listening on the SOCKS port",
    }[state]
    ports = ",".join(str(p) for p in CANDIDATE_PORTS)
    print(f"  tor       : {state} ({TOR_HOST}:{TOR_PORT} — {detail})")
    if len(CANDIDATE_PORTS) > 1:
        print(f"              probed ports {ports}; using the first with a circuit")
    print(f"  llm       : local ollama {OLLAMA_BASE} ({OLLAMA_MODEL}), cloud keys stripped")
    print()
    if state == "UP":
        print("  .onion search / fetch / crawl / renew : AVAILABLE")
    elif state == "WEDGED":
        print("  .onion search / fetch / crawl / renew : UNAVAILABLE — Tor cannot build a circuit")
        print("      The daemon is running and answering; its relays are unreachable.")
        print("      A fetch would hang, then time out. Do not read that as 'no source found'.")
        print("      Every .onion claim must be recorded as 'not observed directly'.")
    else:
        print("  .onion search / fetch / crawl / renew : UNAVAILABLE — no Tor circuit")
        print("      Every .onion claim must be recorded as 'not observed directly'.")
    print("  clearnet collectors                   : AVAILABLE")
    print("      CISA KEV · leak-site recent victims · group infrastructure")
    print("      (api.ransomware.live serves JSON over IPv4 only; the vendored")
    print("       ipv4_patch.py forces IPv4 — without it every call 404s)")
    print("  IOC extraction / ATT&CK / STIX export : AVAILABLE")
    print()
    print("  analysis modes: threat_intel, ransomware (personal_identity and")
    print("  corporate are refused by this wrapper).")


def main(argv: list[str]) -> int:
    if not argv or argv[0] in {"-h", "--help", "help"}:
        print(__doc__)
        return 0

    cmd, rest = argv[0], argv[1:]

    if cmd == "status":
        status()
        return 0

    # Machine-readable Tor state for the setup script and for supervisors.
    # An explicit port argument overrides probing, so the setup script can ask
    # about the bridge instance without the system instance answering for it.
    if cmd == "_tor-state":
        if rest:
            print(_state_on(int(rest[0]), 12.0))
        else:
            print(tor_state())
        return 0

    if cmd == "doctor":
        run("doctor.py", rest)

    if cmd == "check-tor":
        run("check_tor.py", rest)

    if cmd in TOR_REQUIRED:
        state = tor_state()
        if state != "UP":
            if state == "WEDGED":
                print(
                    f"PREREQUISITE MISSING: Tor is running on {TOR_HOST}:{TOR_PORT} but "
                    "cannot build a circuit.\n"
                    "Its relay traffic is being dropped, so every request would hang and\n"
                    "then time out. Nothing was fetched.",
                    file=sys.stderr,
                )
            else:
                print(
                    f"PREREQUISITE MISSING: no Tor SOCKS listener on {TOR_HOST}:{TOR_PORT}.\n"
                    "Nothing was fetched.",
                    file=sys.stderr,
                )
            print(
                "Record this as an access failure — it is a finding, not an empty\n"
                "result. Do not report 'no source found'.",
                file=sys.stderr,
            )
            return 3
        run(TOR_REQUIRED[cmd], rest)

    if cmd == "ask":
        check_mode(rest)
        run("ask.py", rest)

    if cmd == "swarm":
        # The swarm runs clearnet collectors and, when asked, an onion-site
        # collector. Resolve the Tor port properly first: guessing from a TCP
        # connect would hand it the wedged system daemon, and the collector
        # would report every monitored page as unreachable.
        tor_state()
        run("swarm.py", rest)

    # Modules with their own CLI.
    passthrough = {
        "iocs": "iocs.py",
        "stix": "stix.py",
        "ttp": "ttp.py",
        "graph": "graph.py",
        "alerts": "alerts.py",
        "safety": "safety.py",
    }
    if cmd in passthrough:
        run(passthrough[cmd], rest)

    print(f"unknown subcommand: {cmd}\n", file=sys.stderr)
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
