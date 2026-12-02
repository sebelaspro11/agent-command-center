# Provenance — vendored references for LINK ANALYSIS

| File | Source | License | Kept verbatim |
|---|---|---|---|
| `map-a-network.md` | `github.com/Ghongha007/osint-skills` → `skills/map-a-network/SKILL.md` | MIT | yes |

## Why this one

This role builds a graph; the vendored skill is about turning an export into a
network and then **reading it responsibly**. Two of its habits are worth adding
to the local procedure:

1. **Check the data before drawing anything** — how the export was produced,
   what it omits (deleted posts, private channels, missing timestamps), and how
   big it is. A graph built on a partial export can quietly misrepresent who
   talks to whom.
2. **Community detection is a hypothesis, not a finding.** A cluster is "this
   set of accounts interacted often in this window", never "this is a cell".

It also supplies the concrete toolchain (Gephi, chat2net) for anyone who needs
to render the graph, which this framework did not have.

## Deliberate limits

The upstream skill is written for chat/social exports. This project's link
analysis runs on *graded findings*, and its rule is stricter: **no edge without
an evidence reference to a graded finding**, and co-occurrence is never an edge.

So: use `map-a-network.md` for the data-prep and interpretation discipline, but
`schemas/relationship.schema.json` and `skills/link-analysis/SKILL.md` govern
what may become an edge. Where an interaction graph would show "these accounts
talked", this framework records an `OBS-` observation, not a `REL-`.

## Excluded from this source

The Gephi/chat2net execution steps assume a local install and a raw export. No
such export is in scope here. Treat those steps as optional tooling, not as a
required part of the method.
