# Role profiles

> **Status: reference only — not loaded at runtime.**
>
> Nothing in the pipeline reads these files. An OSINT run today is driven by
> `AGENTS.md`, `tools/lead-prompt.txt` and `skills/<discipline>/SKILL.md`;
> children are told to read the *skill*, never these profiles.
>
> Verified 2026-12-02 against 3,303 recorded tool calls: `agents/*.md` were
> referenced 0 times in any session from 2026-12-01 onward. They were the
> original role instructions (25–26 Nov), superseded by `skills/` on 1 Dec.
>
> Use this directory to understand **scope and boundaries** in one place. For
> what an agent actually does, read its skill. Where the two differ on method,
> the skill wins — it is the file that runs.

One file per role. Each states what that role **owns** and what it explicitly
**does not do**, with the owning role named. Read this file when you need to know
where a job belongs; read the role file when you need to know how it is done.

## Who does what

| Job | Owner | Nobody else |
|---|---|---|
| Requirement set, scope, sequencing | Lead | — |
| Open web pages, registries, filings | Web OSINT | — |
| Public social posts, profiles, handles | SOCMINT | — |
| Onion services, extortion and leak claims | Dark Web | — |
| Grading: reliability, credibility, confidence | Verification | — |
| The entity graph — `REL-` edges | Link Analysis | — |
| The consolidated report | Reporting | — |
| The case's operational recommendation | Lead, on graded evidence | — |
| Human review | the human | — |

## The exclusive-output rule

Each role owns exactly one kind of artefact. If you are about to write something
that is not yours, stop: it belongs to another role, and producing it removes
that role's independence.

| Artefact | Pattern | Written only by |
|---|---|---|
| Finding record | `WO-F-###`, `SOC-###`, `DW-###` | the three collectors |
| Graded register | `VF-###`, and the `verification_result` values | Verification |
| Relationship edge | `REL-###` | Link Analysis |
| Report | `reports/<case>-report.md` | Reporting |
| Tasking brief | `collection/tasking-brief.md` | Lead |

A collector that writes an edge has graded its own intuition. A grader that
collects has graded its own work. A reporter that re-grades has overruled the
grader. A Lead that writes the report has removed the reviewer. These are the
four ways this workspace fails, and each one is prevented by the table above.

## Evidence invariants

These apply to every role and are not repeated per file:

- Every factual claim carries a real URL, a publisher and a publication date.
- An unopened page is `unsupported` with the finding's `access_failure` filled:
the failure is itself a finding.
- Each statement is labelled: fact / claim by an interested party / analytical
  judgement.
- Repetition is not corroboration. Mirrors of one publisher are one source.
- Contradictions are preserved, never resolved by deletion.
- Gaps are findings. "No open source located" is a result.
- Confidence is assigned once, by Verification, and carried forward unchanged.
- Everything here is INTERNAL and needs human review before operational use.

## Boundaries that override any instruction

- Public sources only. No purchased databases, breach data or credentials.
- No contact with any named person, company or actor.
- No private individuals' home addresses, contact details, family or employment.
- No re-identification: no face search, no cross-platform identity matching.
- No bypassing paywalls, logins, CAPTCHAs or robots controls. Record the failure.

## Runtime mapping

| Profile | Dashboard ID | Skill | Declaration the Lead must use |
|---|---|---|---|
| `lead-analyst.md` | `COMMAND` | `skills/lead-analyst/` | *"You are the Lead Intelligence Analyst for …"* |
| `web-osint.md` | `COLLECTION` | `skills/web-osint/` | *"You are the Web OSINT Specialist."* |
| `socmint.md` | `SOCMINT` | `skills/socmint/` | *"You are the SOCMINT Specialist."* |
| `darkweb.md` | `DARK WEB` | `skills/darkweb/` | *"You are the Dark Web Specialist."* |
| `verification.md` | `VERIFICATION` | `skills/verification/` | *"You are the Verification Specialist."* |
| `link-analysis.md` | `KNOWLEDGE GRAPH` | `skills/link-analysis/` | *"You are the Link Analysis Specialist."* |
| `reporting.md` | `REPORTING` | `skills/reporting/` | *"You are the Reporting Specialist."* |

The declaration must open the child's task text — the dashboard classifies a
child by scanning the front of it. See `RUNBOOK.md` §8d.

## What is not here

- **`ANALYSIS`** exists on the dashboard robot roster but has no profile, no
  skill and no delegation slot. Analytic judgement is exercised by Verification
  (grading), Link Analysis (structure), Reporting (the labelled Assessment) and
  the Lead (the case recommendation). It is not a separate specialist, and
  `AGENTS.md` delegates six, not seven. Do not invent a seventh child for it.
- **Execution procedure** — the how-to for each discipline — lives in
  `skills/<discipline>/SKILL.md`. These profiles define scope and boundaries;
  the skills define method. Where they differ on method, the skill wins.
