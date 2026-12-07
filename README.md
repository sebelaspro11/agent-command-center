# OSINT Command Centre

A multi-agent open-source intelligence workspace with a live 3D command-room
viewer. A Lead agent delegates an investigation to six specialists; every step
streams to eight animated robot analysts on a control-room floor.

**Start with [`DOCUMENTATION.md`](DOCUMENTATION.md)** — what the app does, who
owns what, how an investigation runs, and what each skill is for.

## What it produces

Not a chat transcript. A case directory of files, in dependency order:

```
cases/<CASE>/
├── collection/tasking-brief.md      what was asked, with numbered requirements
├── analysis/*-findings.md           findings per discipline, graded, structured
└── reports/<case>-report.md         ★ the consolidated report. Read this first.
```

Every factual claim carries a URL, a publisher, a publication date and a verbatim
excerpt. Contradictions are preserved. Gaps are stated as findings.

## The separation that makes it work

Each role owns exactly one artefact and no other:

| Role | Writes | Never |
|---|---|---|
| Lead | requirements, delegation record | the report |
| Web OSINT / SOCMINT / Dark Web | `WO-F-` / `SOC-` / `DW-` findings | grades, the report |
| Verification | `VF-` grades and confidence | new collection |
| Link Analysis | `REL-` edges from graded findings | new collection |
| Reporting | the consolidated report | re-grades |

A collector that grades has graded its own work; a Lead that writes the report
has removed the reviewer. Both are blocked by file ownership, not by trust.

## Quick start

```bash
deploy/install.sh                      # venv, npm deps, Hermes plugin
cp deploy/env.example /etc/osint/osint.env   # edit paths
tools/start.sh                         # http://127.0.0.1:5173

# a case needs a brief; copy the template and fill it in
mkdir -p cases/MY-CASE-2026/{collection,analysis,evidence,reports}
cp templates/tasking-brief.md cases/MY-CASE-2026/collection/tasking-brief.md
tools/run-case.sh cases/MY-CASE-2026/collection/tasking-brief.md
```

A new host from zero: [`DEPLOY.md`](DEPLOY.md).

### Everything in Docker

The whole stack — agent runtime, dashboard, browser tasking, case runs — runs in
two containers (plus an optional third for a public URL) and needs nothing
installed on the host but Docker. Full reference:
[`docker/README.md`](docker/README.md). The short version: needs Docker with the
Compose v2 plugin and about 10 GB of free disk.

```bash
git clone https://github.com/sebelaspro11/agent-command-center.git
cd agent-command-center

cp docker/.env.example docker/.env
chmod 600 docker/.env
ln -sf docker/.env .env                # so `docker compose` reads it
$EDITOR docker/.env                    # put your model API key here

docker compose up -d --build           # first build: budget 10-20 minutes
open http://localhost:8080
```

**Where the API key goes:** in `docker/.env`, one line, no quotes:

```
DEEPSEEK_API_KEY=sk-...
```

That file is the only place. It is gitignored, excluded from image builds, and
mounted nowhere: the agent container reads it from its environment and copies the
provider keys into its own private profile at start. Use `OPENROUTER_API_KEY`,
`ANTHROPIC_API_KEY` or `OPENAI_API_KEY` instead if you prefer another provider —
then also change `HERMES_PROVIDER` and `HERMES_MODEL` on the two lines above it.
Step-by-step operation and troubleshooting: [`docker/README.md`](docker/README.md).

## Documentation map

| Document | Read it for |
|---|---|
| [`DOCUMENTATION.md`](DOCUMENTATION.md) | features, agent attribution, workflow, skills, evidence model |
| [`RUNBOOK.md`](RUNBOOK.md) | operating the stack, tasking briefs, delivery, troubleshooting |
| [`DEPLOY.md`](DEPLOY.md) | installing on another server |
| [`LEARNING.md`](LEARNING.md) | the gated self-learning loop and why naive versions failed |
| [`AGENTS.md`](AGENTS.md) | workspace law, injected into every session |
| [`agents/README.md`](agents/README.md) | role scope and boundaries (reference only) |
| [`skills/ATTRIBUTION.md`](skills/ATTRIBUTION.md) | external skill sources: licences, verdicts, refusals |
| [`dashboard/README.md`](dashboard/README.md) | the viewer's components |
| [`dashboard/MOTION.md`](dashboard/MOTION.md) | floor plan and motion system |

## Boundaries

Public sources only. No purchased databases, breach data or credentials. No
contact with any named person or actor. No private individuals. No
re-identification. No bypassing paywalls, logins, CAPTCHAs or robots controls —
the access failure is recorded instead.

Every product is INTERNAL and needs human review before operational use.

Case directories are gitignored: they name real people and are not published to
a remote.
