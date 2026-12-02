# Dark Web role — nothing vendored, and why

None of the six sources supplied skills for this discipline.

| Source | Relevance to dark web / Tor / extortion monitoring |
|---|---|
| `fdaudens/ai-journalism-skills` (osint, fact-checker) | none — clearnet journalism and tooling |
| `dkyazzentwatwa/osint-ai` | none — person/domain tracing, clearnet |
| `ScrapeCreators/social-media-research-skills` | none — clearnet platforms, marketing |
| `Ghongha007/osint-skills` | partial — `archive-evidence` applies to capturing a claim, but it is filed under Web OSINT where capture is performed |
| `nimrodfisher/data-analytics-skills` | none |
| `skilldb.dev` data-visualization | none |

Rather than force a bad fit, this role keeps its existing procedure, which is the
strictest of the six and already encodes the rules that matter:

- the public-access test (Tor is a technical barrier, not an access control),
- the four-rung allegation-to-confirmation ladder,
- the outright prohibitions: no purchasing, no contact, no testing claimed
  access, no repeating victim data.

The one borrowed habit is `archive-evidence` from the Web OSINT references: a
claim observed on a public channel should be captured with its page state and a
timestamp before it is quoted. If you need it here, open
`skills/web-osint/references/archive-evidence.md`.

This role also carries a standing limitation recorded in `RUNBOOK.md`: this
machine has **no Tor connectivity**, so a Dark Web child can only report on
public reporting *about* a claim. It must say so rather than imply it observed
the source directly.
