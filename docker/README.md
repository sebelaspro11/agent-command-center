# Running the whole command centre in Docker

One `docker compose up` gives you the agent runtime, the 3D dashboard, browser
tasking, case runs, report presentation and Telegram delivery. Two containers,
plus an optional third for a public URL.

## What runs where

```
                host 127.0.0.1:8080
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

## Operate it, step by step

Follow these in order. Steps 1-4 are one-time setup; steps 5-9 are the daily
loop.

### Step 0 — what the host needs

- Docker Engine 24 or newer, with the Compose v2 plugin (`docker compose version`).
- **About 10 GB of free disk, 15 GB to be comfortable.** The Hermes base image is
  4.7 GB, the first start writes about 0.5 GB into the agent's profile volume, and
  the build cache reaches roughly 2 GB. Check with `df -h /var/lib/docker` or
  `docker system df` before you start, not after the pull fails.
- Outbound internet on first start: the build pulls images and Python packages,
  and the agent's first boot prepares its own runtime.
- No Node, Python or Hermes on the host. Everything is inside the images.

### Step 1 — get the code

```bash
git clone https://github.com/sebelaspro11/agent-command-center.git
cd agent-command-center
```

`cases/` is gitignored, so a fresh clone starts with an empty case tree. Copy an
existing `cases/` directory over separately if you want the earlier work.

### Step 2 — create the environment file

```bash
cp docker/.env.example docker/.env
chmod 600 docker/.env
ln -sf docker/.env .env
```

`ln -sf` is not decoration. The compose file reads its settings (the published
port, the tunnel token) from the project-root `.env`, while the agent container
reads its keys from `docker/.env`. The symlink makes both the same file, so one
edit updates both. Without it `OSINT_HTTP_PORT` in `docker/.env` is silently
ignored and the app always comes up on 8080.

### Step 3 — put the API key in `docker/.env`

This is the only place a key is ever written by hand. Open the file:

```bash
$EDITOR docker/.env
```

Near the top, under `1. Model key`, fill in the key on the matching line. No
quotes, no `export`, no spaces around `=`:

```
HERMES_PROVIDER=deepseek
HERMES_MODEL=deepseek-v4-flash
DEEPSEEK_API_KEY=sk-your-key-here
```

One provider is enough. The file ships with DeepSeek active and several
alternatives commented out. To use a different provider, comment out the DeepSeek
block and uncomment exactly one other block — changing the key alone is not
enough, because `HERMES_PROVIDER` and `HERMES_MODEL` must name that provider:

```
#HERMES_PROVIDER=deepseek
#HERMES_MODEL=deepseek-v4-flash
#DEEPSEEK_API_KEY=

HERMES_PROVIDER=openrouter
HERMES_MODEL=anthropic/claude-sonnet-4
OPENROUTER_API_KEY=sk-or-...
```

Two optional keys live further down and can stay empty:

- `OSINT_TASKING_TOKEN` — generate with `openssl rand -hex 32` to enable the
  browser Tasking panel. Empty is the safe default: tasking returns 503.
- `TELEGRAM_BOT_TOKEN` / `TELEGRAM_CHAT_ID` — only for pushing reports to a
  channel.

What happens to the key: compose passes the file to the agent container as
environment variables; on start the entrypoint copies the provider keys into
`$HERMES_HOME/.env` inside the `hermes-home` volume (mode 600, owned by `hermes`)
and generates `config.yaml` from `HERMES_PROVIDER` / `HERMES_MODEL`. The key is
never in an image layer, because `.dockerignore` and `.gitignore` both exclude
`**/*.env`. `docker history` on the built image shows no key.

Do not commit `docker/.env`, and do not paste the key into the compose file.

### Step 4 — build and start

```bash
docker compose up -d --build
```

The first build is dominated by the 4.7 GB Hermes base image pull; budget 10-20
minutes on a fast link. It also installs two Python virtual environments and
builds the frontend with `npm ci`. Later builds reuse the cache and take under a
minute unless the base changed.

Watch the agent come up:

```bash
docker compose logs -f agent
```

Expect, in order: `no config.yaml ... generating a minimal one`, `plugin
installed`, `gateway up`, `starting backend`. When the log goes quiet, press
Ctrl-C — that stops the log view, not the container.

### Step 5 — open it and check it is alive

Open <http://localhost:8080>. You should see the floor with eight desks. Then:

```bash
curl -s http://localhost:8080/health            # {"status":"online",...}
curl -s http://localhost:8080/api/status | head -c 300   # 8 stations, IDLE
```

Check the key actually works — this spends one model call and is the only test
that proves the key is right:

```bash
docker compose exec agent hermes -z "Reply with the single word OK"
```

An `OK` means provider, model and key agree. If it fails, see Troubleshooting at
the end of this file.

Note the form: no `bash -lc`. A login shell on a Debian-based image resets `PATH`
and drops `/opt/hermes/bin`, so the login-shell variant fails with `hermes:
command not found` even though the agent is installed.

### Step 6 — run an investigation

A case needs a brief. Create the directory and copy the template:

```bash
docker compose exec agent sh -c '
  mkdir -p cases/MY-CASE-2026/{collection,analysis,evidence,reports} &&
  cp templates/tasking-brief.md cases/MY-CASE-2026/collection/tasking-brief.md'
```

Edit the brief on the host — `cases/` is bind-mounted, so the file is the same:

```bash
$EDITOR cases/MY-CASE-2026/collection/tasking-brief.md
```

Run it:

```bash
docker compose exec agent \
  /opt/osint-intelligence/tools/run-case.sh \
  /opt/osint-intelligence/cases/MY-CASE-2026/collection/tasking-brief.md
```

Add `--telegram` to push the finished report to the configured channel. The
written product appears on the host at
`cases/MY-CASE-2026/reports/MY-CASE-2026-report.md`; the robots on screen change
state as the run progresses.

### Step 7 — the daily controls

```bash
docker compose ps                     # what is up, and health
docker compose logs -f agent          # follow the agent
docker compose restart agent          # restart without changing config
docker compose stop                   # stop, keep everything
docker compose start                  # start again, no rebuild
docker compose down                   # remove containers, keep volumes
```

After editing `docker/.env`, `docker compose restart agent` is **not** enough:
restart reuses the container's original environment. Use
`docker compose up -d --force-recreate agent`, which recreates the container from
the file. The same applies to a changed `OSINT_HTTP_PORT`, with `web` as the
service name. `docker compose ps` shows the recreate happened.

### Step 8 — update

```bash
git pull
docker compose build agent web
docker compose up -d
```

Code is rebuilt; `cases/`, `logs/` and the `hermes-home` volume are untouched.

### Step 9 — remove it

```bash
docker compose down            # keeps cases, logs, hermes-home
docker compose down -v         # also deletes the hermes-home volume
```

`down -v` destroys the agent's config, auth and sessions: you will re-enter keys
and re-onboard. `cases/` is a host bind mount, so it survives both.

## Where each key goes, in one table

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

## Dark-web collection

Direct Tor relay traffic is filtered on many networks, and this container ships
the same bridge mechanism as the host install. It is **off by default**:

```bash
# in docker/.env
OSINT_START_BRIDGE_TOR=1
```

Then `docker compose up -d --force-recreate agent`. Check what you got:

```bash
docker compose exec agent python3 /opt/osint-intelligence/tools/onionclaw/oc.py status
```

`UP` means a circuit exists. `WEDGED` means Tor runs but its relays are
unreachable, and every `.onion` command will refuse rather than stall. Whether
bridge traffic is acceptable on your network is a policy decision; the image does
not assume it.

## Smoke test after any change

Run these three after an update, a restart or a config edit:

```bash
# backend health, through the published port
curl -s http://localhost:8080/health

# agent state: eight stations, all IDLE until a run starts
curl -s http://localhost:8080/api/status | head -c 400

# does the agent actually answer? this spends one model call
docker compose exec agent hermes -z "Reply with the single word OK"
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
docker compose --profile public up -d --build

docker compose --profile public logs -f tunnel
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
  gitignored, excluded from images), which compose reads through the root `.env`
  symlink from Step 2.
- The tunnel is **not** authentication. A tunnelled hostname without an Access
  application is a public dashboard.
- If the host sleeps or pauses, the tunnel drops with it. `restart:
  unless-stopped` reconnects when Docker starts again.
- Stop public access without stopping the stack: `docker compose --profile
  public stop tunnel`.

## Volumes and what they hold

| Volume | Contents | Losing it costs |
|---|---|---|
| `hermes-home` (named) | Hermes config, auth, plugins, sessions | Re-onboarding the agent |
| `./cases` (bind) | Case directories: findings, grades, reports | The intelligence product |
| `./logs` (bind) | Run logs and usage JSON | Debug history |
| `./dashboard/backend/data` (bind) | The event feed | Dashboard history |
| `./learning` (bind) | Proposed and applied lessons | The learning loop's state |

`docker compose down` keeps all of these. `down -v` removes the named volume.

## Operations

Step 7 above is the daily loop; these are the rest of the toolbox.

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

**`env file .../docker/.env not found`.** Step 2 was skipped. Run:

```bash
cp docker/.env.example docker/.env
chmod 600 docker/.env
ln -sf docker/.env .env
```

Then add a key, as in Step 3.

**Changed the key in `docker/.env` but the agent still fails.** The container kept
the old environment. Run `docker compose up -d --force-recreate agent`; a plain
`restart` does not apply env-file edits.

**`hermes gateway status` says not running.** The gateway exited at start; read
`docker compose exec agent cat /tmp/gateway.log`.

**`.onion` disabled when you expected it.** `oc.py status` will say `WEDGED` (Tor
running, relays filtered) or `DOWN` (nothing listening). Neither is a packaging
fault.
