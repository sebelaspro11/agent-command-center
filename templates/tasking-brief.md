# <CASE-ID> — Tasking Brief

**Case:** <CASE-ID>
**Target:** <what is being investigated, in one sentence>
**Type:** <closed public incident / active public event / organisation due diligence>
**Opened (UTC):** <YYYY-MM-DD>
**Authority for this run:** <who asked, and for what>

## Objective

<State the investigation as ONE question, ending in a question mark. A topic is
not an objective. "Investigate company X" cannot be answered; "Did company X
disclose the incident before the data appeared on a leak site?" can. If you
cannot phrase it as a question, the scope is not yet defined.>

**Out of scope for this run:** <the adjacent questions you are deliberately not
answering. Naming them stops scope creep, and lets a reader see what the report
was never asked to cover.>

**Definition of done:** <what a reader must be able to do with the report. One
or two sentences. "A reviewer can decide whether to escalate to legal" is
usable; "the case is complete" is not.>

## Why this target

<Why this case, why now, and which disciplines it exercises. If the target
puts a private individual at risk, say why that risk does not apply or choose
another target.>

## Binding constraints

1. **Public sources only.** No paid databases, no breach data, no credentials.
2. **No contact** with any named person, company or actor. No forms, emails, DMs.
3. **No private individuals.** Public officials and executives acting in their
   public capacity may be named; employees, family and uninvolved third parties
   may not.
4. **Do not repeat victim data** or any stolen material, even where it circulates.
5. **No bypassing** paywalls, logins, CAPTCHAs or robots controls. Record the
   access failure as a finding instead.
6. **No fabrication.** Every record carries a URL you actually retrieved, a
   verbatim excerpt, and a collection timestamp. If you did not open it, it does
   not exist.

## Requirements

One row per question. Every finding must cite one of these IDs, and the validator
checks coverage per requirement rather than in aggregate. If a requirement cannot
be answered from open sources, that is stated as `no open source located` with
the queries tried — it is not dropped.

| ID | Requirement | Owner |
|---|---|---|
| RQ-01 | <question> | Web OSINT |
| RQ-02 | <question> | Web OSINT |
| RQ-03 | <question> | SOCMINT |
| RQ-04 | <question> | Dark Web |
| RQ-05 | <question spanning two disciplines> | Web OSINT + Dark Web |

## Outputs

- `cases/<CASE-ID>/analysis/web-osint-findings.md` — Web OSINT Specialist
- `cases/<CASE-ID>/analysis/socmint-findings.md` — SOCMINT Specialist
- `cases/<CASE-ID>/analysis/darkweb-findings.md` — Dark Web Specialist
- `cases/<CASE-ID>/analysis/verification-findings.md` — Verification Specialist
- `cases/<CASE-ID>/analysis/link-analysis-findings.md` — Link Analysis Specialist
- `cases/<CASE-ID>/collection/collection-log.md` — appended by each collector
- `cases/<CASE-ID>/reports/<case-slug>-report.md` — Reporting Specialist

## Execution order

**Batch 1 — collection (3 children, parallel):** Web OSINT, SOCMINT, Dark Web.

**Batch 2 — grading and correlation (2 children, parallel):** Verification and
Link Analysis, each given the finding IDs produced in batch 1. Neither runs
before collection lands.

**Batch 3 — reporting (1 child):** Reporting, once both batch-2 registers exist.
It receives graded registers, not raw collection.

## Definition of done

Every requirement is marked met, partial, or `no open source located` with the
queries tried. Every finding carries a working URL, a verbatim excerpt and a UTC
collection timestamp. Verification has graded every finding it was given, or
stated why it could not. Link Analysis has admitted only graded findings and
listed what it held back. The report preserves contradictions instead of
resolving them, names its gaps, and ends with a human-review line.
