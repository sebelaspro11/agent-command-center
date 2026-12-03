#!/usr/bin/env bash
# Bring up the OSINT dashboard: backend, frontend, and (optional) public tunnel.
#
#   tools/start.sh            # local only  -> http://127.0.0.1:5173
#   tools/start.sh --public   # + cloudflare quick tunnel -> https://<random>.trycloudflare.com
#
# Safe to re-run: anything already listening is left alone.
set -uo pipefail

WORKSPACE="${OSINT_WORKSPACE:-/data/home/osint-intelligence}"
DASH="${OSINT_DASHBOARD_DIR:-/data/home/osint-intelligence-dashboard}"
EVENTS="${OSINT_DASHBOARD_EVENT_FILE:-$DASH/backend/data/hermes-events.jsonl}"

PUBLIC=0
[[ "${1:-}" == "--public" ]] && PUBLIC=1

ok()   { printf '  \033[32m✓\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$1"; }
bad()  { printf '  \033[31m✗\033[0m %s\n' "$1"; }

up() { curl -sf -o /dev/null --max-time 3 "$1"; }

echo "OSINT COMMAND CENTRE — startup"
echo

# ---------- 1. backend ----------
if up "http://127.0.0.1:8000/health"; then
  ok "backend already running on :8000"
else
  cd "$DASH/backend" || exit 1
  setsid nohup ./venv/bin/python -m uvicorn main:app \
    --host 127.0.0.1 --port 8000 >/tmp/osint-backend.log 2>&1 </dev/null &
  for _ in $(seq 1 20); do up "http://127.0.0.1:8000/health" && break; sleep 0.5; done
  if up "http://127.0.0.1:8000/health"; then ok "backend started on :8000"
  else bad "backend failed — see /tmp/osint-backend.log"; exit 1; fi
fi

# ---------- 2. frontend ----------
if up "http://127.0.0.1:5173/"; then
  ok "frontend already running on :5173"
else
  cd "$DASH/frontend" || exit 1
  setsid nohup npm run dev -- --host 0.0.0.0 --port 5173 \
    >/tmp/osint-frontend.log 2>&1 </dev/null &
  for _ in $(seq 1 30); do up "http://127.0.0.1:5173/" && break; sleep 0.5; done
  if up "http://127.0.0.1:5173/"; then ok "frontend started on :5173"
  else bad "frontend failed — see /tmp/osint-frontend.log"; exit 1; fi
fi

# ---------- 3. event feed ----------
touch "$EVENTS" 2>/dev/null
ok "event feed: $EVENTS ($(wc -l < "$EVENTS" 2>/dev/null || echo 0) events)"

# ---------- 4. tunnel ----------
URL=""
if [[ $PUBLIC -eq 1 ]]; then
  if pgrep -f 'cloudflared tunnel' >/dev/null; then
    URL=$(grep -ohE 'https://[a-z0-9-]+\.trycloudflare\.com' /tmp/cf.log 2>/dev/null | tail -1)
    if [[ -n "$URL" ]] && curl -sf -o /dev/null --max-time 8 "$URL/health"; then
      ok "tunnel already live"
    else
      warn "tunnel process present but not serving — restarting"
      pkill -f 'cloudflared tunnel'; sleep 2; URL=""
    fi
  fi
  if [[ -z "$URL" ]]; then
    rm -f /tmp/cf.log
    setsid nohup "$WORKSPACE/tools/bin/cloudflared" tunnel --no-autoupdate \
      --url http://127.0.0.1:5173 >/tmp/cf.log 2>&1 </dev/null &
    for _ in $(seq 1 40); do
      URL=$(grep -ohE 'https://[a-z0-9-]+\.trycloudflare\.com' /tmp/cf.log 2>/dev/null | head -1)
      [[ -n "$URL" ]] && break
      sleep 1
    done
    if [[ -n "$URL" ]]; then ok "tunnel: $URL"
    else bad "tunnel failed — see /tmp/cf.log"; fi
  fi
fi

echo
echo "Dashboard : http://127.0.0.1:5173"
[[ -n "$URL" ]] && echo "Public    : $URL   (no login — share the link only with people you trust)"
echo "API       : http://127.0.0.1:8000/api/status"
echo
echo "Next: give the agent work —  hermes -z \"<instruction>\""
echo "Full case run                —  tools/run-case.sh cases/CASE-XXX/collection/tasking-brief.md"
