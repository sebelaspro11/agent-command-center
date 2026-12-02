# Provenance — vendored references for VERIFICATION

| File | Source | License | Kept verbatim |
|---|---|---|---|
| `attribute-claims.md` | `github.com/Ghongha007/osint-skills` → `skills/attribute-claims/SKILL.md` | MIT | yes |
| `verify-image.md` | `github.com/Ghongha007/osint-skills` → `skills/verify-image/SKILL.md` | MIT | yes |
| `fact-checker.md` | Hugging Face Space `fdaudens/ai-journalism-skills` → `skills/fact-checker/SKILL.md` | not stated on the Space | yes |

## Why these

`attribute-claims.md` is the closest external match to this role's job. Its
verdict vocabulary — **OK / FIX / SOFTEN / UNVERIFIED** — is a useful second
lens on the six-value result set already in `skills/verification/SKILL.md`. Map
them like this:

| Upstream | This project |
|---|---|
| OK | `supported` |
| FIX | `contradicted` (the claim is wrong as worded) |
| SOFTEN | `partially supported` — the element survives, the wording overclaims |
| UNVERIFIED | `unsupported` or `not assessable` |

Note the useful asymmetry: upstream "FIX" and "SOFTEN" are about *wording*, so
they push you to say what a source actually supports rather than only whether a
claim passed.

`verify-image.md` covers the case where the artefact itself is the claim: old
footage, wrong country, AI generation. Its rule — check context before pixels —
is the right order of work.

`fact-checker.md` contributes a clean claim-extraction step and a source-quality
rating routine. Use the extraction and the rejection tests (exclude opinions,
predictions, vague statements). Do **not** adopt its binary "true/false" verdict
or its scoring rubric as-is: it is coarser than the three-axis model (source
reliability A–F, information credibility 1–6, analytical confidence) that this
project already uses, and it does not carry the single-source cap.

## Excluded from `fact-checker.md`

Any instruction that converts a contested or single-source claim into a
"true/false" label, and any "trusted sources" allowlist. This project grades the
publisher and the claim separately and never upgrades a claim by repetition.
