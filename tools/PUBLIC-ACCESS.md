# Public access via Cloudflare quick tunnel

**Status:** live. **Auth:** none. **TLS:** yes (Cloudflare edge).

## Current URL

```
https://accepting-minutes-pounds-persian.trycloudflare.com
```

This URL is **ephemeral**. It is valid only while the `cloudflared` process runs.
Restarting the tunnel produces a different random hostname.

## Security posture — read this

The dashboard has **no login**. Anyone with the URL sees:

- the 3D agent room and every agent's live status
- event names and tool names per step
- Hermes session IDs in the broadcast payload

It does **not** serve case evidence — `cases/CASE-001/**` stays on disk. But the
case is marked `INTERNAL — not for external release`, and the quick tunnel puts
operational metadata on the open internet behind nothing but an unguessable
hostname. Treat the URL as a secret. Kill the tunnel when you are done.

If you want a permanent URL **with** a login gate, use a named Cloudflare tunnel
plus Cloudflare Access, which requires your Cloudflare account and a domain on it.

## What is running

| Component | Bind | PID / command |
|---|---|---|
| backend (FastAPI) | `127.0.0.1:8000` | `backend/venv/bin/python -m uvicorn main:app` |
| frontend (Vite dev) | `0.0.0.0:5173` | `npm run dev -- --host 0.0.0.0 --port 5173` |
| tunnel | outbound only | `tools/bin/cloudflared tunnel --url http://127.0.0.1:5173` |

Only the frontend needs to be reachable; it proxies `/api`, `/ws` and `/health`
to the backend on loopback. The backend is never exposed directly.

## Start

```bash
# 1. backend
cd /data/home/osint-intelligence-dashboard/backend
setsid nohup ./venv/bin/python -m uvicorn main:app --host 127.0.0.1 --port 8000 \
  >/tmp/osint-backend.log 2>&1 </dev/null &

# 2. frontend on all interfaces
cd /data/home/osint-intelligence-dashboard/frontend
setsid nohup npm run dev -- --host 0.0.0.0 --port 5173 \
  >/tmp/osint-frontend.log 2>&1 </dev/null &

# 3. tunnel
setsid nohup /data/home/osint-intelligence/tools/bin/cloudflared tunnel --no-autoupdate \
  --url http://127.0.0.1:5173 >/tmp/cf.log 2>&1 </dev/null &

# 4. read the URL (allow ~15s and a few seconds for DNS propagation)
grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' /tmp/cf.log | head -1
```

## Verify

```bash
U=$(grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' /tmp/cf.log | head -1)
curl -s -o /dev/null -w 'root=%{http_code}\n' $U/
curl -s $U/health
curl -s $U/api/status | head -c 200

# WebSocket snapshot (expect 8 agents)
/data/home/osint-intelligence-dashboard/backend/venv/bin/python \
  /data/home/osint-intelligence/tools/ws_check.py "${U/https/wss}/ws"

# live streaming: listen while an agent runs
/data/home/osint-intelligence-dashboard/backend/venv/bin/python \
  /data/home/osint-intelligence/tools/ws_listen.py "${U/https/wss}/ws" 45 &
cd /data/home/osint-intelligence && hermes -z "Hello"
```

## Stop

```bash
pkill -f 'cloudflared tunnel'
pkill -f 'node .*/vite'
pkill -f 'uvicorn main:app'
```

Stopping `cloudflared` alone is enough to take the site off the internet.

## Config change made

`frontend/vite.config.js` gained `allowedHosts: ['.trycloudflare.com']` under both
`server` and `preview`. Without it Vite v8 answers `Blocked request. This host is
not allowed.` for any non-localhost Host header. The allowlist is scoped to that
one domain rather than set to `true`.

## Firewall note

The AWS Security Group was **not** touched. The tunnel is outbound-only, so no
inbound port needs opening. Ports 8000/5173 remain unreachable from the internet
directly — 5173 is bound to `0.0.0.0` for tunnel-side access only and should be
considered reachable by anything that can route to `172.16.0.2` on this host's
local subnet.

## Known limitation

`cloudflared` quick tunnels are rate-limited by Cloudflare and not intended for
production traffic. Expect occasional 429s under load.
