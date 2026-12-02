# Provenance — vendored references for REPORTING

| File | Source | License | Kept verbatim |
|---|---|---|---|
| `executive-summary-generator.md` | `github.com/nimrodfisher/data-analytics-skills` → `04-data-storytelling-visualization/executive-summary-generator/SKILL.md` | MIT | yes |
| `visualization-builder.md` | `github.com/nimrodfisher/data-analytics-skills` → `04-data-storytelling-visualization/visualization-builder/SKILL.md` | MIT | yes |
| `methodology-explainer.md` | `github.com/nimrodfisher/data-analytics-skills` → `05-stakeholder-communication/methodology-explainer/SKILL.md` | MIT | yes |

## Why these

The Reporting role had an agent profile (`agents/reporting.md`) but **no skill
file at all**. These three supply the parts the profile describes but never
specifies:

- **executive-summary-generator** — how to condense without inflating: lead with
  the decision-relevant finding, keep numbers traceable to the register.
- **visualization-builder** — chart selection and "one question per chart". It
  also carries the honesty rule that matters most here: a misleading chart is
  worse than no chart. Relevant to the knowledge-graph and timeline figures in a
  case report.
- **methodology-explainer** — the "how we did this" section, which is where a
  report admits its limits instead of hiding them.

## Not adopted

The upstream set is written for business analytics. Its KPI/dashboard framing is
imported only where it serves an intelligence product. Nothing from the
`03-data-analysis-investigation` pack is used: cohort, funnel and A/B methods do
not apply to this work.

## Source considered and rejected

`skilldb.dev/skills/data-ai-skills/data-visualization` — a browsable rendering of
the same ground. **Not vendored**: the site carries no attribution or licence for
the skill text it displays, and the MIT-licensed original above already covers
it. Do not copy from aggregator sites when the licensed source exists.
