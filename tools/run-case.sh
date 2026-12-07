#!/usr/bin/env bash
# Run one OSINT case end to end on the Hermes OSINT stack.
#
#   tools/run-case.sh cases/CASE-002/collection/tasking-brief.md
#   tools/run-case.sh cases/CASE-002/collection/tasking-brief.md --telegram
#   tools/run-case.sh cases/CASE-002/collection/tasking-brief.md --no-telegram
#
# Starts the dashboard if it is down, runs the Lead analyst against the brief,
# and prints the agent events as they land. Requires: hermes, the dashboard repo
# at ~/osint-intelligence-dashboard, and the osint-dashboard Hermes plugin.
#
# The Lead delegates six specialists in three batches and does not write the
# report: the Reporting Specialist does, and the Lead reviews it.
set -uo pipefail

BRIEF=""
TELEGRAM_FLAG="ask"

# Accept flags anywhere on the line; the first bare argument is the brief.
for arg in "$@"; do
  case "$arg" in
    --telegram)    TELEGRAM_FLAG="yes" ;;
    --no-telegram) TELEGRAM_FLAG="no" ;;
    -h|--help)
      echo "usage: $0 <path-to-tasking-brief.md> [--telegram|--no-telegram]"
      echo
      echo "  --telegram     send the finished report to the Telegram channel"
      echo "  --no-telegram  never prompt, never send"
      echo "  (default)      ask once at the end, only when a terminal is attached"
      exit 0 ;;
    -*) echo "error: unknown option: $arg" >&2; exit 2 ;;
    *)  [[ -z "$BRIEF" ]] && BRIEF="$arg" ;;
  esac
done

WORKSPACE="${OSINT_WORKSPACE:-/data/home/osint-intelligence}"
DASH="${OSINT_DASHBOARD_DIR:-/data/home/osint-intelligence-dashboard}"
EVENTS="${OSINT_DASHBOARD_EVENT_FILE:-$DASH/backend/data/hermes-events.jsonl}"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
LOG="$WORKSPACE/logs/run-$STAMP.log"

if [[ -z "$BRIEF" || ! -f "$BRIEF" ]]; then
  echo "usage: $0 <path-to-tasking-brief.md>" >&2
  exit 2
fi
BRIEF_ABS="$(cd "$(dirname "$BRIEF")" && pwd)/$(basename "$BRIEF")"

# Derive the case from the brief path: cases/<CASE>/collection/<brief>.md
# The prompt used to hardcode CASE-002, so any other brief still wrote its
# report into CASE-002. Refuse rather than misfile.
# Case IDs are not required to start with "CASE-": TUDM-DRUG-2026 and
# TEST-MOVEIT are real cases here. Validate the structure instead.
if [[ "$(basename "$(dirname "$BRIEF_ABS")")" != "collection" ]]; then
  echo "error: brief must live at cases/<CASE>/collection/<brief>.md" >&2
  echo "       got: $BRIEF_ABS" >&2
  exit 2
fi
CASE_DIR="$(dirname "$(dirname "$BRIEF_ABS")")"
CASE="$(basename "$CASE_DIR")"
if [[ "$(basename "$(dirname "$CASE_DIR")")" != "cases" ]]; then
  echo "error: case directory must sit under cases/" >&2
  echo "       got: $CASE_DIR" >&2
  exit 2
fi
if [[ ! "$CASE" =~ ^[A-Za-z0-9][A-Za-z0-9._-]*$ ]]; then
  echo "error: unusable case directory name: $CASE" >&2
  exit 2
fi
CASE_SLUG="$(printf '%s' "$CASE" | tr '[:upper:]' '[:lower:]')"
REPORT_REL="cases/$CASE/reports/$CASE_SLUG-report.md"

mkdir -p "$WORKSPACE/logs" "$CASE_DIR/reports"

ensure() { # name, health-url, start-command
  if ! curl -sf -o /dev/null --max-time 3 "$2"; then
    echo "starting $1 ..."
    eval "$3"
    for _ in $(seq 1 20); do
      curl -sf -o /dev/null --max-time 2 "$2" && break
      sleep 1
    done
  fi
  if curl -sf -o /dev/null --max-time 3 "$2"; then
    echo "  $1 ok"
  else
    echo "  $1 FAILED — see /tmp/osint-*.log" >&2
    return 1
  fi
}

ensure "backend"  "http://127.0.0.1:8000/health" \
  "cd '$DASH/backend' && setsid nohup ./venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 >/tmp/osint-backend.log 2>&1 </dev/null &"

# In Docker the frontend is served by the `web` container on its own port, not by
# a Vite dev server in this working tree. Trying to start one there fails (the
# build context excludes node_modules) and prints a FAILED line that is not a
# fault. Compose sets this to 1; a host install leaves it unset.
if [[ "${OSINT_SKIP_FRONTEND_CHECK:-0}" == "1" ]]; then
  echo "frontend check skipped (OSINT_SKIP_FRONTEND_CHECK=1; served by the web container)"
else
  ensure "frontend" "http://127.0.0.1:5173/" \
    "cd '$DASH/frontend' && setsid nohup npm run dev -- --host 0.0.0.0 --port 5173 >/tmp/osint-frontend.log 2>&1 </dev/null &"
fi

EVENT_START=$(wc -l < "$EVENTS" 2>/dev/null || echo 0)
echo "case:   $CASE"
echo "brief:  $BRIEF_ABS"
echo "report: $REPORT_REL"
echo "log:    $LOG"
echo "watching agent events ..."

(
  for _ in $(seq 1 600); do
    sleep 2
    tail -n +$((EVENT_START + 1)) "$EVENTS" 2>/dev/null \
      | grep -oE '"agent_id": "[^"]+", "status": "[^"]+"' \
      | sed 's/"agent_id": //; s/, "status": / -> /' \
      | sort -u
  done
) > "$LOG.events" &
WATCH=$!

cd "$WORKSPACE" || exit 1

# One orchestration contract, shared with the dashboard's tasking console. The
# prompt lives in tools/lead-prompt.txt and is rendered by tools/lead_prompt.py,
# so a browser run and a shell run cannot drift apart.
LEAD_PROMPT="$(python3 "$WORKSPACE/tools/lead_prompt.py" \
  --case "$CASE" --brief "$BRIEF_ABS")"
if [[ -z "$LEAD_PROMPT" ]]; then
  echo "error: could not render the Lead prompt" >&2
  kill $WATCH 2>/dev/null
  exit 1
fi

hermes -z "$LEAD_PROMPT" \
  2>&1 | tee "$LOG"

kill $WATCH 2>/dev/null
echo
echo "--- agent activity during this run ---"
sort -u "$LOG.events" 2>/dev/null | head -40
echo
echo "artefacts under cases/$CASE/analysis:"
ls -1 "$WORKSPACE/cases/$CASE/analysis/" 2>/dev/null || echo "  (none)"
echo
if [[ -f "$WORKSPACE/$REPORT_REL" ]]; then
  echo "report: $REPORT_REL ($(wc -l < "$WORKSPACE/$REPORT_REL") lines)"
  echo
  # The run is finished and the report is on disk, so put it where the team lead
  # can read it. Presentation failures must never fail the run itself.
  echo "presenting the report on the command-centre screen ..."
  "$WORKSPACE/tools/present-report.sh" --file "$WORKSPACE/$REPORT_REL" \
    || echo "  could not present automatically — run tools/present-report.sh manually" >&2

  # Telegram delivery is opt-in and off by default: a channel publishes the
  # report (marked INTERNAL) outside this machine, so it needs an explicit
  # yes. --telegram sends regardless; --no-telegram suppresses the prompt.
  SEND_TELEGRAM=0
  case "${TELEGRAM_FLAG:-ask}" in
    yes) SEND_TELEGRAM=1 ;;
    no)  SEND_TELEGRAM=0 ;;
    *)
      if [[ -t 0 ]]; then
        read -r -p "send this report to the Telegram channel? [y/N] " answer
        [[ "$answer" =~ ^[Yy] ]] && SEND_TELEGRAM=1
      else
        echo "telegram: skipped (no terminal to confirm; pass --telegram to send automatically)"
      fi
      ;;
  esac

  if [[ $SEND_TELEGRAM -eq 1 ]]; then
    echo
    echo "sending the report to Telegram ..."
    # The sender exits nonzero when the channel is not configured, which is a
    # delivery problem, not a failed investigation. Report it and carry on.
    if python3 "$WORKSPACE/tools/telegram-report.py" --case "$CASE"; then
      echo "  delivered: $CASE -> Telegram"
    else
      echo "  telegram delivery failed — run tools/telegram-report.py --check" >&2
    fi
  fi
else
  echo "report: MISSING — $REPORT_REL was not written" >&2
fi

# Phase 2 of the learning loop: score the case from its artefacts and record
# why it underperformed. Read-only against the case, writes only under
# cases/<CASE>/analysis/. Never fails the run — the investigation already
# happened, and a scorer error must not be reported as an investigation error.
echo
echo "--- retrospective ---"
RETRO_OUT="$(python3 "$WORKSPACE/tools/retrospective.py" "$CASE" 2>&1)"
RETRO_RC=$?
printf '%s\n' "$RETRO_OUT" | sed 's/^/  /'
if [[ $RETRO_RC -eq 0 ]]; then
  echo "  verdict: pass"
else
  echo "  verdict: fail — see cases/$CASE/analysis/retrospective.md" >&2
fi
echo
echo "to turn findings into reviewable lessons:"
echo "  python3 tools/learn.py propose --case $CASE"

echo "done. full output: $LOG"
