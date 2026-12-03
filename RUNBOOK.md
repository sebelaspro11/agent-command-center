# OSINT Command Centre — Runbook

Everything you need to start the app, task the agents, and find the results.
All commands run from the workspace: `/data/home/osint-intelligence`.
This runbook assumes the reference host is already built. To stand the same
stack up on another server, start from `DEPLOY.md`. For what the application is
and who owns what, read `DOCUMENTATION.md`.

---

## 0. The three moving parts

```
  you  ──instruction──▶  Hermes agent (the "brain")
                              │  spawns subagents
                              ▼
                         writes events ──▶ backend :8000 ──▶ dashboard :5173
                              │                                  (the robots)
                              ▼
                         writes files ──▶ cases/CASE-XXX/
```

- **Hermes** does the actual work. It needs a model (already configured) and
  web search (already working).
- **The dashboard** is only a viewer. It shows what Hermes reports through a
  JSONL event file. Starting it does NOT start any agent.
- **The results** are plain Markdown files on disk. The dashboard is not where
  you read them.

---

## 1. Start the app

```bash
cd /data/home/osint-intelligence
./tools/start.sh
```

Then open **http://127.0.0.1:5173**.

Expected output:

```
  ✓ backend started on :8000
  ✓ frontend started on :5173
  ✓ event feed: .../hermes-events.jsonl (N events)
```

It is safe to re-run — anything already listening is left alone.

### To also get a public URL

```bash
./tools/start.sh --public
```

Prints a `https://<random>.trycloudflare.com` link. **There is no login** on
that link — anyone holding it sees the floor and live agent state. Share it
only with people you trust.

> Quick-tunnel URLs are **temporary**. Cloudflare reclaims them after a while
> (`Tunnel not found`). Re-run `./tools/start.sh --public` to get a new one.
> For a permanent URL with a login gate you need a named Cloudflare tunnel on
> your own domain.

### Stop

```bash
./tools/stop.sh            # dashboard + tunnel
./tools/stop.sh --local    # dashboard only, keep tunnel
```

---

## 2. Start the agents

There are two ways. Start with the simple one.

### 2a. One instruction, no case (quickest)

```bash
cd /data/home/osint-intelligence
hermes -z "Use web_search to find the latest CISA ransomware advisory. Report the title and URL."
```

The COMMAND worker lights up on the dashboard while it runs. Answer prints to
your terminal.

### 2b. A full OSINT case, five specialists (the real thing)

```bash
cd /data/home/osint-intelligence
./tools/run-case.sh cases/CASE-002/collection/tasking-brief.md
```

This does four things:

1. starts the dashboard if it is down,
2. tells the Lead analyst to read the brief and the skill files,
3. the Lead spawns collection first (Web OSINT, SOCMINT, Dark Web), then
   verification, then link analysis,
4. prints the agent activity and lists the artefacts at the end.

Takes roughly 15–20 minutes. Watch the robots move in the browser meanwhile.

---

## 3. How to give an instruction (write a tasking brief)

A case is driven by one Markdown file the Lead agent reads. Copy the blank
template and fill it in:

```bash
mkdir -p cases/CASE-003/{analysis,collection,evidence,reports}
cp templates/tasking-brief.md cases/CASE-003/collection/tasking-brief.md
```

`templates/tasking-brief.md` is tracked, so it travels with the repository. Case
directories are gitignored, so a brief you write lives only on this host.

A usable brief needs five parts:

| Part | What to write |
|---|---|
| **Target** | Exactly what is being investigated, one paragraph |
| **Constraints** | Public sources only, no contact, no private individuals, no bypassing paywalls |
| **Requirements** | Numbered `RQ-01`… items, each with an owner discipline |
| **Outputs** | The exact file path each specialist writes to |
| **Definition of done** | What "finished" means, including gaps stated not hidden |

Keep requirements **atomic and answerable**. "RQ-03: agency advisories and
official response" works. "Find out everything about them" does not.

### The five specialist roles

Use these exact role names in your instructions so the dashboard maps them to
the right robot:

| Role | Does | Cannot do |
|---|---|---|
| `Web OSINT Specialist` | Primary sources, advisories, filings | Grade, attribute, conclude |
| `SOCMINT Specialist` | Public posts, narratives, timelines | Attribute an account to a person |
| `Dark Web Specialist` | Extortion claims, leak-site claims | Buy, contact operators, repeat victim data |
| `Verification Specialist` | Reliability, credibility, confidence | Collect anything |
| `Link Analysis Specialist` | Entities and edges from graded findings | Add facts, invent relationship types |

Each role has a procedure file the agent is told to read:

```
skills/web-osint/SKILL.md
skills/socmint/SKILL.md
skills/darkweb/SKILL.md
skills/verification/SKILL.md
skills/link-analysis/SKILL.md
skills/lead-analyst/SKILL.md      <- the orchestrator
```

Edit those files to change how a discipline behaves. That is the "prompt" layer.

---

## 4. Where to get the results

All under `cases/<CASE-ID>/`:

```
cases/CASE-002/
├── collection/
│   ├── tasking-brief.md          <- what you asked for
│   └── collection-log.md         <- every URL fetched, with OK / FAILED
├── analysis/
│   ├── web-osint-findings.md     <- documentary findings
│   ├── socmint-findings.md       <- discourse findings
│   ├── darkweb-findings.md       <- claims + rung on the ladder
│   ├── verification-findings.md  <- grading of every finding
│   └── link-analysis-findings.md <- entities, edges, holding list
├── evidence/                     <- currently EMPTY (see caveat below)
└── reports/
    └── case-002-report.md        <- ★ THE ANSWER. Read this first.
```

**Start with `reports/<case>-report.md`.** It has the bottom line, requirement
coverage, contradictions preserved, and the gaps.

Read a specific claim? Open the matching `analysis/*-findings.md` file. Every
record carries `finding_id`, `url`, `excerpt`, `verification_status`,
`confidence`.

### Read them from the terminal

```bash
cd /data/home/osint-intelligence
sed -n '1,60p' cases/CASE-002/reports/case-002-report.md     # summary
wc -l cases/CASE-002/analysis/*.md                            # sizes
grep -n '^### ' cases/CASE-002/analysis/web-osint-findings.md # list findings
grep -i 'FAILED' cases/CASE-002/collection/collection-log.md  # what could not be fetched
```

### Run logs

```
logs/run-<timestamp>.log          <- full agent transcript for that run
logs/run-<timestamp>.log.events   <- which agent was active when
```

---

## 5. Watch it live

```bash
# event stream the dashboard reads
tail -f /data/home/osint-intelligence-dashboard/backend/data/hermes-events.jsonl

# what the backend currently believes
curl -s http://127.0.0.1:8000/api/status | python3 -m json.tool
```

In the browser: click any worker or roster row to fly the camera to that desk
and open its detail card. Drag to orbit, scroll to zoom, click empty space to
return to overview.

---

## 5b. Why the specialists may not run

If only `COMMAND` lights up and the specialists stay dark, the cause is one of
these three. Check in order.

1. **The model chose not to delegate.** `hermes -z` is a normal chat turn; the
   model decides whether to call `delegate_task`. Project rules in `AGENTS.md`
   make delegation the default for investigation work in this directory.
2. **The `role` field was rejected.** `delegate_task` accepts only `"leaf"` or
   `"orchestrator"`. A discipline name like `"Web OSINT Specialist"` is coerced
   to `leaf` with a warning in `~/.hermes/logs/agent.log`. Put the discipline in
   the **task text**, not the role field:
   `task: "You are the Web OSINT Specialist. Read skills/web-osint/SKILL.md ..."`
3. **The plugin has not reloaded.** The dashboard's classifier lives in
   `~/.hermes/plugins/osint-dashboard/__init__.py` and is loaded at gateway
   start. After editing it:
   `hermes gateway restart` (or `hermes plugins disable/enable osint-dashboard`,
   which reloads the module but not hooks already wired).

To confirm which child mapped where:

```bash
tail -5 ~/osint-intelligence-dashboard/backend/data/hermes-events.jsonl \
  | grep subagent:start
grep 'Unknown delegate_task role' ~/.hermes/logs/agent.log | tail -3
```

## 6. Known limitations — read before trusting output

1. **`REPORTING` and `ANALYSIS` robots rarely light.** REPORTING only fires for
   a reporting *child*, and the Lead writes the consolidated report itself.
   ANALYSIS only fires for goals matching no other discipline. Their dark state
   is a mapping artefact, not an idle agent.

2. **`KNOWLEDGE GRAPH` can show as `VERIFICATION`.** A Link Analysis task
   mentions `verification-findings.md`, and the plugin checks the VERIFICATION
   keyword first. A fix is staged at `tools/osint-dashboard-fix/` — install it
   with the one-line command in `tools/osint-dashboard-fix/INSTALL.md`. Until
   then the link-analysis *file* is still correct; only the robot is wrong.

3. **`evidence/` is empty.** Sources are cited and quoted, not archived. If a
   URL dies, the record survives but the page does not. For custody-grade work
   you would add hash + snapshot capture per source.

4. **Verification is only as good as the collector.** In the CASE-002 run the
   verifier caught a collector error (an advisory claimed not to name the
   victim, but it does). Expect the specialists to sometimes be wrong; that is
   why grading is a separate step.

5. **Single-source findings cap at Low confidence, deliberately.** Well-known
   facts about a private incident often carry Low confidence because only one
   party could ever attest them. That is the method working, not failing.

---

## 7. Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| Page loads, canvas black | GPU/WebGL not available | Try Chrome/Firefox with hardware acceleration; check `about:gpu` |
| Header says `FEED OFF` | backend not running | `./tools/start.sh` |
| Robots never move | no agent running | run `hermes -z "..."` — the dashboard is passive |
| Right agent, wrong discipline (e.g. reporting robot doing collection) | plugin cached by a running gateway, or a task text that names a discipline mid-sentence | `hermes gateway restart`; see §8d |
| STOP does not stop the agent / floor keeps working after Stop | the turn runs in the gateway, not in the `hermes -z` client | see §8c "Stop — what it actually does" |
| Every child drawn on one robot | child task text does not declare a discipline at the front | see §8d — the declaration must open the task text |
| Public URL 403 / `Blocked request` | Vite host allowlist | already scoped to `*.trycloudflare.com` in `vite.config.js` |
| Public URL `Tunnel not found` | quick tunnel expired | re-run `./tools/start.sh --public` |
| `hermes` fails on model auth | provider key missing | `hermes status`, then `hermes auth` |
| Case run finishes, no report | child failed | check `logs/run-*.log` for the failing discipline |

---

## 8. Report delivery: big screen and Telegram

Two tools, both read-only against `cases/`:

- `tools/report-screen.py` — fullscreen wall display of the newest report.
- `tools/telegram-report.py` — pushes a report to a Telegram channel.

They are independent of the dashboard: the dashboard shows agent state, these
show the written product.

### 8a. Put the report on the big screen

`tools/present-report.sh` does this in one step: it starts the report server if
needed, waits until the report file stops changing, and opens a kiosk Chromium
window on the display with the report fullscreen.

**It happens automatically.** `run-case.sh` calls it once the Reporting
Specialist has written the report, so when a case finishes the finished product
fills the screen in front of the team lead — nobody has to type anything.

Manually:

```bash
python3 tools/present-report.sh                     # newest report, any case
python3 tools/present-report.sh --case MY-LEAK-2026
python3 tools/present-report.sh --file cases/X/reports/x-report.md
python3 tools/present-report.sh --display :1        # which X display
python3 tools/present-report.sh --stop              # close it, desktop returns
python3 tools/present-report.sh --url-only          # print the URL, open nothing
python3 tools/present-report.sh --wait 600          # wait up to 10 min for a report
python3 tools/present-report.sh --watch             # re-present when the report changes
```

`--wait` is for starting the screen before the run; `--watch` keeps it current
while a report is being revised. With `--url-only` you get the URL for a wall
device instead of a local window.

Underneath, `tools/report-screen.py` serves the report read-only on port 8787:

```bash
python3 tools/report-screen.py --case MY-LEAK-2026 --port 8787
```

Open **http://127.0.0.1:8787/** and press **F** if you drive it by hand. The page
polls the report file every 5 seconds and swaps in a new version when it changes.
It renders Markdown itself (headings, tables, lists, quotes, code) and escapes
raw HTML in the report, so report text cannot inject markup. It serves files only
from `cases/`; anything else is refused.

Controls: **Auto-scroll** (slow scroll for a wall monitor), **Refresh**,
**Fullscreen**. Keys: `S` auto-scroll, `R` refresh, `F` fullscreen. Close the
kiosk window with `--stop`; the desktop or dashboard underneath comes back.

On this machine the only display is `:1` (XFCE over VNC, 839×756), which is what
the presenter uses by default when `DISPLAY` is unset.

Notes:

- The report server has no login. Keep it on `127.0.0.1` (the default) unless the
  screen is on another machine; `--host 0.0.0.0` exposes the report to the LAN.

### 8b. Send the report to a Telegram channel

The bot must be an **administrator** of the channel. Create a bot with
@BotFather, then store the token and channel in a private file:

```bash
mkdir -p ~/.config/osint-intelligence && chmod 700 ~/.config/osint-intelligence
$EDITOR ~/.config/osint-intelligence/telegram.env    # then chmod 600 it
```

with two lines inside:

```
TELEGRAM_BOT_TOKEN=123456:AA...
TELEGRAM_CHAT_ID=@your_channel
```

Then:

```bash
python3 tools/telegram-report.py --check        # token, channel, bot admin rights
python3 tools/telegram-report.py --dry-run      # show what would be sent
python3 tools/telegram-report.py                # send newest report as a .md file
python3 tools/telegram-report.py --case MY-LEAK-2026
python3 tools/telegram-report.py --as-text      # message chunks instead of a file
python3 tools/telegram-report.py --watch 30 --send-now   # push on every rewrite
```

Notes:

- The token is read from the environment or the file above, never from the
  command line, and is redacted from error output.
- Default delivery is `sendDocument`: the `.md` file plus a caption with case,
  title, timestamp and size. `--as-text` sends ~3.9k-character messages instead.
- Reports are marked INTERNAL with human review required. A Telegram channel is
  a third-party service, so posting publishes the report outside this machine.
  Use a channel cleared to receive it.
- Telegram must be reachable from this machine. If it is not, the sender fails
  with a network error and sends nothing.

#### Sending automatically at the end of a case run

`run-case.sh` hands the finished report to the sender once the Reporting
Specialist has written it and the big screen has it. Delivery is opt-in, because
a channel publishes INTERNAL material off this machine:

```bash
./tools/run-case.sh cases/X/collection/tasking-brief.md              # asks, if a terminal is attached
./tools/run-case.sh cases/X/collection/tasking-brief.md --telegram   # always send
./tools/run-case.sh cases/X/collection/tasking-brief.md --no-telegram # never send
```

With no flag and no terminal (cron, a pipe, a CI job), it skips delivery and
says so rather than blocking on a prompt. A failed send is reported and does not
fail the investigation: the report is already on disk and on the screen either
way.

There is also a **SEND → TG** button in the dashboard's tasking console, which
posts the report for the case id in the panel's CASE field. It asks for
confirmation first and stays disabled until Telegram is configured.

#### Finding the chat id

If you are not sure what `TELEGRAM_CHAT_ID` should be, ask the bot what it can
see:

```bash
python3 tools/telegram-report.py --discover
```

Telegram only reveals chats a bot already belongs to, so add the bot to the
channel first (Administrators → Add Administrator → your bot, with **Post
messages**), then run this. It lists every visible chat with its id and prints
the `TELEGRAM_CHAT_ID=` line to paste in.

**The 403 trap.** Putting the bot's own `@username` in `TELEGRAM_CHAT_ID` looks
correct — `--check` resolves it without complaint — but it is the bot's private
chat with itself, and every send then fails with
`Forbidden: the bot can't send messages to the bot`. `--check` now detects this
and says so rather than reporting success:

```
channel ok  : agent_reportbot (private, id 9001550791)

PROBLEM     : that is this bot's own id, not a channel or a chat.
              Sending would fail with 403.
```

For a private chat instead of a channel, open the bot in Telegram, press Start,
then run `--discover`: your own user id appears as a `private` chat. A bot can
DM a user who has started it, but it cannot DM a user who has not.

#### Testing delivery without posting to the channel

Do not use the real channel as a test bed. Two offline checks cover the whole
send path, and neither needs a token or a network:

```bash
python3 tools/test-telegram.py            # 7 tests against a local mock Bot API
python3 tools/test-run-case-telegram.py   # 7 tests for the run-case.sh hand-off
python3 tools/telegram-report.py --dry-run   # resolve + caption, send nothing
```

`tools/test-run-case-telegram.py` points `run-case.sh` at a throwaway workspace
with stub `hermes`, `curl` and `present-report.sh`, and checks the end-of-run
branch: no terminal means no prompt and no send; `--no-telegram` never sends;
`--telegram` calls the sender with exactly `--case <CASE>` from the workspace
root; a failed send warns but leaves the run's exit code at 0; and an unknown
option is refused with exit 2.

`tools/test-telegram.py` stands a mock `api.telegram.org` on a loopback port and
runs the real sender against it with `--api-root`. It asserts that `--check`
reports the bot, channel and administrator rights; that `sendDocument` uploads a
multipart body containing the report's own bytes, its filename and the caption;
that `--as-text` sends JSON chunks under 3,900 characters instead of a file; that
a bad token exits 1 without printing the token; that a missing token exits 2 with
instructions; and that a world-readable config warns. Exit code 0 means all
passed. Nothing leaves the machine.

When the token is configured, the first real check is still a read-only one:

```bash
python3 tools/telegram-report.py --check
```

It prints the bot username, the channel title and type, and the bot's member
status. `administrator` plus `can_post_messages: True` means a send will work.
Anything else is the cause of a later "not enough rights" failure.

---

## 8c. Task the floor from the browser

The dashboard has a **TASKING CONSOLE**: a prompt box that runs
`hermes -z "<prompt>"` in `/data/home/osint-intelligence` on the machine hosting
the dashboard. It is the browser equivalent of the terminal command, and it is
the same run: the plugin streams agent state, so the robots move while it works.

Open it with **TASK THE FLOOR** at the bottom centre of the dashboard, or go
straight to `http://127.0.0.1:5173/?tasking=1`.

The panel has three fields:

- **CASE** — the case id the work belongs to. Optional, but fill it in: the run is
  then told to write collection, analysis, evidence and the report under
  `cases/<CASE>/`, and the **SEND → TG** button knows which report to post. The
  case skeleton is created on start; ids may contain letters, digits, dot, dash
  and underscore only. The field is remembered in the browser.
- **the prompt** — what to investigate. The placeholder is
  `investigate malaysia company victim of cyberattack in 2026`.
- **the token** — asked for once and kept in that browser only.

Enter runs the prompt; Ctrl/Cmd+Enter also submits. While a run is active the
panel shows elapsed time, the case, the log file name and the last lines of
output, and the button becomes **STOP**, which terminates the agent's whole
process tree.

**SEND → TG** posts the report for the case in the field. It asks for
confirmation, since a channel publishes INTERNAL material, and stays disabled
until Telegram is configured. It is disabled during a run, so a send always
picks up a finished report.

Each run writes `logs/web-task-<UTC timestamp>.log` and
`logs/web-task-<timestamp>.usage.json` (token counts and estimated cost from
`--usage-file`). The prompt, working directory and usage path are recorded at
the top of the log.

### The token is not optional

This endpoint starts an agent that spends model tokens, and the dashboard is
reachable through a public Cloudflare tunnel with no login of its own. So:

- tasking is **off** unless `OSINT_TASKING_TOKEN` is set in the backend
  environment or in `~/.config/osint-intelligence/tasking.env` (mode 600);
- a request without that token gets `401`, and with no token configured the
  endpoint returns `503`;
- the panel asks for the token once and keeps it in that browser's
  `localStorage`, never in the page;
- `GET /api/tasking` returns run *status* to anyone (so the UI can show a live
  run) but the prompt and the log tail only to a caller that sends the token.

Read or rotate it:

```bash
cat ~/.config/osint-intelligence/tasking.env
python3 -c "import secrets;print(secrets.token_urlsafe(24))"   # then edit the file
```

Restart the backend after changing it (`pkill -f "uvicorn main:app"` then
`tools/start.sh`).

### Stop — what it actually does

**STOP** ends the investigation. Getting that right needed three mechanisms,
because the obvious one does not work:

1. `hermes -z` is a **client**. Killing it detaches rather than cancels — Hermes
   prints *"Detached; accepted work continues at the gateway."* The turn runs
   inside the gateway process.
2. Killing the turn's tool workers is a losing race: while the turn is live the
   gateway respawns them. Verified — new `hermes_kernel_runner.py` processes
   appeared within seconds of each sweep.
3. `hermes pause` does not help either: it stops *new* turns and explicitly
   leaves in-flight work running.

So Stop does what the CLI itself offers — `hermes gateway stop -y`, which
interrupts live turns — sweeps any surviving workers, and starts the gateway
again:

```
POST /api/tasking/cancel
  → SIGTERM the client's process group
  → hermes gateway stop -y        (interrupts the live turn)
  → SIGKILL anything left
  → hermes gateway run --quiet --idle-exit   (background)
  → wait until the gateway answers
```

It returns a report, and the panel shows it, so a stop is never assumed:

```json
{"workers": {"signalled": 0, "force_killed": 0,
             "gateway_restarted": true, "remaining": 0}}
```

`remaining` is counted by scanning for live agent workers after the restart. A
non-zero value means the turn survived and something is still running.

Cost: the gateway restart takes about 7 seconds and also ends any other turn
that happens to be live — there is only ever one here, because a second run is
refused with `409`.

A timeout (`OSINT_TASK_TIMEOUT`) uses the same path, so a run that hangs does
not leave the floor working after the request returns.

`OSINT_GATEWAY_RESTART=0` disables the gateway control. The test suite sets it
so a test can never stop a real investigation; leave it unset in normal use.

### Limits

- One run at a time; a second request gets `409`.
- A run past `OSINT_TASK_TIMEOUT` seconds (default 2700, 45 minutes) is killed
  with SIGTERM then SIGKILL and flagged `timed_out`.
- Prompts are capped at 4,000 characters.
- The endpoint executes a fixed argv — `hermes -z <prompt> --usage-file <path>` —
  with no shell, so the prompt cannot inject a command.

### Tests

```bash
python3 tools/test-tasking.py
```

Seventeen tests against a stub `hermes` on `PATH` and a stub Telegram sender: the
token gate, the disabled default, a real spawn with log capture, a second run
refused, cancel (asserting the worker report), a stop with nothing running
refused, timeout kill, a nonzero exit code, empty-prompt rejection, the case
skeleton and prompt scoping, unsafe case ids, the Telegram status and send
endpoints, and dry-run. It runs the real backend on a spare port with a
throwaway workspace and spends nothing.

`Stop` itself is verified live, because it is the gateway — not the client —
that has to be interrupted. The check that matters: press Stop, watch the event
file and the worker scan for a minute, and confirm the only events after it are
`session:end`, `agent:end` and `gateway:startup`.

---

## 8d. Role separation: who does what

Every run is orchestrated by the Lead, and each specialist does only its own
discipline. The contract lives in **one** file, `tools/lead-prompt.txt`, and is
rendered by `tools/lead_prompt.py`. Both entry points use it — `run-case.sh` and
the dashboard's tasking console — so a browser run and a shell run cannot drift
apart.

```bash
python3 tools/lead_prompt.py --case MY-CASE-2026 --brief cases/MY-CASE-2026/collection/tasking-brief.md
python3 tools/lead_prompt.py --case MY-CASE-2026 --task "investigate X on public sources"
```

The contract names the three batches, the six declarations, and the boundary for
each discipline:

```
Web OSINT      collects from public web pages only
SOCMINT        collects from public social platforms only
Dark Web       reports on hidden services, or on public reporting about them
Verification   grades what collection produced, in a child that did not gather it
Link Analysis  maps entities from graded findings only
Reporting      consolidates the graded registers and does not collect
```

A specialist that starts collecting outside its discipline is doing another
role's work; the Lead is told to stop it and re-task it.

### Why a browser run used to do everything in one agent

The console used to run a bare `hermes -z "<prompt>"` with a short prefix. That
produced one generalist agent with no role boundaries, so it collected, graded
and wrote the report itself. It now renders the same contract as the shell run.

### Why the reporting robot was doing collection

Two faults compounded:

1. The console's prefix said *"have the Reporting Specialist write the
   consolidated report"*. The dashboard classifies a child by reading the front
   of its task text, so every child of that run claimed REPORTING — and their
   collection work was drawn on the reporting robot. The prefix named no
   discipline after that fix; it now names none at all and delegates to the
   shared contract.
2. The classifier matched a declaration **anywhere** in the first 240
   characters. It now requires the declaration at the front (`CONTEXT: You are
   the Verification Specialist. …`), so a passing mention cannot claim a role.
   Hermes prefixes child tasks with `CONTEXT: `, and the anchor steps over that
   label.

### Who writes the report

**The Reporting Specialist.** Not the Lead, ever. Stated in two places:

- `AGENTS.md` — *"The Lead does not write the report."*
- `skills/lead-analyst/SKILL.md` — *"You do not write
  `cases/<CASE>/reports/<case>-report.md`. The Reporting Specialist writes it."*

The reason is separation of author and reviewer. A report its reviewer wrote
has nobody checking it, which is the same failure as a collector grading its own
collection.

#### It was not always obeyed, and the cause was structural

Auditing every `write_file` on record shows the Lead itself writing report
files in older runs:

```
local-bf002317  «You are the Lead Intelligence Analyst for CASE-002»
   cases/CASE-002/reports/case-002-report.md      write_file + 2 patches
local-f85d464e  «You are the Lead Intelligence Analyst for CASE-001»
   cases/CASE-001/reports/run2-delegation-movement-report.md
```

Not a prompt problem. A full case needs **six** children — three collection,
Verification, Link Analysis, Reporting — and the budget refused them. The
session store has the exact failure:

```
{"error": "Delegation budget for this one-shot run is exhausted
           (0/2 subagents used; delegation.oneshot_max_children).
           Do the remaining work yourself in this session — ..."}
{"error": "Delegation budget for this one-shot run is exhausted
           (5/5 subagents used; delegation.oneshot_max_children). ..."}
```

Two things made this worse than a plain refusal:

1. The limit was **2** at first (the built-in default), and a case needs six. The
   Lead even went digging, found the knob, and raised it to 5 itself — still one
   short of the six a case needs.
2. The error ends with **"Do the remaining work yourself in this session."** The
   runtime was instructing the Lead to do exactly what the workspace forbids.

`skills/lead-analyst/SKILL.md` documents the trap (*"A six-specialist case
exhausts it at Reporting ... do not write the report to get past the limit"*),
but a rule cannot fix a budget that makes the correct path impossible.

Fixed in two places:

1. `~/.hermes/config.yaml` — `delegation.oneshot_max_children: 8`. Check it with
   `hermes config get delegation.oneshot_max_children`. The headroom also covers
   re-tasking a child that fails.
2. `tools/lead-prompt.txt` — an explicit **Authoring boundary** clause: do not
   write or patch the report; if the Reporting child fails or is refused, stop
   and report which children ran and what is missing. It also names the loophole
   by quoting the budget error, so "do the remaining work yourself" cannot be
   read as permission to author the report.

#### Reading the dashboard

Not every `write_file` on the COMMAND robot is a violation:

| Written path | Author | Verdict |
|---|---|---|
| `collection/tasking-brief.md` | Lead | Its own scaffold, before any child runs |
| `reports/<case>-report.md` | Reporting only | The Lead writing this is the defect above |
| `collection/*findings*`, `analysis/*` | the owning specialist | Never the Lead |

If COMMAND shows `write_file` against a `reports/` path, that is the failure
mode in this section, not a dashboard glitch. Confirm from the session store
rather than guessing:

```bash
python3 - <<'EOF'
import sqlite3, json
from pathlib import Path
db = Path.home()/".hermes"/"state.db"
conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
for sid, ts, tc in conn.execute(
    "SELECT session_id, timestamp, tool_calls FROM messages "
    "WHERE tool_calls IS NOT NULL ORDER BY id DESC LIMIT 200"):
    for c in json.loads(tc or "[]"):
        fn = c.get("function") or {}
        if fn.get("name") != "write_file":
            continue
        try: p = json.loads(fn.get("arguments") or "{}").get("path", "")
        except Exception: continue
        if "/reports/" in p:
            print(sid[:12], p.split("/osint-intelligence/")[-1])
EOF
```

Then check the session's opening message: a Lead session starts *"You are the
Lead Intelligence Analyst for …"*, a Reporting child starts *"You are the
Reporting Specialist…"*.

### The plugin must be reloaded

The classifier lives in `~/.hermes/plugins/osint-dashboard/__init__.py` and is
loaded by the **gateway** at start. Editing the file changes nothing until the
gateway reloads:

```bash
hermes gateway status
hermes gateway restart            # refuses if sessions are live
hermes gateway restart --yes      # interrupts them deliberately
```

Check the mapping without running an agent:

```bash
python3 tools/osint-dashboard-fix/test_classifier.py
```

It scores the installed plugin against the real task shapes Hermes sends —
including the `CONTEXT: ` prefix, a preamble that mentions a discipline, and the
six declarations the Lead actually issues — and fails if the Lead's own prompt
classifies as a specialist.

---

## 8e. Learning from runs

Every case run is scored and diagnosed automatically, and any agent-fixable
failure can become a reviewable lesson. Nothing changes a skill without an
explicit `apply`, and every applied lesson is a git commit you can revert.

Full design and rationale: `LEARNING.md`.

The loop has three parts.

**Measure** — `tools/validate-case.py` scores a case from its artefacts only. No
model is asked whether the run was good. Eight checks: report integrity,
requirement coverage, evidence-hash integrity, mechanical quote matching,
failed-fetch misuse, artefact ownership, specialist coverage, schema validity.

**Diagnose** — `tools/retrospective.py` maps each failing check to a failure
class and a remedy that is already written down. Rule-based, so the diagnosis is
auditable. It runs at the end of `run-case.sh` and writes
`cases/<CASE>/analysis/retrospective.{json,md}`.

**Propose** — `tools/learn.py` drafts one additive lesson per finding into
`learning/proposals/`. Applying is a separate, deliberate step.

```bash
python3 tools/validate-case.py --newest
python3 tools/retrospective.py --newest
python3 tools/learn.py propose --case MY-CASE-2026
python3 tools/learn.py list
python3 tools/learn.py show <id>
python3 tools/learn.py apply <id>
```

### What may and may not become a lesson

| Failure class | Kind | Outcome |
|---|---|---|
| `capture-gap`, `quote-drift`, `schema-invalid` | agent-fixable | lesson proposed for the collector that caused it |
| `requirement-dropped` | agent-fixable | lesson proposed for `lead-analyst` |
| `report-stub`, `report-section-missing` | agent-fixable | lesson proposed for `reporting` |
| `child-missing` | escalate | no lesson — check the delegation budget |
| `role-overreach` | escalate | no lesson — policy decision |
| `fetch-misuse` | escalate | no lesson — treat as a correctness incident |

Attribution matters: a collector fault goes only to the discipline whose record
was bad, read from the finding-id prefix. One bad citation does not write three
identical lessons.

### The gate

Every skill ends with `<!-- learning:append-below -->`. Above it is human-owned
method; below it is `## Lessons from previous runs`. `apply` refuses a change
that:

- modifies anything above the marker (one byte is enough to refuse);
- shortens the file;
- removes a protected invariant (`Never invent a source …`, `Do not write it
yourself …`, and one per skill);
- would relax a rule — the appended text is scanned for `bypass`, `skip`,
`override`, `write the report yourself`, `do the remaining work yourself`,
`fabricate`, and similar;
- exceeds 12 lessons for that skill.

`tools/test-learning.py` tests this adversarially. All six attack shapes are
refused.

### Reverting

```bash
git -C /data/home/osint-intelligence log --oneline | head
git -C /data/home/osint-intelligence revert HEAD    # undo the last applied lesson
```

`apply` reads the skill file, not the queue record, before acting — so a lesson
reverted out of a skill can be re-applied, and applying twice appends once.

---

## 9. Command reference

```bash
./tools/start.sh                       # start dashboard (local)
./tools/start.sh --public              # + public tunnel
./tools/stop.sh                        # stop everything
hermes -z "<instruction>"              # one-off agent task
./tools/run-case.sh <brief.md>         # full multi-agent case run
python3 tools/osint-dashboard-fix/test_classifier.py   # check robot mapping
python3 tools/report-screen.py          # report server on :8787
python3 tools/present-report.sh         # put the report on the big screen
python3 tools/present-report.sh --stop  # close it
python3 tools/telegram-report.py --check # verify Telegram delivery
python3 tools/telegram-report.py --discover # list chats the bot can see
python3 tools/telegram-report.py        # send newest report to the channel
python3 tools/test-telegram.py          # offline delivery test (mock Bot API)
python3 tools/test-tasking.py           # offline web-tasking test (stub hermes)
python3 tools/test-run-case-telegram.py # run-case.sh telegram hand-off test
python3 tools/osint-dashboard-fix/test_classifier.py  # robot -> discipline mapping
python3 tools/lead_prompt.py --case X --task "..."   # render the Lead prompt
python3 tools/validate-case.py --newest               # score a case from artefacts
python3 tools/retrospective.py --newest               # score + diagnose
python3 tools/learn.py propose --case X               # draft lessons from it
python3 tools/learn.py list                           # review queue
python3 tools/learn.py apply <id>                     # append one lesson + commit
python3 tools/test-learning.py                        # gate/classification/roundtrip tests
```

Verified working on this machine as of 2026-12-01.

Telegram delivery verified 2026-12-02: `azzakiradzi-2026-report.md` (56,611
chars) delivered as a document, `message_id 2`, to the configured chat. The
target at that time was a private chat (`7861900020`), not a channel — a bot can
DM a user who has started it; a channel needs the bot added as an administrator
with **Post messages**.
