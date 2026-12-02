# Project rules — OSINT Intelligence

This file is injected into every agent session started in this directory. It
changes default behaviour. Read it as instructions, not description.

## How this workspace is organised

```
agents/          role profiles (prose)          skills/     executable procedures
cases/<ID>/      one directory per investigation
schemas/         record contracts
tools/           start, stop, run-case
```

A case directory holds `collection/`, `analysis/`, `evidence/`, `reports/`.

## Delegation is the default for investigation work

A single agent answering from its own knowledge is not an OSINT investigation.
When a request involves collecting, verifying, or reporting on a subject:

**Delegate. Do not do the work yourself.**

Use `delegate_task`. Two fields matter and they are not the same thing:

- **`role`** is a runtime role. It accepts only `"leaf"` or `"orchestrator"`.
  Anything else is rejected and coerced to `leaf` with a warning. Never put a
  discipline name here.
- **`task`** is where the discipline goes. Begin the task text with the exact
  discipline name, because the dashboard classifies a child by scanning its
  task text for discipline keywords.

```
role: "leaf"
task: "You are the Web OSINT Specialist. Read skills/web-osint/SKILL.md, then ..."
```

| Task must begin with | Skill the child is told to read |
|---|---|
| `You are the Web OSINT Specialist.` | `skills/web-osint/SKILL.md` |
| `You are the SOCMINT Specialist.` | `skills/socmint/SKILL.md` |
| `You are the Dark Web Specialist.` | `skills/darkweb/SKILL.md` |
| `You are the Verification Specialist.` | `skills/verification/SKILL.md` |
| `You are the Link Analysis Specialist.` | `skills/link-analysis/SKILL.md` |
| `You are the Reporting Specialist.` | `skills/reporting/SKILL.md` |

### When not to delegate

- A one-line factual question, a lookup, or a syntax query.
- A question about the workspace itself ("what does this file do").
- Continuing work a previous child already completed.

For those, answer directly. Delegation has a real cost in tokens and latency;
spawning five specialists to answer "what time is it" wastes both and is not a
sign of thoroughness.

### Order of work

Collection (Web OSINT, SOCMINT, Dark Web) runs first, in parallel. Verification
runs on what collection produced, in a separate child — never inside the
collector, because a collector defends its own work. Link Analysis runs on graded
findings only. Reporting consolidates last.

**The Lead does not write the report.** Reporting is a delegated child like the
other five, and it writes `reports/<case>-report.md`. The Lead commissions it and
then opens the file to check it; a Lead that writes the report has nobody
reviewing it. If the report fails review, it goes back to the Reporting
Specialist — the Lead does not rewrite it.

### Output style

`skills/caveman/SKILL.md` compresses chat output: answer first, filler gone,
every technical fact kept. It applies to interim status and to what you tell the
user.

It never applies to anything written under `cases/`. Registers, collection logs,
verification grades, and the report are full plain prose, always. A compressed
register is a corrupted register, and a grade or a gap statement that lost a
negation is worse than any token it saved. The evidence rules below outrank the
style skill.

## Evidence rules that override convenience

- Every factual claim carries a real URL, publisher and publication date.
- If a page could not be opened, mark it `unsupported` and say why. A plausible
  recollection is not a source.
- Label each statement: fact / claim by an interested party / analytical
  judgement. Do not let an inference drift into the fact column between drafts.
- Never upgrade a claim because it is repeated. Mirrors of one publisher are one
  source.
- Preserve contradictions. A resolved-looking report that hides a conflict is
  worse than one that shows it.
- Gaps are findings. "No open source located" is a result, not a failure.

## Boundaries

- Public sources only. No purchased databases, no breach data, no credentials.
- No contact with any named person, company or actor.
- No private individuals: no home addresses, personal contact details, family,
  or employment information about people who are not acting publicly.
- No re-identification. Do not use facial-recognition or face-search services to
  identify a person from a photograph.
- No bypassing paywalls, logins, CAPTCHAs or robots controls. Record the access
  failure instead.

## Output

Write into `cases/<CASE-ID>/`. The consolidated product goes to
`reports/<case>-report.md`. Do not report results only in chat — if it is not on
disk, it did not happen.

## Known environment facts

- The dashboard at `http://127.0.0.1:5173` is a viewer. It reads
  `~/osint-intelligence-dashboard/backend/data/hermes-events.jsonl` and shows
  agent state. Starting it starts no agent.
- Start the stack with `tools/start.sh`; run a full case with
  `tools/run-case.sh cases/<ID>/collection/tasking-brief.md`.
- There is no Tor connectivity on this machine. A Dark Web child can report on
  public reporting *about* a claim, but must say it did not observe the source
  directly.
