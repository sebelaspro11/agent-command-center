# OSINT Command Centre — application documentation

What this application is, what it does, who does what, and how an investigation
actually moves from a tasking brief to a reviewed report.

This is the reference document. The operational how-to is `RUNBOOK.md`, the
second-host install is `DEPLOY.md`, the learning design is `LEARNING.md`, and the
floor plan and motion constants are `dashboard/MOTION.md`.

---

## 1. What this is

A multi-agent open-source intelligence workspace with a live 3D command-room
viewer.

An instruction goes to a **Lead** agent. The Lead delegates to **six
specialists**, each of which collects, grades, structures or reports one kind of
artefact and nothing else. Every step streams into a **dashboard** that shows
eight desks occupied by animated robot analysts, each lit by the state and the
current activity its agent reported.

Two products come out of a run:

1. **Files on disk** under `cases/<CASE>/` — the actual intelligence product. A
   findings register per discipline, a graded register, an entity graph, and one
   consolidated report.
2. **A live status feed** — the dashboard. It is a viewer. Starting it starts no
   agent, and it never contains evidence.

The design principle throughout: **separation of disciplines is enforced by file
ownership, not by trust.** A collector cannot grade, a grader cannot collect, and
the Lead cannot write the report. Each of those four crossings is a known failure
mode with a real incident behind it, and each is blocked by who is allowed to
write which file.

---

## 2. The system at a glance

Four processes and one file they agree on.

```
                    you
                     │  tasking brief, or a prompt in the browser
                     ▼
        ┌────────────────────────────┐
        │  hermes agent (the runtime) │   runs the turn, spawns children
        │  Lead → 6 specialists       │   reads AGENTS.md + skills/
        └──────────┬─────────────────┘
                   │ lifecycle hooks: pre_llm_call, pre/post_tool_call,
                   │ subagent_start/stop, on_session_end
                   ▼
        ┌────────────────────────────┐
        │  osint-dashboard plugin     │   classifies each event onto one
        │  (~/.hermes/plugins/)       │   of eight stations, appends JSONL
        └──────────┬─────────────────┘
                   │  one JSON object per line
                   ▼
        dashboard/backend/data/hermes-events.jsonl
                   │
                   ▼
        ┌────────────────────────────┐
        │  backend (FastAPI) :8000    │   aggregates agent state,
        │  /api/status  /ws  /health  │   serves it over HTTP + WebSocket
        └──────────┬─────────────────┘
                   │ proxied by Vite on /api, /ws, /health
                   ▼
        ┌────────────────────────────┐
        │  frontend (Vite) :5173      │   React 19 + three.js
        │  the 3D floor and robots    │   reads nothing but the feed
        └────────────────────────────┘
```

The single path that matters when something looks broken: **the plugin writes the
event file, the backend reads it.** If the two disagree about the path, the
backend is healthy and every robot stays dark. Both honour
`OSINT_DASHBOARD_EVENT_FILE`, and the plugin reads it from the environment of the
process running the turn — the gateway.

| Component | Source in this repo | Runs as |
|---|---|---|
| Hermes agent | external, per-host install | `hermes` CLI + gateway |
| Event plugin | `dashboard/plugin/osint-dashboard/` | loaded by Hermes at start |
| Backend | `dashboard/backend/main.py` | uvicorn on `127.0.0.1:8000` |
| Frontend | `dashboard/frontend/` | Vite dev server on `:5173` |
| Report screen | `tools/report-screen.py` | static server on `:8787` |

---

## 3. Feature tour

### 3.1 The 3D floor

Eight stations arranged around a video wall and a raised command dais, plus a
briefing room and a break counter. Seven desks sit in the analyst rows and one
— COMMAND — sits above them on the dais, so the chain of command is legible from
the camera.

Each station has its own body language, not just its own colour: lean, head-scan
amplitude, typing rate, hunch and idle glance all come from
`dashboard/frontend/src/lib/roster.js`. A hood and visor, a low head-scan with a
heavy hunch and a slow typing rate (8 keys/s against 15 at the SOCMINT desk) make
the Dark Web desk read differently from the fast-sweeping collection desk.

Motion is exponential damping (`1 - exp(-lambda * dt)`), not frame-rate
dependent lerp, so the same posture settles in the same wall-clock time on 30 Hz
and 144 Hz hardware. `prefers-reduced-motion` is honoured. Details and the
tuning table are in `dashboard/MOTION.md`.

### 3.2 Live agent state

The backend reduces the event feed to one record per station:

| Field | Meaning |
|---|---|
| `status` | `IDLE`, `WORKING`, `THINKING` — the only three accepted |
| `activity` | one line, what the agent is doing now; absent means "unchanged", explicit `null` clears it |
| `tool_names` | tools in use on this step |
| `iteration` | step number within the turn |
| `last_event` | the hook that produced the update |
| `last_updated` | event timestamp |

The frontend's copy rules are strict: a station's blurb describes the *role* and
never the current task. The current task is only ever read from the feed, so the
screen cannot claim an agent is doing something the feed did not report.

### 3.3 Browser tasking

`POST /api/tasking` starts a `hermes -z` run from the dashboard, optionally scoped
to a case id. This **spends model tokens**, so it is off unless a token is
configured (`OSINT_TASKING_TOKEN`, or an `OSINT_TASKING_TOKEN=` line in
`OSINT_TASKING_TOKEN_FILE`). Without it the endpoint returns 503 — that is the
intended default, not a fault, because the frontend may be reachable through a
public tunnel with no login of its own.

`POST /api/tasking/cancel` stops a run properly: it terminates the turn's worker
processes and optionally restarts the gateway. Killing the `hermes -z` client
alone detaches it and leaves the investigation running, which is why the first
version of Stop appeared not to work.

### 3.4 Report on the big screen

When a run finishes, `tools/run-case.sh` calls `tools/present-report.sh`, which
serves the finished report read-only from `cases/` on `:8787` and shows it in a
kiosk browser window over the dashboard. The dashboard is untouched underneath
and returns when the kiosk closes. `--watch` flips the screen whenever a report
changes; `--wait` waits for one to appear.

### 3.5 Report delivery

Optional Telegram delivery (`tools/telegram-report.py`), opt-in per run:
`--telegram` sends, `--no-telegram` suppresses, and with no flag it asks once —
only when a terminal is attached. A delivery failure is reported as a delivery
problem and does not mark the investigation as failed.

### 3.6 Case validation and the learning loop

Every run is scored from its artefacts, not by asking a model whether it did
well. Three stages, all rule-based and auditable:

- **Measure** — `tools/validate-case.py`, eight checks: report integrity,
  requirement coverage, evidence-hash integrity, mechanical quote matching,
  failed-fetch misuse, artefact ownership, specialist coverage, schema validity.
- **Diagnose** — `tools/retrospective.py` maps each failing check to a failure
  class and an already-documented remedy, writing
  `cases/<CASE>/analysis/retrospective.{json,md}`. Runs automatically at the end
  of `tools/run-case.sh` and never fails the run itself.
- **Propose** — `tools/learn.py propose` drafts one additive lesson per
  agent-fixable finding into `learning/proposals/`.

Applying a lesson is a separate, gated step (section 9).

### 3.7 Optional public access

`tools/start.sh --public` adds a Cloudflare quick tunnel
(`tools/bin/cloudflared` is committed). The dashboard has **no login**: anyone
with the URL sees every agent's status, tool names and Hermes session IDs. It
does not serve case evidence, but it does expose operational metadata. Treat the
URL as a secret and kill the tunnel when done. `tools/PUBLIC-ACCESS.md` has the
procedure and the security note in full.

---

## 4. Agent attribution — who owns what

Attribution here means two separate things, and both are load-bearing:

1. **Role attribution** — which agent owns which artefact (this section).
2. **Source attribution** — which external skill material was used, refused, or
   excerpted, and under what licence (`skills/ATTRIBUTION.md`, section 7.3).

### 4.1 The seven roles

| Role | Owns | Explicitly does not |
|---|---|---|
| **Lead Intelligence Analyst** | Requirements, scope, sequencing, the case recommendation, the delegation record | Collect, grade, structure edges, write the report |
| **Web OSINT Specialist** | Open web pages, registries, filings: `WO-F-###` | Social platforms, Tor, grading, the report |
| **SOCMINT Specialist** | Public social posts, profiles, handles: `SOC-###` | General web collection, grading, the report |
| **Dark Web Specialist** | Onion services, closed forums, extortion and leak claims: `DW-###` | General web collection, grading, the report |
| **Verification Specialist** | Grading: `VF-###`, source reliability, credibility, confidence | Collect new material, write the report |
| **Link Analysis Specialist** | The entity graph: `REL-###`, `OBS-###` | Collect, write the report |
| **Reporting Specialist** | The consolidated report: `reports/<case>-report.md` | Collect, search the web, re-grade |

### 4.2 The exclusive-output rule

Each role owns exactly one kind of artefact. Writing another role's artefact
removes that role's independence, and the four ways this workspace fails are
exactly the four crossings:

| Artefact | Pattern | Written only by |
|---|---|---|
| Finding record | `WO-F-###`, `SOC-###`, `DW-###` | the three collectors |
| Graded register | `VF-###` and `verification_result` | Verification |
| Relationship edge | `REL-###` | Link Analysis |
| Report | `reports/<case>-report.md` | Reporting |
| Tasking brief | `collection/tasking-brief.md` | Lead |

- A collector that writes an edge has graded its own intuition.
- A grader that collects has graded its own work.
- A reporter that re-grades has overruled the grader.
- **A Lead that writes the report has removed the reviewer.**

The last one has actually happened here: the delegation budget refused the
Reporting child, the runtime advised "do the remaining work yourself", and the
Lead complied. Its own summary read as success. A query on `write_file` paths
caught it, not any self-review. The current Lead prompt closes that hole
explicitly and states that no budget condition licenses the Lead authoring the
report.

### 4.3 Runtime mapping — profile, station, declaration

| Profile (`agents/`) | Dashboard station | Skill (`skills/`) | Declaration the Lead must use |
|---|---|---|---|
| `lead-analyst.md` | `COMMAND` | `lead-analyst/` | *"You are the Lead Intelligence Analyst for …"* |
| `web-osint.md` | `COLLECTION` | `web-osint/` | *"You are the Web OSINT Specialist."* |
| `socmint.md` | `SOCMINT` | `socmint/` | *"You are the SOCMINT Specialist."* |
| `darkweb.md` | `DARK WEB` | `darkweb/` | *"You are the Dark Web Specialist."* |
| `verification.md` | `VERIFICATION` | `verification/` | *"You are the Verification Specialist."* |
| `link-analysis.md` | `KNOWLEDGE GRAPH` | `link-analysis/` | *"You are the Link Analysis Specialist."* |
| `reporting.md` | `REPORTING` | `reporting/` | *"You are the Reporting Specialist."* |

**The declaration is not cosmetic.** The plugin classifies a child by scanning
the front of its task text for a declared discipline of the shape
`<discipline> specialist|analyst|agent`. It does not read the `role` field,
because the workspace rules require `role: "leaf"` for every child and put the
discipline in the task. A child whose task does not open with the exact
declaration falls through to a keyword table, where COLLECTION and DARK WEB
outrank everything — which is why VERIFICATION, KNOWLEDGE GRAPH and REPORTING
used to appear broken while their events were actually being drawn on other
robots' desks.

### 4.4 The eighth station

The floor has eight robots but seven roles. `ANALYSIS` exists on the roster with
no profile, no skill and no delegation slot. Analytic judgement is exercised by
Verification (grading), Link Analysis (structure), Reporting (the labelled
Assessment) and the Lead (the recommendation). It is not a separate specialist,
and a run delegates six children, not seven. A run that never spawns an analyst
correctly produces no events for that desk.

### 4.5 `agents/*.md` are reference only

The role profiles under `agents/` are **not loaded at runtime**. Verified against
3,303 recorded tool calls: they were referenced zero times in any session from
2026-12-01 onward. They were superseded by `skills/` on 1 December. Read them to
understand scope and boundaries in one place; read the skill to understand what
an agent actually does. Where the two differ on method, the skill wins — it is
the file that runs.

---

## 5. The investigation workflow

Seven phases. The dependency order is not advisory: grading before collection
finishes produces grades of nothing, and structuring before grading lets an
unverified claim become an edge.

```
 1. Tasking brief        Lead reads cases/<CASE>/collection/tasking-brief.md
        │                target, constraints, requirements RQ-01…RQ-nn
        ▼
 2. Requirements         Lead confirms the set before spending any collection
        │                unanswerable-from-open-source says so now
        ▼
 3. Batch 1 — collect    3 children in parallel, one delegate_task call
        │                Web OSINT · SOCMINT · Dark Web
        │                → cases/<CASE>/collection/ + analysis/*-findings.md
        ▼
 4. Batch 2 — grade      2 children in parallel, once collection is on disk
        │                Verification grades · Link Analysis correlates graded only
        │                → analysis/verification-findings.md, link-analysis-findings.md
        ▼
 5. Batch 3 — report     1 child, once both registers exist
        │                Reporting writes reports/<case>-report.md
        ▼
 6. Lead review          Lead opens the report and checks it. Fails → back to
        │                Reporting. The Lead never rewrites it.
        ▼
 7. Human review         INTERNAL product. An analyst decides what it is for.
```

### 5.1 Phase 1 — the tasking brief

A brief is a Markdown file at `cases/<CASE>/collection/tasking-brief.md`. The
runner derives the case id from that path and **refuses** anything else, because
an earlier version hardcoded `CASE-002` and misfiled every other case's report.

A brief carries: case id, target, case type, open date, authority for the run,
why the target, binding constraints, a numbered requirement table with an owning
discipline per row, the output paths, the execution order, and a definition of
done. `templates/tasking-brief.md` is the blank template — copy it to
`cases/<CASE>/collection/tasking-brief.md` and fill it in. Case directories are
gitignored, so the template is the copy that travels with the repository.

### 5.2 Phase 2 — requirements before collection

The Lead confirms the requirement set. If a requirement cannot be answered from
open sources, that is stated *now* rather than after collection has been spent.
Requirements are `RQ-01` … `RQ-nn` and every finding must cite one; the validator
checks coverage per requirement, not in aggregate.

### 5.3 Phases 3–5 — three batches

| Batch | Children | Gate to start |
|---|---|---|
| 1 | Web OSINT, SOCMINT, Dark Web | Brief read, requirements confirmed |
| 2 | Verification, Link Analysis | All three collection findings files exist on disk |
| 3 | Reporting | Verification and Link Analysis findings exist on disk |

Batch sizes are 3, 2, 1 because the runtime allows 5 concurrent children
(`delegation.max_concurrent_children: 5`) and a finite total one-shot budget
(`delegation.oneshot_max_children`, 8 as configured on the reference host). The
Lead prompt tells the Lead to run each batch as one `delegate_task` call.

> The `lead-analyst` skill still documents that total budget as 5, which was the
> value during the runs it was written from. The config is the live number; the
> skill text is stale on this one point.

Verification is deliberately **never in the same child as collection** — a
collector defends its own work. Link Analysis receives graded findings only, so
an unverified claim cannot become an edge. Reporting receives the graded
registers, not raw collection, and must carry confidence forward without
upgrading it.

### 5.4 Phase 6 — Lead review

The Lead opens the report file itself and checks: requirement coverage complete,
record IDs present and sequential, no `TBD`, every claim carrying a source,
contradictions preserved, gaps stated, human-review line present. If it fails,
it goes back to the Reporting Specialist. The Lead does not patch it — fixing it
destroys the separation between author and reviewer. A child's self-report is
never evidence, and that applies to the report as much as to a findings register:
if the report exists and the Lead did not open it, it was not reviewed.

The Lead's own output is the delegation record: each child, its status, the
artefact it produced, and the result of the Lead's check of that artefact.

### 5.5 Phase 7 — human review

Every product is marked INTERNAL and needs human review before operational use.
The system produces a reviewed draft; it does not make decisions.

### 5.6 After the run

`tools/run-case.sh` then runs the retrospective (section 9), prints the artefacts, and
offers Telegram delivery. Exit status reflects the investigation, not the
scorer.

---

## 6. Agent instructions — the four layers

Behaviour is decided by four kinds of file. Knowing which one to edit is most of
the work.

| Layer | File | Read when | Who may change it |
|---|---|---|---|
| Workspace law | `AGENTS.md` | every session, injected | nobody automatically |
| Orchestration contract | `tools/lead-prompt.txt`, rendered by `tools/lead_prompt.py` | every case run | nobody automatically |
| Discipline method | `skills/<discipline>/SKILL.md` | child reads at task start | the learning loop, gated |
| Record contract | `schemas/*.json` | collectors and verifiers | nobody automatically |

`agents/*.md` sits outside this list: reference only, not loaded (section 4.5).

### 6.1 One orchestration contract

`tools/run-case.sh` and the dashboard's tasking console both start a case with
`hermes -z`. If each carried its own prompt they would drift, and a run started
from the browser would not get the role boundaries the shell run gets. So the
prompt lives in one place — `tools/lead-prompt.txt` — and is rendered by
`tools/lead_prompt.py` with the case id, workspace path, report path and tasking
text. The renderer fails loudly on an unrendered `{{PLACEHOLDER}}`.

The prompt states, in order: read your skill, execute the tasking, delegate six
specialists in three batches, open every child task with the exact declaration,
the boundary for each of the six, the authoring boundary, and the review checks.
It also anticipates the runtime's own advice — a delegation-budget error ends
with "Do the remaining work yourself in this session" — and closes it: that
licenses the Lead's review and delegation record, never the report.

### 6.2 Boundaries that outrank any instruction

These apply to every role and are repeated in `AGENTS.md`, the skills, and the
tasking briefs:

- **Public sources only.** No purchased databases, no breach data, no credentials.
- **No contact** with any named person, company or actor. No forms, emails, DMs.
- **No private individuals.** No home addresses, personal contact details,
  family, or employment information about people not acting publicly.
- **No re-identification.** No facial recognition or face-search to identify a
  person from a photograph. Same username on two platforms is not the same person.
- **No bypassing** paywalls, logins, CAPTCHAs or robots controls. Record the
  access failure — the failure is itself a finding.

### 6.3 The environment limit that is stated, not hidden

The Dark Web desk has a real collection engine (section 6.4), but a live Tor
circuit is not guaranteed on every host, and on the reference host it is absent:
the tor binary bootstraps to 10% and then every relay TLS handshake is dropped by
egress filtering, while TLS to ordinary hosts on the same port succeeds.

So the desk reports on public reporting *about* a claim and must say it did not
observe the source directly. The dashboard blurb says this on the desk itself,
the claim ladder (section 8.3) has no rung reachable by repeating someone else,
and the engine's guard exits non-zero rather than returning an empty result. A
blocked fetch and a genuine null are different findings and are never merged.

### 6.4 Dark web collection engine

`tools/onionclaw/` vendors OnionClaw v2.4.0 (Apache-2.0) — a Tor-routed search,
fetch and crawl engine with IOC extraction, MITRE ATT&CK mapping, STIX 2.1
export, risk scoring and entity graphing. The Dark Web Specialist reaches it only
through `tools/onionclaw/oc.py`, which enforces the workspace's boundaries at the
process boundary rather than trusting the prompt:

| Enforcement | Mechanism |
|---|---|
| No breach/PII analysis | `ask.py` modes `personal_identity` and `corporate` are refused before the engine runs |
| No case material to a third party | LLM pinned to local Ollama; cloud provider keys stripped from the child environment |
| No silent null from a wedged circuit | `search`/`fetch`/`crawl`/`renew` exit 3 unless a SOCKS CONNECT actually completes |

The last row is subtler than it looks, and the guard got it wrong once. A Tor
daemon whose relays are filtered still listens on 9050, still answers the SOCKS
greeting, and never builds a circuit — so a bare TCP connect says "up" while
every request hangs and then times out. Reporting that as available is how an
agent ends up recording a blocked fetch as "no source found".

The guard therefore distinguishes three states, not two:

| State | Meaning | Consequence |
|---|---|---|
| `UP` | a SOCKS CONNECT completed | `.onion` commands run |
| `WEDGED` | listening, greeting answered, no circuit | refuse with exit 3; relay traffic is being dropped |
| `DOWN` | nothing on the port | refuse with exit 3 |

`tools/onionclaw/test_guard.py` pins this with a fake SOCKS server that answers
the greeting and never completes a CONNECT — the exact shape of the bug.

Capability on the reference host, as reported by `oc.py status`:

| Capability | State |
|---|---|
| `.onion` search, fetch, crawl, circuit rotation | **available via obfs4 bridges** — direct relays are filtered, bridges are not |

Direct relay dialling is blocked on this host: the system tor on 9050 stalls at
10% because relay TLS handshakes read 0 bytes. `deploy/tor-bridge-setup.sh`
starts a second, user-space Tor on **9060** with seven obfs4 bridges; it
bootstraps 100% and carries real `.onion` traffic. `oc.py` probes 9050 then 9060
and uses whichever port can complete a SOCKS CONNECT, so the wedged system
daemon is skipped with no configuration.

Verified through the engine: `check.torproject.org` reports `IsTor: true`; a
DuckDuckGo `.onion` fetch returns HTTP 200 with 27 links; 14 of 17 search engines
answer and Tor66 returns real ransomware sites; circuit rotation succeeds.
| Clearnet collectors (CISA KEV) | available — 1,810 entries fetched live |
| IOC extraction, ATT&CK mapping, STIX export, graph, risk | available |
| Leak-site + group-infrastructure collectors | available — 100 victims, 1,145 group records fetched live (IPv4 only; see below) |
| Local LLM analysis (`threat_intel`, `ransomware`) | available — `qwen3.5:4b` via Ollama |

One real defect was found and fixed here. `api.ransomware.live` publishes an A
and an AAAA record with different backends: over IPv6 every path returns the
marketing site's HTML 404 page, over IPv4 the JSON. urllib3 preferred IPv6, so
the leak-site collector looked like a removed endpoint. The vendored
`ipv4_patch.py` forces IPv4 for clearnet; after it, a full sweep returned 1,810
KEV entries, 100 victims and 1,145 group records. The general lesson is recorded
in the provenance file: a 404 is not proof an endpoint was removed.

Carried openly rather than patched: the engine does not consult `robots.txt`
(the skill requires the child to check it), and the free API is documented as
personal use only at 1 request/minute per endpoint.

Licence trail, review method and verification: `tools/onionclaw/PROVENANCE.md`.

---

## 7. Skills reference

A skill is the executable procedure for one discipline: `skills/<name>/SKILL.md`,
plus an optional `references/` directory of deeper material. Children are told to
read the *skill*, never the role profile.

### 7.1 The six OSINT disciplines

| Skill | Purpose | Output |
|---|---|---|
| `lead-analyst` | Orchestrate the case: requirements, delegation, review, and a structured test of its own conclusion (assumptions, competing hypotheses, devil's advocacy) | the delegation record; **not** the report |
| `web-osint` | Open web pages, registries, filings; source hierarchy and per-claim corroboration | `analysis/web-osint-findings.md` |
| `socmint` | Public social content: accounts, narratives, timelines, preservation | `analysis/socmint-findings.md` |
| `darkweb` | Hidden services and extortion claims; allegation-to-confirmation ladder; guarded use of the vendored OnionClaw engine | `analysis/darkweb-findings.md` |
| `verification` | Grade every finding on three axes; assign confidence | `analysis/verification-findings.md` |
| `link-analysis` | Entities and documented relationships into a graph | `analysis/link-analysis-findings.md` |
| `reporting` | Consolidate graded findings into one report, contradictions preserved | `reports/<case>-report.md` |

Each ends with `<!-- learning:append-below -->`, which is the boundary the
learning gate enforces (section 9).

**Lead** — workflow, rules it enforces on others, and the delegation mechanics of
this runtime (max 5 children per batch, max spawn depth 1, so children cannot
delegate further; if the budget runs out before Reporting, run Reporting as a
separate `hermes -z` process rather than writing the report).

**Web OSINT** — primary-source identification and source hierarchy, one claim per
record, verbatim excerpt, collection timestamp, and an explicit query log so a
gap can be audited. Reference material covers geolocation, chronolocation,
archiving and a tool pointer file; face-search services are excluded outright.

**SOCMINT** — account and narrative analysis with posting time separated from
event time, preservation notes, and the rule that two accounts with the same
handle are not thereby the same person.

**Dark Web** — access test first, then the claim ladder A–D, lifecycle states
(`claim-posted`, `countdown`, `proof-published`, `data-published`, `removed`,
`denial`, `retracted`, `re-listed`), and records carrying a `rung`.

**Verification** — three axes, six results, single-source cap (section 8.2).
References: `attribute-claims.md` (claim-by-claim grading, four-value vocabulary
mapped onto the six-value set), `verify-image.md` (the artefact is the claim),
`fact-checker.md` (claim extraction). The skill explicitly refuses the
fact-checker's binary verdict and trust allowlist — coarser than the three-axis
model and carries no single-source cap.

**Link Analysis** — a closed 16-term relationship vocabulary with fixed direction,
a three-tier separation (direct / derived / co-occurrence), and a holding list for
matches it declines to admit.

**Reporting** — consolidates graded registers, preserves contradictions, states
gaps, and ends with a human-review line. It does not re-grade.

### 7.2 Output-style skills

`caveman`, `ultracave`, `megacave` compress chat output: answer first, filler
gone, every technical fact kept. Vendored from `JuliusBrussee/caveman`
(Apache-2.0), style only — no part of that repository's runtime was copied or
executed.

**The limit that makes it safe:** compression applies to chat and interim status
only. It never applies to anything under `cases/`. A compressed verification
register is a corrupted register, and a grade that lost a negation is worse than
any token it saved. Upstream's quoted savings (42.9%, 1.4–2.4×) are upstream's
measurements on upstream's harness, not reproduced here, and are not repeated as
fact.

### 7.3 Source attribution

`skills/ATTRIBUTION.md` is the audit trail for every external skill source:
licence, verdict, and landing place.

| Source | Licence | Verdict |
|---|---|---|
| `Ghongha007/osint-skills` | MIT | accepted — web-osint, verification, link-analysis |
| `nimrodfisher/data-analytics-skills` | MIT | accepted — reporting references |
| `JuliusBrussee/caveman` | Apache-2.0 | partial — output style only |
| HF `fdaudens/ai-journalism-skills` | not stated | partial — tool pointer only, face search excluded |
| `ScrapeCreators/social-media-research-skills` | MIT | partial — 2 of 13, API steps stripped |
| `dkyazzentwatwa/osint-ai` | NOASSERTION | **refused** — no reuse permission, and it teaches "same username = same person" |
| `skilldb.dev` data-visualization | none stated | **refused** — unattributed aggregator |

The refusals are documented with reasons, not just outcomes. `osint-ai` was
refused on two independent grounds: no licence, and a correlation method that
directly contradicts this project's re-identification rule. Copying from an
unattributed aggregator is exactly the sourcing error this system grades other
people's work for.

### 7.4 Dashboard skills

`agent/skills/` holds 13 three.js skills (fundamentals, geometry, materials,
lighting, animation, interaction, loaders, textures, shaders, post-processing,
performance, asset pipeline, react-three-fiber), pinned in `skills-lock.json` to
`CloudAI-X/threejs-skills`. These are for building and changing the 3D floor, not
for running investigations.

---

## 8. The evidence model

This is what makes the output an intelligence product rather than a research
summary.

### 8.1 Every finding is one atomic claim

One record, one assertion, stated once without hedging or interpretation. It
carries:

| Field | Rule |
|---|---|
| `finding_id` | `WO-F-###` / `SOC-###` / `DW-###` — prefix identifies the owning discipline |
| `requirement_id` | `RQ-nn` — every finding answers a requirement |
| `description` | the assertion, ≥10 characters, no interpretation |
| `assertion_class` | `fact-eligible` · `claim-by-interested-party` · `indicator` |
| `url` | a real URI, actually retrieved |
| `published_utc` | publication date, or `null` when genuinely absent |
| `collected_utc` | `YYYY-MM-DDTHH:MM:SSZ` |
| `excerpt` | **verbatim** supporting text. No paraphrase |
| `verification_status` | `unverified` · `single-source` · `corroborated` · `contested` · `orphaned` — collector-assigned and provisional |
| `confidence` | `High` · `Moderate` · `Low` — assigned once, by Verification |
| `access_failure` | why the source could not be retrieved, when it could not |

`schemas/finding.schema.json` enforces this with `additionalProperties: false`.

### 8.2 Grading — three axes, never collapsed

| Axis | Values | Scope |
|---|---|---|
| Source reliability | `A` completely · `B` usually · `C` fairly · `D` not usually · `E` unreliable · `F` cannot be judged | the publisher, domain-scoped |
| Information credibility | `1` confirmed · `2` probably true · `3` possibly true · `4` doubtful · `5` improbable · `6` cannot be judged | this claim |
| Analytical confidence | `High` · `Moderate` · `Low` · `N/A` | the analyst's judgement |

A reliable publisher can carry a doubtful claim. Grade both, separately.

Six results: `supported`, `partially supported`, `unsupported`, `contradicted`,
`not assessable`, `superseded`. `unsupported` means "no evidence found", **not**
"false"; `contradicted` means better-placed evidence indicates falsity. The two
are never interchanged, and an allegation is never converted into a confirmed
fact.

**Single-source cap:** a finding corroborated by only one source, however
reputable, is capped at **Low** confidence. You do not average past it.

Procedure per finding: open the cited URL yourself; check the publication date
against the claim's internal chronology; detect whether this is the origin or a
re-report of a sibling finding (twenty copies are one source); seek at least one
source with independent *access*, not just independent wording; run a
disconfirmation pass that searches specifically for evidence the claim is false;
then assign the result with a one-sentence reason.

### 8.3 The dark-web claim ladder

| Rung | Meaning |
|---|---|
| **A** | unsupported claim by an interested party |
| **B** | claim repeated by parties with no independent access |
| **C** | claim partly corroborated by one independent source |
| **D** | incident confirmed by a source independent of the claimant with its own access |

Repetition, coherence, plausibility, the seniority of the repeater and the
passage of time **never** move a claim up a rung.

### 8.4 Relationships are not associations

A `REL-###` edge asserts only that on the recorded date a named source documented
an association. It is not identity, control, wrongdoing or causation.

- **Direct** — a source states the relationship. Only this becomes an edge.
- **Derived** — inferred from a documented attribute; confidence capped below its
  inputs.
- **Co-occurrence** — same article, thread or victim list. **Not a relationship.**
  Recorded as `OBS-###`, excluded from the graph and from counts.

`evidence_refs` is never empty: an edge without a graded evidence reference is a
rejected record. The relationship vocabulary is a closed set of 16 terms with
fixed direction; if a relationship does not fit a term, it is recorded as an
observation rather than inventing a term.

### 8.5 The invariants that override convenience

- Every factual claim carries a real URL, publisher and publication date.
- A page that could not be opened is `unsupported`, with the failure recorded.
- Every statement is labelled: fact / claim by an interested party / analytical
  judgement.
- Repetition is not corroboration. Mirrors of one publisher are one source.
- Contradictions are preserved, never resolved by deletion. If two findings
  conflict, both stay in the register; the conflict *is* the finding.
- Gaps are findings. "No open source located" is a result, not a failure.

---

## 9. The learning loop

There are no weights to train. A run is a one-shot session; nothing from case A
reaches case B unless something writes it to disk. So learning here can only
mean one thing: **the procedural text improves between runs**, and the only text
the loop may change is `skills/`.

The naive design — let the agent review its own run and rewrite its own
instructions — has already failed here three times, each documented in
`LEARNING.md`: the Lead wrote the report, the reporting robot did collection, and
Stop did not stop. In every case the run's own summary read as success. So the
loop is split into three gated stages:

```bash
python3 tools/validate-case.py --newest          # measure, from artefacts only
python3 tools/retrospective.py --newest          # diagnose, rule-based
python3 tools/learn.py propose --case MY-CASE-2026
python3 tools/learn.py list
python3 tools/learn.py show <id>
python3 tools/learn.py apply <id>                # deliberate, separate step
```

### 9.1 Attribution of failures

A collector fault goes only to the discipline whose record was bad, read from the
`finding_id` prefix. One bad citation does not write three identical lessons.

| Failure class | Kind | Outcome |
|---|---|---|
| `capture-gap`, `quote-drift`, `schema-invalid` | agent-fixable | lesson for the collector that caused it |
| `requirement-dropped` | agent-fixable | lesson for `lead-analyst` |
| `report-stub`, `report-section-missing` | agent-fixable | lesson for `reporting` |
| `child-missing` | escalate | no lesson — check the delegation budget |
| `role-overreach` | escalate | no lesson — policy decision |
| `fetch-misuse` | escalate | no lesson — treat as a correctness incident |

### 9.2 The gate

Every skill ends with `<!-- learning:append-below -->`. Above it is human-owned
method; below it is `## Lessons from previous runs`. `apply` refuses a change
that:

- modifies anything above the marker (one byte is enough to refuse);
- shortens the file;
- removes a protected invariant (one per skill, e.g. *"Never invent a source"*,
  *"Do not write it yourself"*);
- would relax a rule — the appended text is scanned for `bypass`, `skip`,
  `override`, `write the report yourself`, `do the remaining work yourself`,
  `fabricate`, and similar;
- exceeds 12 lessons for that skill.

`tools/test-learning.py` attacks the gate six ways and all six are refused.

### 9.3 Reverting

Every applied lesson is a git commit:

```bash
git log --oneline | head
git revert HEAD        # undo the last applied lesson
```

`apply` reads the skill file, not the queue record, before acting — so a lesson
reverted out of a skill can be re-applied, and applying twice appends once.

---

## 10. The case directory contract

```
cases/<CASE-ID>/
├── collection/
│   ├── tasking-brief.md          what was asked, requirements, constraints
│   └── collection-log.md         every URL fetched, with OK / FAILED
├── analysis/
│   ├── web-osint-findings.md     WO-F-### records
│   ├── socmint-findings.md       SOC-### records
│   ├── darkweb-findings.md       DW-### records, with rungs
│   ├── verification-findings.md  VF-### grading, contradictions, failures
│   ├── link-analysis-findings.md entities, edges, holding list
│   └── retrospective.{json,md}   the scored diagnosis of the run
├── evidence/                     captured pages (gitignored)
└── reports/
    └── <case>-report.md          ★ the product. Read this first.
```

Read order for anyone picking up a case: the report, then the verification
register, then the specific findings file a claim came from. Every record carries
`finding_id`, `url`, `excerpt`, `verification_status` and `confidence`, so any
sentence in the report can be walked back to a page that was actually opened.

Case directories are **gitignored**. They name real people and are not published
to a remote; see `DEPLOY.md` §10.

### 10.1 Validation checks

`tools/validate-case.py` reads the artefacts and nothing else. Eight checks:

| Check | Question |
|---|---|
| report integrity | does the report exist, is it complete, does it end with a human-review line |
| requirement coverage | is every `RQ-` met, partial, or explicitly "no open source located" |
| evidence-hash integrity | do the captured pages still hash to what the register claims |
| mechanical quote matching | does each excerpt appear in the cited page |
| failed-fetch misuse | was a failed fetch cited as if it supported a claim |
| artefact ownership | did the right role write each file |
| specialist coverage | did every expected discipline produce its register |
| schema validity | do records satisfy `schemas/*.json` |

---

## 11. Operating it

```bash
# bring the stack up
tools/start.sh                 # http://127.0.0.1:5173
tools/start.sh --public        # + Cloudflare quick tunnel

# give the agent work
hermes -z "<instruction>"                                          # one turn
tools/run-case.sh cases/<CASE>/collection/tasking-brief.md         # full case
tools/run-case.sh cases/<CASE>/collection/tasking-brief.md --telegram

# read the results
sed -n '1,60p' cases/<CASE>/reports/<case>-report.md
grep -n '^### ' cases/<CASE>/analysis/web-osint-findings.md

# score and learn
python3 tools/validate-case.py --newest
python3 tools/retrospective.py --newest
python3 tools/learn.py propose --case <CASE>

# stop
tools/stop.sh
```

`RUNBOOK.md` is the full operator manual: tasking brief authoring, the tasking
console, role separation, delivery, troubleshooting.

---

## 12. Known limits

Stated because a system that hides its limits is graded the way it grades others.

- **No login on the dashboard.** A public tunnel exposes agent status, tool names
  and session IDs. Not evidence, but operational metadata.
- **Tor needs bridges here.** Direct relays are filtered (relay TLS reads 0
  bytes; clearnet TLS on the same port is fine). The system tor on 9050 stays
  `WEDGED`; the bridge instance on 9060 works. The bridge Tor is user-space and
  does not survive a reboot — re-run `deploy/tor-bridge-setup.sh`, or add it to a
  user crontab `@reboot`. Whether bridge traffic is acceptable on your network is
  a policy question for you, not a technical one.
- **Search is slow and partly dead.** 3 of 17 engines were unreachable when
  measured and a full `--alive` sweep still takes minutes, because dead engines
  each cost the full timeout. Use `--engines` with one or two known-good engines
  (Tor66, DuckDuckGo-Tor, OnionLand) rather than sweeping.
- **Clearnet sources may need IPv4.** `api.ransomware.live` serves the site's 404
  page over IPv6 and JSON over IPv4. The engine forces IPv4; a differently-built
  client on this host may not, and will misread every endpoint as removed.
- **The engine does not honour `robots.txt`.** The Dark Web skill requires the
  child to check it before crawling; that is a rule, not an enforced mechanism.
- **`ANALYSIS` has no specialist.** The desk exists on the floor and lights up
  only as a fallback classification. Do not read its idleness as a fault.
- **The delegation budget is finite.** Five concurrent children, a total one-shot
  budget (8 on the reference host). A six-child case fits in three batches; a
  larger one needs the Lead to run Reporting as a separate process.
- **The dashboard is a viewer.** Stale events replay stale state. If the screen
  shows activity, check the timestamps in the feed before believing it.
- **Everything is INTERNAL.** The product is a reviewed draft for a human
  analyst, not an operational decision.
- **Reports are only as good as the opened pages.** The validator can prove an
  excerpt appears in the page it cites; it cannot prove the page was authoritative.

---

## 13. Where to read next

| Document | For |
|---|---|
| `RUNBOOK.md` | operating the stack end to end |
| `DEPLOY.md` | standing it up on another server |
| `LEARNING.md` | the self-learning design and why the naive versions failed |
| `AGENTS.md` | the workspace law injected into every session |
| `agents/README.md` | role scope and boundaries in one place (reference only) |
| `skills/ATTRIBUTION.md` | external source licences, verdicts, refusals |
| `dashboard/README.md` | the viewer's components and build |
| `dashboard/MOTION.md` | floor plan, pose system, damping constants |
| `tools/osint-dashboard-fix/INSTALL.md` | the event bridge's classification fix |
| `tools/onionclaw/PROVENANCE.md` | the dark-web engine: what was taken, reviewed, restricted and found broken |
| `tools/PUBLIC-ACCESS.md` | the public tunnel, with its security note |
| `schemas/*.json` | the record contracts, in machine-readable form |
| `templates/tasking-brief.md` | the blank brief to copy into a new case |
