#!/usr/bin/env bash
# Put a finished case report on the command-centre screen, fullscreen.
#
#   tools/present-report.sh                          # newest report, any case
#   tools/present-report.sh --case MY-LEAK-2026
#   tools/present-report.sh --file cases/X/reports/x-report.md
#   tools/present-report.sh --wait 600               # wait for a report to appear
#   tools/present-report.sh --watch                  # flip the screen whenever a report changes
#   tools/present-report.sh --url-only               # print the URL, open nothing
#   tools/present-report.sh --stop                   # close the report window
#
# run-case.sh calls this automatically once the Reporting Specialist has written
# the report, so the team lead sees the finished product without anyone typing.
#
# The report is served read-only from cases/ by report-screen.py on :8787 and
# shown in a kiosk Chromium window; the dashboard underneath is untouched and
# comes back when the kiosk window closes.
set -uo pipefail

WORKSPACE="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PORT="${PRESENT_PORT:-8787}"
DISPLAY_TARGET="${DISPLAY:-:1}"
PROFILE="${HOME}/.cache/osint-report-kiosk"
PIDFILE="/tmp/osint-report-present.pid"
SCREEN_LOG="/tmp/osint-report-screen.log"
CASE=""
FILE=""
WAIT_SECONDS=0
WATCH=0
OPEN=1
STABLE_FOR=3

ok()   { printf '  \033[32m✓\033[0m %s\n' "$1"; }
warn() { printf '  \033[33m!\033[0m %s\n' "$1"; }
bad()  { printf '  \033[31m✗\033[0m %s\n' "$1"; }

usage() {
  # Print the leading comment block only, stopping at the first non-comment line.
  awk 'NR>1 { if ($0 !~ /^#/) exit; sub(/^# ?/, ""); print }' "${BASH_SOURCE[0]}"
  exit "${1:-0}"
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --case)      CASE="${2:-}"; shift 2 ;;
    --file)      FILE="${2:-}"; shift 2 ;;
    --port)      PORT="${2:-}"; shift 2 ;;
    --display)   DISPLAY_TARGET="${2:-}"; shift 2 ;;
    --wait)      WAIT_SECONDS="${2:-0}"; shift 2 ;;
    --watch)     WATCH=1; shift ;;
    --url-only)  OPEN=0; shift ;;
    --stop)      STOP=1; shift ;;
    -h|--help)   usage 0 ;;
    *) echo "unknown argument: $1" >&2; usage 2 ;;
  esac
done

# ---------- stop ----------
if [[ "${STOP:-0}" == "1" ]]; then
  if [[ -f "$PIDFILE" ]]; then
    kill "$(cat "$PIDFILE")" 2>/dev/null && ok "report window closed"
    rm -f "$PIDFILE"
  else
    pkill -f "osint-report-kiosk" 2>/dev/null && ok "report window closed" \
      || warn "no report window running"
  fi
  exit 0
fi

# ---------- 1. the report server ----------
screen_up() { curl -sf -o /dev/null --max-time 3 "http://127.0.0.1:$PORT/healthz"; }

if screen_up; then
  ok "report server already on :$PORT"
else
  setsid nohup python3 "$WORKSPACE/tools/report-screen.py" --port "$PORT" \
    >"$SCREEN_LOG" 2>&1 </dev/null &
  for _ in $(seq 1 40); do screen_up && break; sleep 0.25; done
  if screen_up; then ok "report server started on :$PORT"
  else bad "report server failed — see $SCREEN_LOG"; exit 1; fi
fi

# ---------- 2. which report ----------
# Ask the server the same question the page asks, so the shell and the browser
# can never disagree about which file is on screen.
query="/api/report"
[[ -n "$CASE" ]] && query="$query?case=$CASE"

pick() {
  if [[ -n "$FILE" ]]; then
    local abs="$FILE"
    [[ "$abs" != /* ]] && abs="$WORKSPACE/$FILE"
    if [[ -f "$abs" ]]; then printf '%s\n' "$abs"; return 0; fi
    return 1
  fi
  curl -sf --max-time 5 "http://127.0.0.1:$PORT$query" 2>/dev/null \
    | python3 -c 'import json, sys
try:
    d = json.load(sys.stdin)
except Exception:
    raise SystemExit(1)
if not d.get("ok"):
    raise SystemExit(1)
print(d.get("file", ""))' 2>/dev/null
}

REPORT="$(pick || true)"
if [[ -z "$REPORT" && "$WAIT_SECONDS" -gt 0 ]]; then
  echo "waiting up to ${WAIT_SECONDS}s for a report ..."
  deadline=$(( $(date +%s) + WAIT_SECONDS ))
  while [[ $(date +%s) -lt $deadline ]]; do
    REPORT="$(pick || true)"
    [[ -n "$REPORT" ]] && break
    sleep 2
  done
fi

if [[ -z "$REPORT" ]]; then
  bad "no report to present${CASE:+ for $CASE}"
  [[ -n "$CASE" ]] && echo "     expected: $WORKSPACE/cases/$CASE/reports/*.md" >&2
  exit 1
fi

# ---------- 3. wait until it stops growing ----------
# A report caught mid-write would show a half-document to the room.
stable_since=$(date +%s)
last_sig=""
while :; do
  if [[ ! -f "$REPORT" ]]; then bad "report disappeared: $REPORT"; exit 1; fi
  sig="$(stat -c '%s:%Y' "$REPORT" 2>/dev/null)"
  now=$(date +%s)
  if [[ "$sig" != "$last_sig" ]]; then
    last_sig="$sig"
    stable_since=$now
  elif (( now - stable_since >= STABLE_FOR )); then
    break
  fi
  sleep 1
done

case_name="$(basename "$(dirname "$(dirname "$REPORT")")")"
title="$(awk '/^# /{sub(/^# /,"");print;exit}' "$REPORT" 2>/dev/null)"
[[ -z "$title" ]] && title="$(basename "$REPORT")"

URL="http://127.0.0.1:$PORT/"
# Pin the page to the same file the shell resolved. Without this the browser
# would fall back to "newest report in any case" and show a different case.
urlencode() { python3 -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1]))' "$1"; }
if [[ -n "$FILE" ]]; then
  URL="$URL?file=$(urlencode "$REPORT")"
elif [[ -n "$CASE" ]]; then
  URL="$URL?case=$(urlencode "$CASE")"
fi

echo
ok "case    : $case_name"
ok "report  : ${REPORT#$WORKSPACE/} ($(wc -l < "$REPORT") lines, $(du -h "$REPORT" | cut -f1))"
ok "title   : $title"
ok "screen  : $URL"

# ---------- 4. present ----------
launch() {
  if [[ -f "$PIDFILE" ]]; then
    kill "$(cat "$PIDFILE")" 2>/dev/null
    sleep 0.5
  fi
  rm -rf "$PROFILE/Crashpad" 2>/dev/null

  DISPLAY="$DISPLAY_TARGET" setsid nohup chromium \
    --kiosk \
    --app="$URL" \
    --user-data-dir="$PROFILE" \
    --window-position=0,0 \
    --start-fullscreen \
    --no-first-run \
    --no-default-browser-check \
    --password-store=basic \
    --disable-session-crashed-bubble \
    --disable-features=TranslateUI \
    >>"$SCREEN_LOG" 2>&1 </dev/null &
  echo $! > "$PIDFILE"
  sleep 3
  if kill -0 "$(cat "$PIDFILE")" 2>/dev/null; then
    ok "report on screen $DISPLAY_TARGET (close it with: $0 --stop)"
  else
    bad "report window exited — see $SCREEN_LOG"
    return 1
  fi
}

if [[ "$OPEN" != "1" ]]; then
  echo "     open this URL on the big screen: $URL"
  exit 0
fi

launch

if [[ "$WATCH" == "1" ]]; then
  echo "watching for report changes; Ctrl-C leaves the current report on screen"
  sig="$(stat -c '%s:%Y' "$REPORT" 2>/dev/null)"
  while :; do
    sleep 5
    new_report="$(pick || true)"
    [[ -z "$new_report" ]] && continue
    REPORT="$new_report"
    new_sig="$(stat -c '%s:%Y' "$REPORT" 2>/dev/null)"
    if [[ "$new_sig" != "$sig" ]]; then
      sig="$new_sig"
      echo "$(date +%H:%M:%S) report updated: ${REPORT#$WORKSPACE/}"
      # The page polls the file itself, so only a case switch needs a reload.
      if ! kill -0 "$(cat "$PIDFILE" 2>/dev/null)" 2>/dev/null; then launch; fi
    fi
  done
fi
