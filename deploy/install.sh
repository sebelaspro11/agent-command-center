#!/usr/bin/env bash
# Prepare a host to run the OSINT Command Centre.
#
#   deploy/install.sh              # install python venv, npm deps, hermes plugin
#   deploy/install.sh --dry-run    # print what would happen, change nothing
#
# Idempotent and non-destructive: it never overwrites the Hermes config, never
# touches an existing token file, and backs up a plugin file before replacing it.
# It does not start the services and does not install Hermes itself — it checks
# for `hermes` and tells you the official installer if it is missing.
set -euo pipefail

DRY=0
[[ "${1:-}" == "--dry-run" ]] && DRY=1

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DASH="${OSINT_DASHBOARD_DIR:-$ROOT/dashboard}"
PLUGDIR="${HOME}/.hermes/plugins/osint-dashboard"

ok()   { printf '  \033[32m✓\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$1"; }
bad()  { printf '  \033[31m✗\033[0m %s\n' "$1"; }
run()  { if [[ $DRY -eq 1 ]]; then printf '  would: %s\n' "$*"; else "$@"; fi; }

echo "OSINT COMMAND CENTRE — host preparation"
echo "  repo      : $ROOT"
echo "  dashboard : $DASH"
echo "  plugin    : $PLUGDIR"
[[ $DRY -eq 1 ]] && echo "  mode      : dry run"
echo

fail=0

# ---------------------------------------------------------------- prerequisites
echo "Prerequisites"

if ! command -v python3 >/dev/null; then
  bad "python3 not found (need >= 3.11)"; fail=1
elif ! python3 -c 'import sys; sys.exit(0 if sys.version_info[:2] >= (3, 11) else 1)'; then
  bad "python3 is $(python3 -V 2>&1 | cut -d' ' -f2), need >= 3.11"; fail=1
else
  ok "python3 $(python3 -V 2>&1 | cut -d' ' -f2)"
fi

if ! command -v node >/dev/null; then
  bad "node not found (need >= 22.13, or 20.19.x)"; fail=1
else
  node_major=$(node -p 'process.versions.node.split(".")[0]')
  node_minor=$(node -p 'process.versions.node.split(".")[1]')
  if (( node_major < 20 )) || { (( node_major == 20 )) && (( node_minor < 19 )); } \
     || { (( node_major == 22 )) && (( node_minor < 13 )); }; then
    bad "node $(node -v) is older than the Vite 8 minimum (>=22.13 or 20.19.x)"; fail=1
  else
    ok "node $(node -v)"
  fi
fi

if ! command -v npm >/dev/null; then bad "npm not found"; fail=1; else ok "npm $(npm -v)"; fi

if command -v hermes >/dev/null; then
  ok "hermes $(hermes --version 2>/dev/null | head -1)"
else
  warn "hermes not on PATH — install it first, then re-run this script:"
  printf '      curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash\n'
  warn "the stack installs without it, but no agent can run"
fi

if [[ $fail -eq 1 ]]; then
  echo
  bad "fix the items above, then run this script again"
  exit 1
fi

if [[ ! -f "$DASH/backend/main.py" ]]; then
  echo
  bad "no dashboard backend at $DASH/backend/main.py"
  echo "      set OSINT_DASHBOARD_DIR to the dashboard source tree"
  exit 1
fi

# ---------------------------------------------------------------- python
echo
echo "Backend"
if [[ -x "$DASH/backend/venv/bin/python" ]]; then
  ok "venv exists"
else
  run python3 -m venv "$DASH/backend/venv"
fi
run "$DASH/backend/venv/bin/pip" install --quiet --upgrade pip
run "$DASH/backend/venv/bin/pip" install --quiet -r "$DASH/backend/requirements.txt"
[[ $DRY -eq 0 ]] && ok "dependencies installed"

# ---------------------------------------------------------------- node
echo
printf "Frontend\\n"
if [[ $DRY -eq 1 ]]; then
  echo "  would: cd $DASH/frontend && npm ci --no-audit --no-fund"
else
  ( cd "$DASH/frontend" && npm ci --no-audit --no-fund )
  ok "node_modules present"
fi

# ---------------------------------------------------------------- runtime dirs
echo
echo "Runtime directories"
run mkdir -p "$DASH/backend/data" "$ROOT/logs"
[[ $DRY -eq 0 ]] && ok "data and log directories exist"

# ---------------------------------------------------------------- plugin
echo
echo "Hermes plugin"
if [[ -f "$PLUGDIR/__init__.py" ]]; then
  if cmp -s "$DASH/plugin/osint-dashboard/__init__.py" "$PLUGDIR/__init__.py"; then
    ok "plugin already up to date"
  else
    stamp="$(date -u +%Y%m%dT%H%M%SZ)"
    run cp "$PLUGDIR/__init__.py" "$PLUGDIR/__init__.py.bak-$stamp"
    run cp "$DASH/plugin/osint-dashboard/__init__.py" "$PLUGDIR/__init__.py"
    [[ $DRY -eq 0 ]] && ok "plugin updated (previous copy kept as .bak-$stamp)"
  fi
else
  run mkdir -p "$PLUGDIR"
  run cp "$DASH/plugin/osint-dashboard/__init__.py" "$PLUGDIR/__init__.py"
  run cp "$DASH/plugin/osint-dashboard/plugin.yaml" "$PLUGDIR/plugin.yaml"
  [[ $DRY -eq 0 ]] && ok "plugin installed"
fi

if [[ $DRY -eq 0 && -f "$PLUGDIR/__init__.py" ]] && command -v python3 >/dev/null; then
  if python3 -m py_compile "$PLUGDIR/__init__.py" 2>/dev/null; then
    ok "plugin compiles"
  else
    bad "plugin does not compile — restore the .bak file in $PLUGDIR"
  fi
fi

# ---------------------------------------------------------------- next steps
cat <<EOF

Done. Next:

  1. create the environment file
       cp "$ROOT/deploy/env.example" /etc/osint/osint.env   # or ~/.bashrc for a single-user host
       edit OSINT_WORKSPACE, OSINT_DASHBOARD_DIR, OSINT_DASHBOARD_EVENT_FILE

  2. start it
       export OSINT_DASHBOARD_DIR="$DASH"
       "$ROOT/tools/start.sh"
       # or: sudo cp deploy/systemd/*.service /etc/systemd/system/ && systemctl daemon-reload

  3. prepare the dark-web engine (optional but recommended)
       "$ROOT/deploy/onionclaw-setup.sh"
       python3 "$ROOT/tools/onionclaw/oc.py" status

  4. open http://127.0.0.1:5173 and give the agent work
       cd "$ROOT" && hermes -z "Hello"

Full sequence, including the public-URL and security notes: DEPLOY.md
EOF
