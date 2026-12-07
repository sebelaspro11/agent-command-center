# Deploy the OSINT Command Centre on another server

This is the from-zero sequence for a second host: agent runtime, 3D floor, event
bridge, and the workspace it all sits on. It assumes a fresh Linux box and a
clone of this repository.

The reference host this was captured from runs Python 3.13.5, Node 22.23.3 and
Hermes Agent v0.23.4. Version floors are in step 1.

## 0. The four moving parts

Most of the confusion when this is moved comes from treating it as one app. It
is four processes and one file they agree on:

```
 1. hermes agent        the agent runtime. Runs turns, spawns specialist children
        |  hooks
 2. osint-dashboard     Hermes plugin. Turns lifecycle hooks into JSON events and
    plugin              appends them to ONE file
        |
        v
    backend/data/hermes-events.jsonl
        |
 3. backend (FastAPI)   reads the feed, aggregates eight agent states,
    :8000               serves /api/status and /ws
        |  proxied
 4. frontend (Vite)     React + three.js. The room, the robots, the motion
    :5173
```

The workspace — skills, role profiles, schemas, case directories — is what the
agent reads and writes. It is this repository. `hermes` must be started **with
the repository as its working directory**, or the specialists cannot find their
skill files.

The single point of failure to understand: the plugin writes the event file and
the backend reads it. If the two disagree about the path, the backend looks
healthy and every robot stays dark. `OSINT_DASHBOARD_EVENT_FILE` fixes the path
for both, and both must see it.

## 1. Host requirements

- Linux, x86_64.
- Python >= 3.11 (3.13.5 on the reference host). FastAPI 0.165 will not install
  on 3.10.
- Node >= 22.13, or 20.19.x. Vite 8 refuses to run below that. Check with
  `node -v` before anything else.
- `git`, `curl`.
- Outbound HTTPS. Hermes calls a model provider on every turn, and `npm ci`
  fetches from the npm registry.

Sizing: the dashboard is an idle web app; the agent is the only real consumer.
2 vCPU / 4 GB is comfortable for one investigation at a time. There is no
database and no queue.

## 2. Put the code on the host

```bash
sudo git clone <your-gitlab-url> /opt/osint-intelligence
sudo chown -R "$USER" /opt/osint-intelligence
cd /opt/osint-intelligence
```

The dashboard source is vendored in this repository at `dashboard/`. If you
would rather keep the original separate checkout, put it anywhere and point
`OSINT_DASHBOARD_DIR` at it — the scripts and the backend both honour that.

`/opt/osint-intelligence` is the convention used in the example files. Any path
works as long as `OSINT_WORKSPACE` and `OSINT_DASHBOARD_DIR` agree with it.

## 3. Install the Hermes agent

Hermes is not vendored here: it is a separate upstream project, installed per
host.

```bash
curl -fsSL https://hermes-agent.nousresearch.com/install.sh | bash
hermes --version
```

Then let Hermes do its first-run onboarding once. It asks for a model provider
and stores credentials in `~/.hermes/config.yaml` and `~/.hermes/auth.json`.
**Those two files are deliberately not in this repository** and must never be —
they are per-host secrets.

Two settings in `~/.hermes/config.yaml` matter for a full case:

```yaml
delegation:
  max_concurrent_children: 5
  oneshot_max_children: 5
```

The default fan-out is 3. `tools/run-case.sh` delegates six specialists; with a
limit of 3 it falls back to smaller batches, which is slower but still correct.

## 3b. Or run the whole stack in Docker

Everything below (sections 4 to 8) is for a host install. If you would rather run
the agent, the dashboard, tasking and Telegram delivery as containers, use the
packaging in `docker/` instead:

```bash
cp docker/.env.example docker/.env   # then add a model key
docker compose up -d --build
open http://localhost:8080
```

That path is self-contained and skips steps 4 to 8. See `docker/README.md` for
the two-container layout, the three keys and what each one disables when unset,
and the known limits of the packaging.

## 4. Prepare Python, Node and the plugin

```bash
cd /opt/osint-intelligence
deploy/install.sh --dry-run     # see what it will do
deploy/install.sh
```

It creates `dashboard/backend/venv`, installs `dashboard/backend/requirements.txt`,
runs `npm ci` in `dashboard/frontend`, creates the runtime directories, and
installs the plugin to `~/.hermes/plugins/osint-dashboard/` (backing up any
previous copy). It is idempotent and touches no config, token or secret.

Hermes loads plugins at process start, so a running gateway needs
`hermes gateway restart` to pick up a changed plugin.

## 4b. Prepare the dark-web engine

```bash
deploy/onionclaw-setup.sh --dry-run
deploy/onionclaw-setup.sh
python3 tools/onionclaw/oc.py status
```

This builds `tools/onionclaw/venv`, installs the engine's dependencies, and
writes a `.env` that pins analysis to **local Ollama** with no cloud provider
keys. It does not install Tor. A host without a circuit still gets the clearnet
collectors, IOC extraction, ATT&CK mapping and STIX export.

Read `oc.py status` before promising anyone `.onion` collection. It reports, per
capability, what actually works on this host. Any Tor SOCKS listener on 9050 or
9060 enables search, fetch and crawl with no code change; `ControlPort` adds
circuit rotation. Section 4c covers the case where direct relays are blocked.

The clearnet collectors need IPv4: `api.ransomware.live` serves JSON over IPv4
and the site's HTML 404 page over IPv6. The vendored `ipv4_patch.py` forces IPv4
so this works out of the box, but if you replace the HTTP layer, keep that in
mind — a 404 there means the wrong address family, not a removed endpoint.

A full sweep on a working host returns roughly: CISA KEV 1,810 · leak sites 100
victims · group infrastructure 1,145. If yours returns zeros across the board,
check `oc.py status` before assuming the feeds are empty.

`oc.py status` reports Tor in one of three states, and the middle one catches
people: `UP` (a circuit carried a request), `WEDGED` (the daemon runs and answers
the SOCKS greeting, but relay traffic is dropped, so nothing crosses), `DOWN` (no
daemon). `WEDGED` is what you get behind an egress filter, and it looks healthy
if you only check whether the port is open. The guard refuses `.onion` commands
in that state rather than stalling.

## 4c. Tor bridges, when direct relays are blocked

If `oc.py status` says `WEDGED`, direct relay traffic is filtered and a plain tor
install will never help. Bridges are unlisted entry points, so a filter that
blocks the public relay list has nothing to match on.

```bash
deploy/tor-bridge-setup.sh            # fetch bridges, start, verify
deploy/tor-bridge-setup.sh --status
deploy/tor-bridge-setup.sh --restart  # refetch bridges and restart
deploy/tor-bridge-setup.sh --stop
```

It needs **no root**. It starts a second Tor as your user on port 9060 with
`UseBridges 1` and seven obfs4 bridges from the Tor Project's moat service,
unpacking `obfs4proxy` from a .deb if the system does not have it. The system tor
on 9050 is left alone.

`oc.py` probes 9050 then 9060 and uses the first port that can complete a SOCKS
CONNECT, so no configuration is required — the wedged system daemon is simply
skipped. Measured on a filtered host after bridging: bootstrap 100%,
`{"IsTor":true}` from check.torproject.org, a DuckDuckGo `.onion` fetch returning
HTTP 200, and circuit rotation working.

The bridge Tor runs as your user, so it **does not survive a reboot**. Re-run the
script, or add it to a user crontab:

```
@reboot /opt/osint-intelligence/deploy/tor-bridge-setup.sh >/dev/null 2>&1
```

Whether bridge traffic is acceptable on your network is a policy decision, not a
technical one.

If direct relays are reachable on your host, the system daemon is enough:

```bash
sudo apt install tor
# add to /etc/tor/torrc:  ControlPort 9051  /  CookieAuthentication 1
sudo systemctl restart tor
python3 tools/onionclaw/oc.py check-tor
```

Then re-run `oc.py status` and confirm it says `UP` rather than assuming it.

## 5. Configure the environment

```bash
sudo mkdir -p /etc/osint
sudo cp deploy/env.example /etc/osint/osint.env
sudo chown "$USER" /etc/osint/osint.env
$EDITOR /etc/osint/osint.env
```

The three that matter most:

- `OSINT_WORKSPACE` — the repository checkout. The backend runs `hermes` here.
- `OSINT_DASHBOARD_DIR` — the dashboard source tree.
- `OSINT_DASHBOARD_EVENT_FILE` — the feed both sides share. Default inside the
  backend is `dashboard/backend/data/hermes-events.jsonl`, and the plugin's
  compiled default is an absolute path from the reference host, so **set this
  explicitly on a new machine**.

The plugin reads the variable from the environment of the Hermes process that
runs the turn — the gateway. Exporting it in one terminal is not enough if the
gateway was started earlier from another. Restart the gateway after changing it:

```bash
hermes gateway stop -y
hermes gateway run --quiet --idle-exit &
```

Optional, and both off by default:

- `OSINT_TASKING_TOKEN` (or a `OSINT_TASKING_TOKEN=...` line in
  `OSINT_TASKING_TOKEN_FILE`, chmod 600). Without it the browser tasking
  endpoint refuses to start a run — it spends model tokens and the frontend may
  be on the public internet.
- `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` for report delivery.

## 6. Start it

Foreground-friendly, same as the reference host:

```bash
cd /opt/osint-intelligence
export OSINT_DASHBOARD_DIR=/opt/osint-intelligence/dashboard
tools/start.sh              # local only
tools/start.sh --public     # plus a Cloudflare quick tunnel
```

For a server, install the unit templates instead:

```bash
sudo cp deploy/systemd/osint-backend.service \
        deploy/systemd/osint-frontend.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now osint-backend osint-frontend
```

Both are **templates**: edit `User`, the paths, and `PATH` to match the host
before enabling. They were written to match the reference layout and have not
been booted on a second machine.

Ports: backend on `127.0.0.1:8000`, frontend on `0.0.0.0:5173`. Only 5173 needs
to be reachable; it proxies `/api`, `/ws` and `/health` to the backend on
loopback. The backend should not be exposed directly.

## 7. Verify — in this order

```bash
curl -s http://127.0.0.1:8000/health
curl -s http://127.0.0.1:8000/api/status | head -c 300

# expect eight agents in the websocket snapshot
dashboard/backend/venv/bin/python tools/ws_check.py ws://127.0.0.1:5173/ws
```

Then prove the live path, which is the one that actually breaks:

```bash
cd /opt/osint-intelligence
hermes -z "Hello"
```

Watch `dashboard/backend/data/hermes-events.jsonl` grow and the COMMAND robot in
the browser change state. If the file grows but no robot moves, the backend is
reading a different file — compare `OSINT_DASHBOARD_EVENT_FILE` on both sides.
If the file does not grow, the plugin is not loaded: check
`~/.hermes/plugins/osint-dashboard/__init__.py` exists and that `hermes gateway
status` is healthy, then restart the gateway.

## 8. Publish, if you need a URL

`tools/bin/cloudflared` is committed (about 40 MB), so the quick tunnel works
out of the box:

```bash
tools/start.sh --public
grep -oE 'https://[a-z0-9-]+\.trycloudflare\.com' /tmp/cf.log | head -1
```

For anything beyond a demo, put the frontend behind a reverse proxy you control
with TLS **and authentication**, and keep the backend on loopback. In the Docker
packaging this is built in: the `tunnel` profile runs cloudflared outbound-only,
nothing binds beyond loopback, and Cloudflare Access enforces login. See
`docker/README.md`, "Public access". The steps below are the host-install
(no Docker) equivalent.

Security posture, unchanged from the reference host and worth stating plainly:
the dashboard has **no login**. Anyone with the URL sees every agent's status,
event and tool names, and Hermes session IDs in the broadcast payload. It does
not serve case evidence, but it does expose operational metadata. Treat the URL
as a secret, and do not leave a quick tunnel up.

If you serve `npm run build` output from a static server instead of the Vite dev
server, that server must proxy `/api`, `/ws` (with websocket upgrade) and
`/health` to `127.0.0.1:8000`, exactly as `dashboard/frontend/vite.config.js`
does. Also keep the `allowedHosts` entry if you put a Cloudflare hostname in
front of Vite — without it Vite answers *Blocked request. This host is not
allowed.*

## 9. Run a case

```bash
cd /opt/osint-intelligence
tools/run-case.sh cases/<CASE>/collection/tasking-brief.md
```

The brief must sit at `cases/<CASE>/collection/<name>.md`; the runner derives the
case id from that path and refuses anything else. It starts the dashboard if it
is down, runs the Lead analyst, prints events as they land, and the Reporting
Specialist writes `cases/<CASE>/reports/<case>-report.md`.

Create a new case from the tracked template:

```bash
mkdir -p cases/MY-CASE-2026/{collection,analysis,evidence,reports}
cp templates/tasking-brief.md cases/MY-CASE-2026/collection/tasking-brief.md
$EDITOR cases/MY-CASE-2026/collection/tasking-brief.md
```

## 10. What is not in this repository, by design

- `cases/` and `tudm-drug-cases/` — the entire case tree, gitignored. These
  name real people: subjects, roles, charges, contact material. They stay on the
  host that ran the investigation and are never pushed. A clone of this
  repository contains the tooling, not the work.
- `~/.hermes/config.yaml` and `~/.hermes/auth.json` — model provider and keys.
- `dashboard/backend/data/hermes-events.jsonl` — runtime feed, gitignored.
- `logs/` — run logs, gitignored.
- Any `.env` token file.

Treat a clone as publishable. Case material lives outside version control on
purpose; if you move a case to another host, copy the directory by hand.

## 11. Path contract

Only a few places still assume the reference host's paths. All are overridable
or relative:

| Location | Assumption | Override |
|---|---|---|
| `tools/start.sh`, `tools/run-case.sh` | workspace and dashboard paths | `OSINT_WORKSPACE`, `OSINT_DASHBOARD_DIR` |
| `dashboard/backend/main.py` | workspace and feed path | `OSINT_WORKSPACE`, `OSINT_DASHBOARD_EVENT_FILE` |
| `dashboard/plugin/osint-dashboard/__init__.py` | feed path | `OSINT_DASHBOARD_EVENT_FILE` |
| `tools/lead_prompt.py` | none — resolves the workspace from its own location | — |
| `skills/lead-analyst/SKILL.md` | none — says `<workspace>/skills/...` | — |

`tools/PUBLIC-ACCESS.md` and `tools/osint-dashboard-fix/test_*.py` still carry
the old absolute paths. They are documentation and test fixtures for the
reference host, not part of the runtime path.

## 12. Troubleshooting

**Robots move, nothing is really running.** The events are synthetic or stale.
Check the timestamps in the feed: the backend renders what is in the file, and
an old file replays old state.

**Backend healthy, all eight robots idle.** Plugin and backend disagree on the
event file. Set `OSINT_DASHBOARD_EVENT_FILE` in the gateway's environment,
restart the gateway, then run one instruction.

**A specific station never lights up.** No child was delegated to it, or the
task text did not begin with the declared discipline (`You are the Verification
Specialist. ...`). The mapping reads the task text, not the role, because the
workspace rules require `role: "leaf"`.

**`Blocked request. This host is not allowed.`** Vite is refusing the Host
header. Add the hostname to `server.allowedHosts` in
`dashboard/frontend/vite.config.js`.

**`oc.py` exits 3 and says no Tor SOCKS listener.** Tor is not running on this
host. That is a capability gap, not a bug: the engine refuses rather than
timing out per search engine and returning an empty list. Start Tor, or record
the access failure.

**`oc.py` says deps MISSING.** Run `deploy/onionclaw-setup.sh`. The engine has its
own venv; the system Python does not have `requests`.

**Tasking returns 503.** No `OSINT_TASKING_TOKEN` is configured. That is the
intended default, not a fault.

**`hermes: command not found` from the backend.** The systemd unit's `PATH` does
not include `~/.local/bin`, or Hermes is installed under a different user.

## 13. Reference documents

- `RUNBOOK.md` — how to operate the stack, start to finish, from the reference
  host: roles, tasking briefs, delivery, learning loop.
- `dashboard/MOTION.md` — floor plan and motion constants, if you want to
  change how the room looks or moves.
- `tools/PUBLIC-ACCESS.md` — the public-tunnel procedure as it was run on the
  reference host.
