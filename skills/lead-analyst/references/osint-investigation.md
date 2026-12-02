---
name: osint-investigation
description: "Plan and run multi-agent OSINT investigations."
version: 1.0.0
author: Hermes Agent
license: MIT
platforms: [linux, macos, windows]
metadata:
  hermes:
    tags: [OSINT, Investigation, Delegation, Verification, Threat-Intelligence, Reporting]
    related_skills: [blocked-page-recovery, grounded-citations, competitor-news-monitor]
---

# OSINT Investigation

Structured investigation of an incident, organisation or claim, split across
specialist workstreams: web collection, social media, threat/dark-web,
verification, link analysis, reporting.

## When to Use

- The user asks for an intelligence product: a case file, incident assessment,
  entity/relationship map, or threat briefing.
- The work needs multiple collection disciplines (news/web, social, threat
  reporting) and the user expects them to be delegated, not merged.
- Claims must survive scrutiny — every sentence needs a source, a date and a
  confidence level.

Not for: a single quick lookup (`web_search`), a price or news monitor (use
`product-price-monitor` / `competitor-news-monitor`), or a general cited
answer (`grounded-citations`).

## Non-negotiables

- **Every factual claim carries a real URL, publisher and publication date.**
  If a page could not be opened, mark the claim UNVERIFIED and say why. A
  plausible recollection is not a source.
- **Label the epistemic status** of each line: FACT (attested in a primary or
  tier-1 source), REPORTED CLAIM (someone asserts it), ANALYTICAL JUDGEMENT
  (your inference). Never let an inference drift into the fact column between
  drafts.
- **Negative findings are findings.** "The airport operator's systems held;
  the queueing came from airline tenants" is often the most valuable result
  in the case. Record explicit denials and no-impact statements as carefully
  as hits.
- **Warned is not hit.** A CERT publishing IOCs proves the CERT warned; it
  does not prove domestic victims. Say which one the evidence supports.
- **Mirrors of one publisher are not independent corroboration.** Three
  outlets reprinting one ministry statement, or an agency's own second
  domain, are one source.
- **Never measure sentiment from media-selected quotes.** A handful of
  passengers chosen by two newsrooms has no denominator. Report the quotes,
  not a mood.
- **Do not fabricate agent output.** If a specialist was not run, failed, or
  was blocked, the final product says so in the agent table.

## Case scaffold

Create a case directory before delegating anything:

```
<case>/CASE-BRIEF.md      scope, rules of engagement, output contract, TIME PROTOCOL
<case>/SEED-SOURCES.md    URLs to start from, labelled LEADS ONLY
<case>/agents/NN-<workstream>.md   one deliverable per child
```

Children do not inherit your context, so the brief is the only thing standing
between them and invention. It must state the subject, the rules (no
fabrication, no stolen data, no logins, no deanonymisation), the output
fields, and the time protocol below.

## Delegation: the four-minute rule

A leaf child is killed at roughly five minutes of wall clock. It returns
`interrupted` with partial prose and — critically — **no file** if it was
still researching when the axe fell. Design for that:

1. **Split one specialist into 2-3 children, not one mega-task.** "Web OSINT"
   becomes *timeline/cause* and *country impact*; "SOCMINT" becomes *global
   narratives* and *local reaction*. Each child should be finishable in 3-4
   minutes of work.
2. **Put the write protocol in the child's brief, first paragraph:** write a
   skeleton file immediately, rewrite it after every one or two sources,
   hard-stop research at 3m30s, cap collection at ~8 fetch calls, and do not
   probe the environment or build scripts.
3. **Seed the child with URLs.** A `SEED-SOURCES.md` of leads ("reopen and
   confirm, do not copy") converts discovery time into extraction time and is
   the difference between a finished file and an interruption.
4. **Respect the concurrency cap (3 here).** Run waves in dependency order:
   collection (parallel) → verification (separate child, after collection) →
   link analysis → reporting → lead consolidation.
5. **Never put verification in the same child as collection.** The collector
   defends its own work; a fresh child with the files and "do not trust them"
   finds the errors.
6. **On interruption, mine the live transcript.** It contains real URLs and
   real extracts. Append them to `SEED-SOURCES.md` as leads, then re-dispatch
   a narrower task. Do not repeat the same task shape and hope.

Copy the working child brief from `templates/agent-task-brief.md`.

## Verification pass

Prioritise by consequence, not convenience: the finding that would change the
conclusion, not the easiest to check. The checks that actually catch errors:

- **Quote vs paraphrase.** A sentence in quotation marks that the page only
  paraphrases is a fabrication risk. Downgrade to reported speech or use the
  outlet's attested wording.
- **Byline and attribution.** Confirm who wrote/said it; posts get credited to
  CEOs who did not write them.
- **Handle vs display name.** An embedded tweet renders the account's *current*
  handle; the 2024 handle may differ. If only an embed is available, say the
  identifier is unverified even when the words match.
- **Timestamp provenance.** Platform embeds render dates in the crawler's
  timezone and often no clock time; datelines in the article are local. State
  the timezone convention once, globally, and do not assert minutes the page
  does not show.
- **Transcription errors in indicators.** Ports, hashes and counts get
  transposed between vendor and CERT publications. Record both, name which is
  likely the typo, and never silently pick one.
- **Independence.** Ask whether "three sources" descend from one statement.

## Link analysis

Build a typed entity register (ORG, PER, ROL, EVT, LOC, DOM, ACC, DOC, ADV)
with canonical names and aliases, then typed edges (DISCLOSED, DENIED_IMPACT,
ATTRIBUTED_CAUSE_TO, WARNED_ABOUT, IMPERSONATED, DELIVERED, CORROBORATES,
CONTRADICTS, SUBSIDIARY_OF) each carrying an evidence reference and a
Confirmed/Inferred flag. Never merge entities that merely look similar — an
airport operator is not its flag carrier, and a group subsidiary is not the
group. Close with the unresolved identity questions; they are often the
finding.

## Reporting

Nine sections, in this order: executive summary; timeline; geographic/sector
impact; social narrative assessment; threat findings; entity relationships;
verified facts and information gaps; intelligence assessment with confidence
per judgement; recommendations. Confidence is HIGH/MODERATE/LOW **with one
line of justification each** — a bare label is decoration.

## Lead consolidation

Demonstrate the delegation: agent, task, deliverable file, status, strongest
finding, limitation. Then separate independently verified findings from
single-source claims, and surface disagreements between agents rather than
smoothing them into a consensus nobody reached. If a specialist failed or a
source was inaccessible, that belongs in the product, not in an apology.

See `references/source-access.md` for the platform- and CERT-specific access
patterns that keep collection from stalling.
