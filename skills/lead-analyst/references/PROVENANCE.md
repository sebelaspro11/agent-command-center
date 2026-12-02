# Provenance — vendored references for the Lead Analyst role

| File | Source | License | Kept verbatim |
|---|---|---|---|
| `osint-investigation.md` | Hermes built-in skill `research/osint-investigation` (`~/.hermes/skills/research/osint-investigation/SKILL.md`) | MIT | yes |

## Why this one

It is the only document in either collection that describes *how to run* a
multi-discipline OSINT case: the case scaffold, the delegation rules, the
concurrency ordering, the verification pass, and lead consolidation. It is also
already installed on this machine, so the Lead and the shipped skill cannot
drift apart.

## How it is used

The Lead reads it before tasking. The parts that bind:

- **Case scaffold** — create the brief, seed sources, and per-child deliverables
  before delegating anything.
- **Dependency order** — collection (parallel) → verification (separate child) →
  link analysis → reporting → lead consolidation. Verification must never sit in
  the same child as collection.
- **Child briefs must lead with the write protocol** — write a skeleton first,
  rewrite after every one or two sources. This matters on runtimes that kill
  children on a wall-clock budget.
- **Lead consolidation** — show agent / task / deliverable / status / strongest
  finding / limitation, and surface disagreement instead of smoothing it.

## Deliberate conflicts with this project

The upstream skill assumes a hard child time limit (~5 minutes) and tells you to
split each discipline into 2–3 smaller children. This project's runtime allows
longer children, so `skills/lead-analyst/SKILL.md` keeps the write-protocol
habit but does not mandate the split. Where they differ, the local skill wins.

## Excluded from this source

Nothing. Kept whole.
