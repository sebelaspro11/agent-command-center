#!/usr/bin/env bash
# Stop everything started by tools/start.sh.
#
#   tools/stop.sh            # stop dashboard + tunnel
#   tools/stop.sh --local    # stop dashboard only, leave tunnel running
set -uo pipefail

if [[ "${1:-}" == "--local" ]]; then
  pkill -f 'node .*/vite' 2>/dev/null
  pkill -f 'sh -c vite' 2>/dev/null
  pkill -f 'uvicorn main:app' 2>/dev/null
  echo "dashboard stopped (tunnel left running)"
else
  pkill -f 'cloudflared tunnel' 2>/dev/null
  pkill -f 'node .*/vite' 2>/dev/null
  pkill -f 'sh -c vite' 2>/dev/null
  pkill -f 'uvicorn main:app' 2>/dev/null
  echo "dashboard and tunnel stopped"
fi

sleep 1
echo "remaining:"
ps -eo cmd | grep -E 'uvicorn main:app|vite|cloudflared tunnel' | grep -v grep || echo "  none"
