#!/usr/bin/env bash
# Prepare the OnionClaw engine for the Dark Web Specialist.
#
#   deploy/onionclaw-setup.sh              # venv + deps + capability report
#   deploy/onionclaw-setup.sh --dry-run
#
# What this does NOT do: install or start Tor. Tor needs root (`apt install tor`,
# or a torrc plus a systemd unit), and this workspace's agent runs unprivileged.
# If a Tor SOCKS port is already listening, the engine uses it; if not, the
# wrapper reports every .onion command as unavailable rather than pretending.
#
# Safe to re-run. Never touches .env if one already exists.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OC="$ROOT/tools/onionclaw"
VENV="$OC/venv"
VENDOR="$OC/vendor"

DRY=0
RUN_TESTS=0
for a in "$@"; do
  case "$a" in
    --dry-run) DRY=1 ;;
    --test)    RUN_TESTS=1 ;;
  esac
done

ok()   { printf '  \033[32m✓\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$1"; }
bad()  { printf '  \033[31m✗\033[0m %s\n' "$1"; }

echo "ONIONCLAW ENGINE — setup"
echo "  engine : $VENDOR"
echo "  venv   : $VENV"
[[ $DRY -eq 1 ]] && echo "  mode   : dry run"
echo

[[ -f "$VENDOR/sicry.py" ]] || { bad "vendor tree missing — expected $VENDOR/sicry.py"; exit 1; }

# ---------------------------------------------------------------- python
if [[ -x "$VENV/bin/python" ]]; then
  ok "venv exists"
else
  if [[ $DRY -eq 1 ]]; then echo "  would: python3 -m venv $VENV"; else
    python3 -m venv "$VENV" || { bad "venv creation failed"; exit 1; }
    ok "venv created"
  fi
fi

if [[ $DRY -eq 1 ]]; then
  echo "  would: pip install -r $VENDOR/requirements.txt"
else
  "$VENV/bin/pip" install -q --upgrade pip 2>/dev/null
  if "$VENV/bin/pip" install -q -r "$VENDOR/requirements.txt" pytest; then
    ok "dependencies installed (pytest included, so the suite is re-runnable)"
  else
    bad "dependency install failed"; exit 1
  fi
fi

# ---------------------------------------------------------------- .env
# The engine reads .env for Tor/LLM settings. Written only if absent, and it
# pins the LLM to local Ollama so scraped material never leaves the host.
if [[ -f "$VENDOR/.env" ]]; then
  ok ".env exists (left untouched)"
elif [[ $DRY -eq 1 ]]; then
  echo "  would: write $VENDOR/.env (local ollama, no cloud keys)"
else
  cat > "$VENDOR/.env" <<'ENV'
# Written by deploy/onionclaw-setup.sh — local model only, no cloud provider keys.
TOR_SOCKS_HOST=127.0.0.1
TOR_SOCKS_PORT=9050
TOR_CONTROL_HOST=127.0.0.1
TOR_CONTROL_PORT=9051
TOR_TIMEOUT=45
LLM_PROVIDER=ollama
OLLAMA_BASE_URL=http://127.0.0.1:11434
OLLAMA_MODEL=qwen3.5:4b
SICRY_MAX_CHARS=8000
ENV
  chmod 600 "$VENDOR/.env"
  ok ".env written (local ollama, mode 600)"
fi

# ---------------------------------------------------------------- tor
echo
echo "Tor"
if [[ $DRY -eq 0 ]] && command -v python3 >/dev/null; then
  tstate=$(python3 "$OC/oc.py" _tor-state 2>/dev/null || echo UNKNOWN)
else
  timeout 2 bash -c 'echo > /dev/tcp/127.0.0.1/9050' 2>/dev/null && tstate=PORT_OPEN || tstate=DOWN
fi

case "$tstate" in
  UP)
    ok "Tor circuit is up — search, fetch and crawl available" ;;
  WEDGED)
    warn "Tor is running on 9050 but cannot build a circuit"
    printf '      The daemon listens and answers, then every request hangs. Relay\n'
    printf '      traffic is being dropped upstream — usually an egress firewall or a\n'
    printf '      transparent proxy. .onion commands will refuse (exit 3) rather than\n'
    printf '      stall. Bridges (obfs4/snowflake) are the usual answer.\n' ;;
  PORT_OPEN)
    warn "SOCKS port open — circuit not verified (oc.py unavailable)" ;;
  *)
    warn "no Tor SOCKS listener on 127.0.0.1:9050"
    printf '      .onion search, fetch, crawl and renew will report UNAVAILABLE.\n'
    printf '      That is honest, not a fault of this setup. To enable them:\n'
    printf '        sudo apt install tor && sudo systemctl start tor\n' ;;
esac
if timeout 2 bash -c 'echo > /dev/tcp/127.0.0.1/9051' 2>/dev/null; then
  ok "ControlPort 9051 — circuit rotation available"
else
  warn "no ControlPort on 9051 — renew.py (identity rotation) unavailable"
fi

# ---------------------------------------------------------------- verify
echo
echo "Verification"
if [[ $DRY -eq 0 ]]; then
  if ( cd "$VENDOR" && "$VENV/bin/python" -c "import requests, bs4, stem, dotenv" 2>/dev/null ); then
    ok "engine imports resolve"
  else
    bad "engine imports still failing"; exit 1
  fi
  echo
  python3 "$OC/oc.py" status || true
fi

# ---------------------------------------------------------------- engine tests
if [[ $RUN_TESTS -eq 1 && $DRY -eq 0 ]]; then
  echo
  echo "Engine test suite"
  if ( cd "$VENDOR" && "$VENV/bin/python" -m pytest tests/ -q 2>&1 | tail -3 ); then
    ok "upstream suite passed"
  else
    bad "upstream suite failed — do not trust this copy"
  fi
fi

cat <<EOF

Done. The Dark Web Specialist calls it through the guard, never the vendor
scripts:

  python3 tools/onionclaw/oc.py status
  python3 tools/onionclaw/oc.py swarm --only kev
  python3 tools/onionclaw/oc.py search --query "..." --alive     # needs Tor

Boundaries enforced in code: analysis modes personal_identity and corporate are
refused; the LLM is pinned to local Ollama with cloud keys stripped.
See tools/onionclaw/PROVENANCE.md for what was reviewed and what is broken.
EOF
