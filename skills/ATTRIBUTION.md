# External sources — what was taken, what was refused, and why

Six sources were supplied on 2026-12-01. This is the audit trail for every one
of them. Nothing here was executed; every file was read before it was copied.

## Summary

| # | Source | Licence | Verdict | Landing place |
|---|---|---|---|---|
| 1 | `huggingface.co/spaces/fdaudens/ai-journalism-skills` | not stated | **partial** | `skills/web-osint/references/osint-toolkit.md` (excerpted), `skills/verification/references/fact-checker.md` |
| 2 | `github.com/dkyazzentwatwa/osint-ai` | **NOASSERTION** | **refused** | — |
| 3 | `github.com/ScrapeCreators/social-media-research-skills` | MIT | **partial** | `skills/socmint/references/` (2 of 13) |
| 4 | `github.com/Ghongha007/osint-skills` | MIT | **accepted** | `skills/web-osint/`, `skills/verification/`, `skills/link-analysis/` |
| 5 | `skilldb.dev/skills/data-ai-skills/data-visualization` | none stated | **refused** | superseded by #6 |
| 6 | `github.com/nimrodfisher/data-analytics-skills` | MIT | **accepted** | `skills/reporting/references/` (3 skills) |
| 7 | `github.com/JuliusBrussee/caveman` | Apache-2.0 | **partial** | `skills/caveman/`, `skills/ultracave/`, `skills/megacave/` (output-style only) |
| 8 | `github.com/JacobJandon/OnionClaw` | Apache-2.0 | **accepted** | `tools/onionclaw/vendor/` (engine), `skills/darkweb/` (boundaries) |
| 9 | `github.com/frangelbarrera/osint-agent-skills` | MIT | **partial** | `skills/lead-analyst/references/structured-analysis.md` (2 methodologies, rewritten), `templates/tasking-brief.md` |

## Role mapping

```
                        ┌─────────────────────────────┐
                        │  LEAD ANALYST               │
                        │  osint-investigation        │  (already on machine)
                        └──────────────┬──────────────┘
                                       │ delegates
        ┌──────────────┬───────────────┼───────────────┬──────────────┐
        ▼              ▼               ▼               ▼              ▼
   COLLECTION       SOCMINT         DARK WEB      VERIFICATION    LINK ANALYSIS
   geolocate        social-         (none          attribute-      map-a-network
   chronolocate     listening-       available)    claims
   archive-evidence brief                          verify-image
   osint-toolkit    trend-                          fact-checker
        │           discovery                            │
        └───────────────────┬───────────────────────────┘
                            ▼
                       REPORTING
                       executive-summary-generator
                       visualization-builder
                       methodology-explainer
```

## Refused: `dkyazzentwatwa/osint-ai`

**Licence.** GitHub reports `NOASSERTION` — there is no permission to reuse.

**Substance.** The skill is aimed at finding people: "Find Anyone / Anything",
`/wizard person`, people-search, email tracing, "HR background checks",
"private investigation" playbooks.

**Direct rule conflict.** Its stated correlation method is:

> *"Link findings across sources (same username on two platforms = likely same
> person)"*

This project's SOCMINT profile says the opposite:

> *"Do not assume two accounts belong to the same person."*

and the Dark Web profile says *"do not re-identify individuals"*. Adopting the
skill would put two contradictory rules inside one framework, and the weaker one
encourages exactly the error the verification role exists to catch.

**Verdict: not vendored, in whole or in part.** If you want its timeline or
confidence conventions, ask and I will extract only those sections, with the
person-tracing removed.

## Refused: `skilldb.dev` data-visualization

The page is a rendering of a data-visualization skill, but the site publishes no
author or licence for the text, and it links only to its own SDK. Copying from an
unattributed aggregator is exactly the sourcing error this project grades other
people's work for. The MIT-licensed `nimrodfisher` original covers the same
ground, so it was used instead.

## Excerpted: HF `osint` skill

The file is a **directory of tools**, not a procedure. Two problems:

1. It lists facial-recognition and face-search services (PimEyes, FaceCheck.ID,
   Search4Faces, FaceSeek, Lenso.ai). Those are re-identification tools and are
   excluded outright — see `skills/web-osint/references/PROVENANCE.md`.
2. It has no licence statement on the Space.

Its geolocation, imagery, archiving, transport-tracking and corporate-research
references are retained as a pointer file. It is never a checklist.

## Partly used: ScrapeCreators

MIT, well-structured, but 11 of 13 skills are marketing/person-profiling and the
whole set is built around a **paid API** (`SCRAPECREATORS_API_KEY`). Two were
kept for their analysis shape with the API steps stripped in the provenance note.
No key is set up and none is needed.

## Partly used: `JuliusBrussee/caveman`

Apache-2.0, added 2026-12-01 at commit `41d4d9af` (version 5.0.0). The point of
asking for it was token cost.

**Scope taken: three Markdown files.** `caveman`, `ultracave` and `megacave` —
an output-style skill and its two aliases. `ultracave`/`megacave` are included
because `caveman/SKILL.md` names them as the `ultra` and `wenyan` modes; without
them those aliases dangle.

**Scope refused: the rest of the repository.** The repo is a complete agent
harness — `engine/`, `proxy/`, `browse/`, `mcp/`, `shrink/`, a Go runtime, a CLI,
browser extensions, installers, hooks and 20 further skills. None of it was
copied, none of it was executed, and `install.sh` was not run. Taking a style
guide is a different act from replacing the runtime.

**Licence handling.** `LICENSE` and `NOTICE` are copied verbatim into each of
the three skill directories, as Apache-2.0 requires. The upstream body of each
`SKILL.md` is byte-identical below the frontmatter; only the frontmatter
(`version`, `metadata.hermes.tags`) and an appended "This workspace" section are
local. Provenance: `skills/caveman/references/PROVENANCE.md`.

**The limit that makes this safe.** Upstream itself carves out "anything
persisted outside chat". In this workspace that is the whole product: findings
registers, collection logs, verification grades and the consolidated report.
Compression therefore applies to chat and interim status only. A caveman-voice
verification register would be a corrupted register, and the evidence rules in
`AGENTS.md` outrank the skill. The vendored copy states this in its own
"This workspace" section.

**Claim discipline.** Upstream quotes large savings (42.9%, 1.4–2.4×, and a
Terminal-Bench table). Those are upstream's numbers for upstream's harness and
models, not measurements here. Nothing in this workspace repeats them as fact.

## Accepted with narrowing: `JacobJandon/OnionClaw`

Apache-2.0, v2.4.0 at commit `b58c45a5`, added 2026-12-03 for the Dark Web
Specialist. A Tor-routed OSINT and ransomware-intelligence engine bundling the
SICRY search engine (Apache-2.0) and the Robin pipeline (MIT).

**Scope taken:** the engine modules and their test suite, 23 Python files plus
`LICENSE` and `NOTICE`. `LICENSE` and `NOTICE` are copied verbatim per Apache-2.0
§4; the NOTICE records the two further upstreams.

**Scope refused:** the `web/` marketing site, the logo PNGs, the tutorial
notebook, the CrewAI and LangChain examples, and upstream's `SKILL.md`. The
agent contract is written here instead, because upstream's boundaries are wider
than this workspace's.

**Narrowed, not adopted wholesale.** Upstream is a general threat-intel tool that
will analyse PII and breach exposure and will send scraped content to a cloud
LLM. Three restrictions are enforced in code by `tools/onionclaw/oc.py` rather
than by instruction:

- `ask.py` modes `personal_identity` and `corporate` are refused, because they
  collect breach data and credentials, which this workspace forbids.
- The LLM is pinned to local Ollama and cloud provider keys are stripped from the
  child environment, so case material does not leave the host.
- Tor-dependent commands refuse to start without a SOCKS listener, so a dead
  circuit cannot be misreported as an empty result.

**Trademark.** "OnionClaw" and its logo are JacobJandon's marks. Apache-2.0 §6
permits naming the origin; the integration does not brand itself with them.

**What was verified:** upstream's suite passes 117/117 on the vendored copy; no
telemetry, no `eval`/`exec` on remote data, no CAPTCHA-bypass logic. **What was
found broken:** the leak-site collector 404s against the current
`api.ransomware.live` endpoint, and the engine does not consult `robots.txt`.
Full trail: `tools/onionclaw/PROVENANCE.md`.

## Partial: `frangelbarrera/osint-agent-skills`

MIT, © 2026 Frangel Raúl Crespo Barrera, v1.6.0 at commit `5d4bc7b`, added
2026-12-04. 117 files of OSINT methodology, ethics and templates.

**Scope taken:** two methodologies — the three structured analytic techniques
(Key Assumptions Check, Analysis of Competing Hypotheses, Devil's Advocacy) and
the Phase 1 planning discipline from the intelligence cycle. Both rewritten for
this workspace; nothing copied verbatim.

**Scope refused:** 22 of the 44 `knowledge/` files — half of it — teach
re-identification, breach-data retrieval, or phone-to-person and
username-to-identity correlation. Also refused: the whole of `tools/`,
`templates/`, `scripts/`, `integrations/` and `system-prompt.md`.

**Why the refusal is absolute rather than selective.** The repository's ethics
chapter is unusually strong — its anti-hallucination file states the same
principle this workspace holds. But `ethics/` and `docs/` contain **no
prohibition on re-identification**; the model is jurisdiction-based, permitting
facial recognition where "the jurisdiction permits" it and for "journalist
verification of a public figure". This workspace prohibits it outright. A method
forbidden unconditionally cannot be adopted from a source that permits it
conditionally.

**Three corrections, not preferences.** Their confidence scale defines
"Probable" as a single uncorroborated source, which would reverse this
workspace's single-source cap at Low. Their Devil's Advocacy downgrades
confidence, which would make the Lead overrule the grader. Their techniques
assume one analyst who grades and reports, where this workspace separates those
roles — so the outputs are handed to Reporting, not written by the Lead.

Full trail: `skills/lead-analyst/references/PROVENANCE-adopted-techniques.md`.
