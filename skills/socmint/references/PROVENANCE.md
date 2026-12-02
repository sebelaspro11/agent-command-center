# Provenance — vendored references for SOCMINT

| File | Source | License | Kept verbatim |
|---|---|---|---|
| `social-listening-brief.md` | `github.com/ScrapeCreators/social-media-research-skills` → `skills/social-listening-brief/SKILL.md` | MIT | yes |
| `trend-discovery.md` | `github.com/ScrapeCreators/social-media-research-skills` → `skills/trend-discovery/SKILL.md` | MIT | yes |

## Why these

The upstream repo is a commercial product (ScrapeCreators) and both skills
reference `SCRAPECREATORS_API_KEY`. **No API is used here and none should be
bought for this project.**

What is worth keeping is the analysis shape, not the plumbing:

- `social-listening-brief` forces a separation this project's SOCMINT role
  already demands: themes with citations, **sentiment caveats stated rather than
  a sentiment score**, notable posts with URLs, and a "what this cannot support"
  section. It is a good template for the narrative table.
- `trend-discovery` supplies a ranking discipline — rank evidence, show what was
  excluded, turn a trend into an explicit claim rather than an impression.

## What to ignore in the vendored files

- Every `scrapecreators.com/v1/...` endpoint call.
- Any `SCRAPECREATORS_API_KEY` setup or `allowed-tools: Bash` pipeline.
- Paid/bulk scraping instructions. Bulk scraping of platforms is out of scope
  here; collection stays ad-hoc and manual, per `agents/socmint.md`.

Replace those steps with the tools this machine actually has: `web_search`,
`web_extract`, and direct fetches of public pages.

## Excluded from this source

`audience-research`, `influencer-prospecting`, `creator-profile-teardown`,
`competitor-social-research`, `ad-library-teardown`, `product-demand-research`,
`comment-mining`, `outlier-post-finder`, `content-repurposing`,
`transcript-intelligence`.

Reason: they profile individuals or serve marketing, not intelligence. Several
depend on personal-attribute inference about named people, which this project's
SOCMINT rules forbid.
