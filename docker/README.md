# Running the whole command centre in Docker

One `docker compose up` gives you the agent runtime, the 3D dashboard, browser
tasking, case runs, report presentation and Telegram delivery. Two containers,
plus an optional third for a public URL.

## What runs where

```
                host :8080
                    │
        ┌───────────▼────────────┐
        │  web (nginx)           │  static 3D frontend, no secrets
        │  proxies /api /ws      │
        └───────────┬────────────┘
                    │ compose network (not published)
        ┌───────────▼────────────┐
        │  agent                 │  Hermes gateway + FastAPI backend
        │  :8000 backend         │  API keys, model calls, case files
        │  ~/.hermes volume      │  plugin, config, auth
        │  ./cases volume        │  the intelligence product
        └────────────────────────┘
```

The split is deliberate. The container reachable from outside holds only static
files and a proxy config. Every secret, the agent runtime and the case data sit
in the container with no published port.

## Quick start

```bash
cp docker/.env.example docker/.env
chmod 600 docker/.env
$EDITOR docker/.env          # at minimum: one model API key

docker compose up -d --build
docker compose logs -f agent | head -40
```

Open <http://localhost:8080>. You should see the floor with eight desks. Give an
instruction from the Tasking panel only if you set `OSINT_TASKING_TOKEN`;
otherwise use the CLI:

```bash
docker compose exec agent bash -lc 'cd /opt/osint-intelligence && hermes -z "Hello"'
```

## The three keys, and what each one does

| Variable | Needed for | Consequence if unset |
|---|---|---|
| `DEEPSEEK_API_KEY` (or one of the other provider keys) | every agent turn | The dashboard runs and shows state, but no investigation can run. Hermes fails at the first model call. |
| `OSINT_TASKING_TOKEN` | starting a run from the browser | The Tasking panel returns 503 by design. This is the default and not a fault: a public dashboard that spends model tokens needs a gate. |
| `TELEGRAM_BOT_TOKEN` + `TELEGRAM_CHAT_ID` | pushing a finished report to a channel | The SEND button stays disabled; `telegram-report.py --check` reports what is missing. Nothing else is affected. |

One model provider is enough. The env example lists several; delete the blocks
you do not use, or `hermes --provider X -m Y` overrides per invocation.

### A note on the model key

The key is written into `$HERMES_HOME/.env` inside the volume at start, from the
container environment. It is not baked into an image layer: `.dockerignore` and
`.gitignore` both exclude `**/*.env`, so `docker history` on the built image shows
no key.

## Running a case

```bash
# a case needs a brief; the template is tracked
docker compose exec agent bash -lc '
  cd /opt/osint-intelligence &&
  mkdir -p cases/MY-CASE-2026/{collection,analysis,evidence,reports} &&
  cp templates/tasking-brief.md cases/MY-CASE-2026/collection/tasking-brief.md'

$EDITOR cases/MY-CASE-2026/collection/tasking-brief.md   # on the host

docker compose exec agent bash -lc '
  cd /opt/osint-intelligence &&
  tools/run-case.sh cases/MY-CASE-2026/collection/tasking-brief.md --telegram'
```

`cases/` is bind-mounted from the host, so the report appears at
`./cases/MY-CASE-2026/reports/` and survives `docker compose down -v`.

## Dark-web collection

Direct Tor relay traffic is filtered on many networks, and this container ships
the same bridge mechanism as the host install. It is **off by default**:

```bash
# in docker/.env
OSINT_START_BRIDGE_TOR=1
```

Then `docker compose up -d --force-recreate agent`. Check what you got:

```bash
docker compose exec agent bash -lc \
  'cd /opt/osint-intelligence && python3 tools/onionclaw/oc.py status'
```

`UP` means a circuit exists. `WEDGED` means Tor runs but its relays are
unreachable, and every `.onion` command will refuse rather than stall. Whether
bridge traffic is acceptable on your network is a policy decision; the image does
not assume it.

## Verifying a deployment

```bash
# backend health, through the published port
curl -s http://localhost:8080/health

# agent state: eight stations, all IDLE until a run starts
curl -s http://localhost:8080/api/status | head -c 400

# does the agent actually answer? this spends one model call
docker compose exec agent bash -lc 'hermes -z "Reply with the single word OK"'
```

If `/api/status` responds but every station stays `IDLE` after a run, the plugin
and the backend disagree about the event file. Both read
`OSINT_DASHBOARD_EVENT_FILE`, which compose sets to a single path for both.

## Public access: Cloudflare Tunnel + Access (optional)

The default install publishes `web` on **127.0.0.1 only**. To reach it from
another machine, do not widen that binding: start the `tunnel` profile, which
makes an outbound-only connection to Cloudflare. TLS terminates at Cloudflare
and Cloudflare Access requires a login before a request ever reaches nginx.

```bash
# 1. Cloudflare Zero Trust -> Networks -> Tunnels -> Create a tunnel
#    (choose the Docker connector; it prints a token)
# 2. Public hostname on that tunnel:  osint.example.com  ->  HTTP  ->  web:80
#    `web` resolves because cloudflared joins the compose network.
# 3. Zero Trust -> Access -> Applications -> Add self-hosted application
#    on the same hostname, with a policy (email OTP or your IdP).

# 4. put the token in docker/.env and start the profile
echo 'TUNNEL_TOKEN=eyJ...' >> docker/.env      # or edit it in place
docker compose --env-file docker/.env --profile public up -d --build

docker compose --env-file docker/.env --profile public logs -f tunnel
curl -sI https://osint.example.com/health       # 302 to the Access login until you sign in
```

What each layer is doing:

| Layer | Job | Consequence if skipped |
|---|---|---|
| Cloudflare edge | TLS certificate for the hostname | Plain HTTP across the internet |
| Tunnel | No inbound port on the host; cloudflared dials out | You must open 80/443 and patch a proxy |
| Access | Login in front of every path, `/api` and `/ws` included | Anyone with the URL sees agent status, tool names and session IDs |

WebSockets pass through Cloudflare and Access by default; the browser sends the
Access cookie on the `/ws` handshake. Check it the honest way: with a signed-in
session the robots should move; in a private window the page should redirect to
the login instead of connecting.

Notes:

- `TUNNEL_TOKEN` reaches only the tunnel container, never `agent`; the model key
  and tasking token never reach the tunnel. It lives in `docker/.env` (mode 600,
  gitignored, excluded from images), which is why the `--env-file` flag is on
  every profile command — compose does not read `docker/.env` on its own.
- The tunnel is **not** authentication. A tunnelled hostname without an Access
  application is a public dashboard.
- If the host sleeps or pauses, the tunnel drops with it. `restart:
  unless-stopped` reconnects when Docker starts again.
- Stop public access without stopping the stack: `docker compose --env-file
  docker/.env --profile public stop tunnel`.

## Volumes and what they hold

| Volume | Contents | Losing it costs |
|---|---|---|
| `hermes-home` (named) | Hermes config, auth, plugins, sessions | Re-onboarding the agent |
| `./cases` (bind) | Case directories: findings, grades, reports | The intelligence product |
| `./logs` (bind) | Run logs and usage JSON | Debug history |
| `./dashboard/backend/data` (bind) | The event feed | Dashboard history |
| `./learning` (bind) | Proposed and applied lessons | The learning loop's state |

`docker compose down` keeps all of these. `down -v` removes the named volume.

## Updating

```bash
git pull
docker compose build agent web
docker compose up -d
```

The images rebuild code, not data: `cases/` and `hermes-home` are volumes and are
untouched.

## Operations

```bash
docker compose ps
docker compose logs -f agent
docker compose exec agent bash            # a shell in the workspace
docker compose exec agent hermes gateway status
docker compose restart agent
docker compose down
```

The backend's Stop button terminates the gateway's turn workers, not just the
client. It needs `/proc` visibility, which is why `procps` is installed and why
the container runs as root rather than an unprivileged user.

## Known limits of this packaging

- **Runs as root.** The gateway writes its profile and the backend signals
  processes. A non-root user is possible but requires a user namespace and a
  `--userns` mapping; it is not the default and has not been tested here.
- **No login in the app.** `web` binds to loopback and serves plain HTTP on
  port 8080. For a public URL use the `tunnel` profile above, with Cloudflare
  Access in front; the dashboard exposes agent status, tool names and session
  identifiers, so a bare URL is not safe to share.
- **One process set per container.** If the gateway dies, the entrypoint stops the
  container so a restart policy brings the whole stack back, rather than leaving
  a backend serving state nothing updates.
- **The image is large.** Hermes pulls its own Python and Node toolchains via the
  official installer. Expect roughly 2 to 3 GB for the agent image, most of it
  the runtime, not this application.

## Troubleshooting

**`agent` restarts in a loop, logs end at "starting backend".** The backend venv
is missing or `main.py` moved. Rebuild: `docker compose build --no-cache agent`.

**Web loads, panels are empty, no events.** Check `curl -s localhost:8080/health`
then `docker compose logs agent | grep -i plugin`. The plugin writes the feed the
backend reads; a plugin that failed to install leaves both sides healthy and
disconnected.

**Tasking returns 503.** `OSINT_TASKING_TOKEN` is unset. That is the intended
default.

**`hermes gateway status` says not running.** The gateway exited at start; read
`docker compose exec agent cat /tmp/gateway.log`.

**`.onion` disabled when you expected it.** `oc.py status` will say `WEDGED` (Tor
running, relays filtered) or `DOWN` (nothing listening). Neither is a packaging
fault.
