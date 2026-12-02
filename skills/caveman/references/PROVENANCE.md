# Provenance — skills/caveman

| File | Source | License | Kept verbatim |
|---|---|---|---|
| `SKILL.md` | `github.com/JuliusBrussee/caveman` → `skills/caveman/SKILL.md` | Apache-2.0 | body yes; frontmatter and a trailing "This workspace" section are local |
| `LICENSE` | same repo, root `LICENSE` | Apache-2.0 | yes |
| `NOTICE` | same repo, root `NOTICE` | Apache-2.0 | yes |

Pinned commit: `41d4d9afb04a62a4ced3285326998b44895493b1` (2026-11-29).
Upstream version 5.0.0.

## Why

The Lead and its six children spend most of their tokens on chat and interim
status, not on the artefacts. This skill compresses exactly that: answer first,
filler gone, every technical fact kept.

## What was changed

Only the frontmatter (added `version` and `metadata.hermes.tags` to match this
workspace's skill convention) and one appended "This workspace" section that
states how the skill activates here and where compression stops. The upstream
body is byte-identical below the frontmatter — checked with a diff, not by eye.

## What was deliberately not copied

The upstream repository is a full agent harness: `engine/`, `proxy/`, `browse/`,
`mcp/`, `shrink/`, a CLI, browser extensions, installers and 20 other skills.
None of it is taken. No binary is installed, no `install.sh` is run, no hook is
registered, and nothing from upstream executes. Only three Markdown skill files
and their licence texts were copied.

## Scope limit that matters here

Upstream rule 5 of *When to break the rules* excludes anything persisted outside
chat. In this workspace that is the entire product: findings registers,
collection logs, verification grades, and the consolidated report. Compression
is therefore confined to chat and status lines. `AGENTS.md` evidence rules
outrank this skill, and the vendored copy says so in its own words.

## Adjacent files

`skills/ultracave/` and `skills/megacave/` are the same upstream repo at the
same commit, installed because `skills/caveman/SKILL.md` names them as the
`ultra` and `wenyan` aliases. Each carries its own `LICENSE` and `NOTICE`.
