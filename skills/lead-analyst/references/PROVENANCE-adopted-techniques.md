# Provenance — `frangelbarrera/osint-agent-skills`

| Field | Value |
|---|---|
| Upstream | https://github.com/frangelbarrera/osint-agent-skills |
| Commit inspected | `5d4bc7bcc6f611c7361998ed50826727ad422e14` (v1.6.0, 2026-10-02) |
| Licence | MIT, © 2026 Frangel Raúl Crespo Barrera |
| Adopted | 2026-12-04, **partial — two methodologies, rewritten** |
| Landed in | `skills/lead-analyst/references/structured-analysis.md`, `templates/tasking-brief.md` |

117 files. A curated knowledge base, not an agent and not a script. Substantial,
well written, and the strongest ethics chapter of any source reviewed for this
workspace — which is exactly why its gaps are worth recording precisely.

## What was taken

| Upstream file | What was used | Where it landed |
|---|---|---|
| `knowledge/methodologies/structured-analytic-techniques.md` | The three techniques — Key Assumptions Check, Analysis of Competing Hypotheses (Heuer), Devil's Advocacy — and their matrix mechanics: the `+ − 0 ?` consistency rating, the diagnosticity principle, elimination rather than confirmation | `skills/lead-analyst/references/structured-analysis.md` |
| `knowledge/methodologies/intelligence-cycle.md` | Phase 1 discipline only: an objective stated as a single question, explicit scope, out-of-scope declared, success criteria, deliverable defined | `templates/tasking-brief.md` |

Nothing was copied verbatim. Every adapted paragraph was rewritten to this
workspace's grading vocabulary, role boundaries and evidence rules.

## What was changed, and why it matters

The source methodology is written for a single analyst who grades, analyses and
reports. This workspace separates those roles. Three adaptations follow from that,
and each is a correction rather than a preference:

**1. Their confidence scale was rejected.** The source uses
Confirmed / Probable / Unverified / Inferred / Speculative, and defines
**Probable** as "single credible source, not yet corroborated". This workspace
caps exactly that case at **Low**, in `skills/verification/SKILL.md`: *"a finding
corroborated by only one source, however reputable, is capped at Low analytical
confidence."*

Adopting their scale would have silently reversed that cap — the single most
important rule the verification role enforces. The adapted techniques carry the
`verification_result` and `confidence` already assigned by Verification, on the
three-axis model (source reliability A–F, information credibility 1–6,
analytical confidence High/Moderate/Low).

**2. The Lead may not adjust confidence.** The source says a Strong
counter-argument means "downgrade confidence by one level". Here that would make
the Lead overrule the grader — one of the four failures this workspace exists to
prevent, and the one that has actually occurred. The adaptation converts a Strong
counter-argument into a **re-task to the Verification specialist** with the
specific question it raises, or an explicitly stated unresolved conclusion. The
confidence line is recorded as unchanged.

**3. The techniques were confined to the recommendation.** The source has them
operate on the analyst's own findings. Here they operate on the meaning of graded
findings, never on the standing of an individual one, and their outputs are
*passed to Reporting* rather than written into the report. The Lead still does not
write the report.

## What was refused

**Twenty-two of the 44 files in `knowledge/` touch a technique this workspace
forbids outright — half the knowledge base.** Refused in full, none excerpted.
The list is the union of every `knowledge/` file naming a face-search service,
teaching breach or credential retrieval, or teaching identification of a person
from a phone number, email or username:

| File | Category | Why refused |
|---|---|---|
| `techniques/facial-recognition.md` | re-identification | Names PimEyes, FaceCheck.ID, Search4faces, Yandex face mode, Google Lens, Bing Visual Search |
| `techniques/reverse-image-search.md` | re-identification | Reverse-image tooling incl. face modes |
| `techniques/username-enumeration.md` | identity correlation | Enumerates a person's accounts across platforms |
| `techniques/email-pivoting.md` | identity correlation | Pivots an email to further identifiers |
| `pivot-playbooks/username-to-identity.md` | identity correlation | The "same username = same person" inference this workspace rejects |
| `pivot-playbooks/email-to-username.md` | identity correlation | Email-to-account correlation |
| `pivot-playbooks/phone-to-person.md` | identity correlation | Identifies a person from a number |
| `pivot-playbooks/photo-to-location.md` | locating a person | Geolocates where a person was photographed |
| `pivot-playbooks/metadata-to-attribution.md` | attribution to a person | Attributes material to an individual |
| `pivot-playbooks/breach-to-credentials.md` | breach data | Chains breach records to credentials |
| `domains/breach-data.md` | breach data | Breach-record retrieval, credential data classes, password-reuse pivoting |
| `domains/person-investigation.md` | private individuals | Person-centric investigation |
| `domains/phone-investigation.md` | private individuals | Phone-number investigation |
| `domains/vehicle.md` | private individuals | Vehicle-to-owner tracing |
| `domains/social-media.md` | identity correlation | References the username-to-identity pivot |
| `domains/cryptocurrency.md` | mixed | References breach and identity pivots |
| `domains/dark-web.md` | mixed | Cites the refused playbooks |
| `methodologies/target-triangulation.md` | identity correlation | Triangulates a target across sources |
| `methodologies/bellingcat-methodology.md` | mixed | Contains a face-search and breach-data segment |
| `osint-bible-mapping.md` | index | Maps to the refused techniques |
| `knowledge/README.md` | index | Indexes the refused material |
| `pivot-playbooks/README.md` | index | Indexes the refused playbooks |

Also refused: `system-prompt.md`, `agent-config.yaml`, `server.json`,
`package.json`, `scripts/`, `integrations/`, `tools/` (a tool registry including
the face-search services), and the whole of `templates/` — this workspace has its
own report contract, and theirs would have imported the rejected confidence
scale.

`knowledge/methodologies/source-verification.md` and `target-triangulation.md`
were read and not used: they are weaker than the local verification skill, which
already has three graded axes, six result values and a hard single-source cap.

## The finding that decided the scope

The repository's ethics chapter is genuinely good — `ethics/anti-hallucination.md`
is stricter than most of what this workspace has reviewed, and states the
principle this project also holds: a fabricated finding is worse than no finding.

**But a search of `ethics/` and `docs/` for any prohibition on re-identification
returns nothing.** Their safety model is jurisdiction-based — "the jurisdiction
permits facial recognition use for the investigation's purpose" — with an
explicit carve-out for "journalist verification of a public figure". This
workspace's rule is absolute: *"No re-identification. Do not use facial
recognition or face-search services to identify a person from a photograph."*

A method that is prohibited regardless of jurisdiction cannot be adopted from a
source that permits it conditionally. That is the whole of the refusal, and it is
the reason only two of 117 files were taken.

## Re-verification

The adapted techniques are prose, so the check is a reading, not a test:

```bash
sed -n '1,60p' skills/lead-analyst/references/structured-analysis.md
grep -n "Objective" -A 12 templates/tasking-brief.md
```

Confirm that: no confidence value is assigned or adjusted by the Lead; every
evidence row cites a `VF-` record; speculative assumptions and Strong
counter-arguments have a stated destination.

Licence: MIT permits reuse with attribution. This file and
`skills/ATTRIBUTION.md` entry 9 are that attribution.
