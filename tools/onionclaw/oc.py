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
TOR_PORT = int(os.environ.get("TOR_SOCKS_PORT", "9050"))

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


def tor_up(timeout: float = 1.5) -> bool:
    try:
        with socket.create_connection((TOR_HOST, TOR_PORT), timeout=timeout):
            return True
    except OSError:
        return False


def child_env() -> dict[str, str]:
    """Environment for the vendor script: local model only, no cloud keys."""
    env = {k: v for k, v in os.environ.items() if k not in CLOUD_KEY_VARS}
    env["LLM_PROVIDER"] = "ollama"
    env["OLLAMA_BASE_URL"] = OLLAMA_BASE
    env["OLLAMA_MODEL"] = OLLAMA_MODEL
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
    print(f"  tor socks : {TOR_HOST}:{TOR_PORT} -> {'UP' if tor_up() else 'DOWN'}")
    print(f"  llm       : local ollama {OLLAMA_BASE} ({OLLAMA_MODEL}), cloud keys stripped")
    print()
    if tor_up():
        print("  .onion search / fetch / crawl / renew : AVAILABLE")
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

    if cmd == "doctor":
        run("doctor.py", rest)

    if cmd == "check-tor":
        run("check_tor.py", rest)

    if cmd in TOR_REQUIRED:
        if not tor_up():
            print(
                f"PREREQUISITE MISSING: no Tor SOCKS listener on {TOR_HOST}:{TOR_PORT}.",
                file=sys.stderr,
            )
            print(
                "Nothing was fetched. Record this as an access failure — it is a\n"
                "finding, not an empty result. Do not report 'no source found'.",
                file=sys.stderr,
            )
            return 3
        run(TOR_REQUIRED[cmd], rest)

    if cmd == "ask":
        check_mode(rest)
        run("ask.py", rest)

    if cmd == "swarm":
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
