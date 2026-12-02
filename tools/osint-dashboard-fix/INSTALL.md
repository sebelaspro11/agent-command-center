# osint-dashboard plugin fix — install and verify

Fixes the subagent → robot mapping in `~/.hermes/plugins/osint-dashboard/__init__.py`,
and adds a short "what is this agent doing right now" description to every event.

## What was wrong

The dashboard has eight robots. Four of them — VERIFICATION, ANALYSIS,
KNOWLEDGE GRAPH, REPORTING — never or rarely lit up. The event log shows all
four disciplines *do* get `subagent:start` events, so the children existed and
the hooks fired. The fault was in `_classify_agent`.

**Root cause.** The plugin's first pass (`_ROLE_MATCH`) inspected only the
`role` string. But Hermes never puts a discipline in `role`: the workspace
`AGENTS.md` requires `role: "leaf"` for every child, and puts the discipline in
the *task text* instead —

```
role: "leaf"
task: "You are the Verification Specialist. Read skills/verification/SKILL.md, then ..."
```

So pass 1 never matched anything in production (the old test passed 8/8 only
because it put `"Verification Specialist"` in the `role` field, which Hermes
does not do). Every child fell through to the keyword table, where COLLECTION
and DARK WEB outrank everything:

| Child | Task mentions | Keyword table picked |
|---|---|---|
| Verification | "Web OSINT **collection** findings" | COLLECTION |
| Verification | "**ransomware** leak-site claim" | DARK WEB |
| Link Analysis | "graded **verification** findings" | VERIFICATION |
| Reporting | "the **collection** … handoffs" | COLLECTION |
| Reporting | "**ransomware** incident findings" | DARK WEB |

That is why VERIFICATION, KNOWLEDGE GRAPH and REPORTING appeared broken: their
events were being drawn on the COLLECTION, DARK WEB and VERIFICATION robots.
The robot for a discipline was not idle — a different robot was wearing its work.

## What the patch changes

1. `_ROLE_MATCH` now matches a **declared discipline** — `<discipline>
   specialist|analyst|agent` — at the front of `role + goal` (240 chars), not
   the role alone. Requiring the "specialist/analyst/agent" shape means a late
   "hand this to the reporting specialist" cannot hijack the match.
2. `KNOWLEDGE GRAPH` is tested before `ANALYSIS` because "Link Analysis
   Specialist" ends in the word "Analysis".
3. The keyword table is unchanged and remains the fallback when no discipline is
   declared.
4. Every emitted event may now carry an `activity` string: a one-line
   description of what the agent is doing. `tool:start` maps the tool to a
   phrase ("Searching public sources"), `subagent:start` derives it from the
   task text with the delegation boilerplate stripped, and idle/stop events
   clear it.

The event schema is additive: `activity` is present only when it changes, and an
explicit `null` clears it. Older readers that ignore unknown keys are unaffected.

## Test result

```bash
cd /data/home/osint-intelligence/tools/osint-dashboard-fix
python3 test_classifier.py    # 12 classification cases + activity text
python3 test_pipeline.py      # hooks -> JSONL -> backend /api/status
```

Before install the live plugin scored **7/12** — misrouting exactly the
disciplines reported as broken. After install, both suites pass. `test_pipeline.py`
drives the real hooks through the real backend on a scratch event file and
asserts all six disciplines report WORKING with a description; it also fails if
the live feed grows, so it cannot corrupt real telemetry.

## Install

```bash
PLUG=~/.hermes/plugins/osint-dashboard
cp "$PLUG/__init__.py" "$PLUG/__init__.py.bak-$(date -u +%Y%m%dT%H%M%SZ)"
cp /data/home/osint-intelligence/tools/osint-dashboard-fix/__init__.py.new "$PLUG/__init__.py"
python3 -m py_compile "$PLUG/__init__.py" && echo compiled-ok
```

Hermes loads plugins at process start, so the next `hermes` invocation picks it
up. A running gateway needs `hermes gateway restart`.

## Rollback

```bash
cp ~/.hermes/plugins/osint-dashboard/__init__.py.bak-<stamp> ~/.hermes/plugins/osint-dashboard/__init__.py
```

## Still open (not fixed here)

- **REPORTING used to get no child at all.** In the recorded runs `REPORTING`
  had only `agent:delegated` / `agent:completed` events and **zero**
  `subagent:start` events: the Lead wrote the consolidated report itself rather
  than delegating it. Classification is now correct and `tools/run-case.sh`
  delegates a Reporting child in a third batch, which writes
  `cases/<CASE>/reports/<case>-report.md`; the Lead opens it and reviews it.
  Until that delegation actually runs once, the log still shows no REPORTING
  child.
- **`ANALYSIS` only lights up when a child is actually given an analyst task.**
  The mapping is fixed, but a run that never spawns an analyst produces no
  events for that robot. `run-case.sh` does not spawn one: the six it delegates
  are Web OSINT, SOCMINT, Dark Web, Verification, Link Analysis and Reporting.
  Analysis is a fallback classification, not a delegated station here.
- `~/.hermes/config.yaml` was changed during RUN-2 by the Hermes agent:
  `delegation.max_concurrent_children` 3 → 5 and
  `delegation.oneshot_max_children: 5`. That is what allowed a single five-child
  batch. Revert if you want the previous fan-out limits.
