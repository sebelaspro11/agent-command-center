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

## Collection engine — added 2026-12-03

The role's method is local, but its *instrument* is now third-party:
`tools/onionclaw/` vendors **OnionClaw v2.4.0**, Apache-2.0, copyright 2026
JacobJandon — <https://github.com/JacobJandon/OnionClaw>. It supplies Tor-routed
search and fetch, CISA KEV and leak-site collectors, IOC extraction, MITRE
ATT&CK mapping, STIX 2.1 export, risk scoring and entity graphing. `LICENSE` and
`NOTICE` are copied verbatim; the NOTICE records two further upstreams (the SICRY
engine, Apache-2.0, and the Robin pipeline, MIT).

It is reached only through `tools/onionclaw/oc.py`, which refuses the
`personal_identity` and `corporate` analysis modes, pins the LLM to local Ollama,
and requires a real Tor circuit. Full review: `tools/onionclaw/PROVENANCE.md`.

## Correction — Tor connectivity (2026-12-03)

This file previously stated that this machine has **no Tor connectivity**, so a
child could only report on public reporting *about* a claim. That was true when
written and is no longer true.

Direct Tor relay traffic is still filtered, but `deploy/tor-bridge-setup.sh`
runs a user-space Tor over obfs4 bridges on port 9060, which bootstraps and
carries real `.onion` traffic. A child must therefore check
`python3 tools/onionclaw/oc.py status` before collecting: if it reports `UP`,
collect from the hidden service itself; if it reports `WEDGED` or `DOWN`, record
the access failure and fall back to public reporting, saying in every record that
the source was not observed directly.
