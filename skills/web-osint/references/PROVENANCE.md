# Provenance — vendored references for Web OSINT (COLLECTION)

| File | Source | License | Kept verbatim |
|---|---|---|---|
| `geolocate.md` | `github.com/Ghongha007/osint-skills` → `skills/geolocate/SKILL.md` | MIT | yes |
| `chronolocate.md` | `github.com/Ghongha007/osint-skills` → `skills/chronolocate/SKILL.md` | MIT | yes |
| `archive-evidence.md` | `github.com/Ghongha007/osint-skills` → `skills/archive-evidence/SKILL.md` | MIT | yes |
| `osint-toolkit.md` | Hugging Face Space `fdaudens/ai-journalism-skills` → `skills/osint/SKILL.md` | not stated on the Space | **partly — see exclusions** |

## Why these

`geolocate` and `chronolocate` are the two techniques this project had no
procedure for at all: placing an image by visible clues, and dating it by shadow
geometry. Both insist on a location that a second analyst can check, which is the
same standard the rest of this framework applies to claims.

`archive-evidence.md` closes a gap recorded in `RUNBOOK.md`: the `evidence/`
directory was empty on every run, so a cited page could rot and the record would
survive without its source. This skill is the capture procedure.

`osint-toolkit.md` is a tool directory. Only its reference value is used.

## Exclusions from `osint-toolkit.md` — read before following it

The upstream file lists **facial-recognition and face-search services**
(PimEyes, FaceCheck.ID, Search4Faces, FaceSeek, Lenso.ai, and others) and
AI "face search" tooling.

**Those are excluded and must not be used in this project.** They exist to
identify people from photographs, which is re-identification. It contradicts
`agents/socmint.md` ("Do not assume two accounts belong to the same person"),
`agents/darkweb.md` ("do not re-identify individuals") and this project's own
handling note that no private identifiers are sought.

Also excluded: paid/API-gated services, and anything requiring an account.

Useful sections retained: maps and satellite imagery, street-level imagery,
reverse image search on non-biometric engines, metadata/EXIF, archiving, transport
tracking, corporate and sanctions research.

## Conflict to resolve when you edit

The upstream tool directory is a *list of links*, not a procedure. It must never
be treated as a checklist that "completes" a requirement. Collection still
follows `skills/web-osint/SKILL.md`'s source hierarchy and corroboration rules.
