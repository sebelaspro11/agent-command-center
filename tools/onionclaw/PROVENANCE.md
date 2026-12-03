# Provenance — OnionClaw

Vendored into `tools/onionclaw/vendor/` for the Dark Web Specialist.

| Field | Value |
|---|---|
| Upstream | https://github.com/JacobJandon/OnionClaw |
| Commit | `b58c45a5264db4c4a2e1ee771aa77ad918dbb721` (v2.4.0, 2026-10-29) |
| Licence | Apache-2.0 |
| Copyright | 2026 JacobJandon |
| Vendored on | 2026-12-03 |
| SICRY engine | v2.3.1, bundled in `sicry.py` |

`LICENSE` and `NOTICE` are copied verbatim, as Apache-2.0 §4 requires. The NOTICE
records two further upstreams inside this product: the SICRY engine
(`JacobJandon/Sicry`, Apache-2.0) and the Robin OSINT pipeline
(`apurvsinghgautam/robin`, MIT).

**Trademark.** "OnionClaw" and its logo are trademarks of JacobJandon. Apache-2.0
§6 permits use of the name to describe the origin of the work; it does not permit
using the marks to brand a derived product. This integration therefore refers to
it as the vendored OnionClaw engine and does not present it as an OSINT Command
Centre feature of that name.

## What was copied

| Path | Why |
|---|---|
| `*.py` (23 modules) | the engine and its CLI entry points |
| `tests/` + `tests/fixtures/` | upstream's test suite, kept so the copy can be re-verified |
| `requirements.txt` | dependency pin source |
| `LICENSE`, `NOTICE` | licence compliance |

## What was left out

`web/` (a separate marketing site and its build), `*.png` (1.1 MB of logos),
`tutorial_v230.ipynb`, `examples_crewai.py` and `examples_langchain.py` (they
import agent frameworks this workspace does not use), `.github/`, `README.md`,
`CHANGELOG.md`. None of these is needed to run the engine. Upstream's `SKILL.md`
was not copied either: this workspace writes its own agent contract in
`skills/darkweb/`, because the boundaries differ — see below.

## Verification performed before adopting

| Check | Result |
|---|---|
| Upstream test suite, vendored copy | **117 passed, 1 skipped** |
| Telemetry / phone-home | none found. Only endpoints are CISA, ransomware.live, mempool.space, check.torproject.org, ahmia.fi, the configured search engines, and an LLM provider only if one is configured |
| `eval` / `exec` / `pickle.loads` on remote data | none |
| CAPTCHA solving or bypass logic | none present |
| `robots.txt` handling | **absent** — the tool does not consult robots.txt at any point |
| Code executing at import from the network | none |

## Known defects found on adoption (2026-12-03)

1. **Leak-site collector is broken against current upstream.** `swarm.py
   --only leaksites` requests `https://api.ransomware.live/v2/recentvictims`,
   which now returns **404**. Confirmed directly against the API, not inferred.
   `--only kev` still works (1,810 entries fetched live).
2. **Tor is unreachable from this host.** The tor binary bootstraps to 10% and
   then every relay TLS handshake dies (`unexpected eof while reading`), which is
   egress filtering rather than an outage: TLS to ordinary hosts on the same port
   succeeds. Every Tor-dependent command — `search`, `fetch`, `crawl`,
   `renew`, `.onion` monitoring — is therefore inoperable here, and the wrapper
   refuses them rather than letting them time out.
3. **ransomware.live's free tier is "personal use only, 1 request/minute/endpoint"**
   per the tool's own doctor. Any business or client use needs an API key and a
   licence check by whoever operates it.

## Boundaries this workspace imposes on the engine

Upstream is a general-purpose threat-intel tool. This workspace is narrower, and
the integration is narrower than upstream:

- `ask.py` modes `personal_identity` and `corporate` are **blocked** by
  `tools/onionclaw/oc.py`. Their documented purpose is PII/breach exposure and
  "leaked credentials/code/docs", which the workspace's public-sources-only rule
  forbids. Only `threat_intel` and `ransomware` are reachable.
- LLM analysis is pinned to the **local** Ollama model. Cloud provider keys are
  stripped from the child environment, so scraped case material cannot leave the
  host for a third-party API.
- The engine's investigation prompts (`sicry.py` around lines 2998–3030) steer
  toward "breach sources, data brokers, marketplaces selling personal data" and
  "leaked corporate data: credentials, source code, internal docs". Those
  prompts are **not** adopted as this workspace's tasking. `skills/darkweb/`
  governs what may be collected: claims, infrastructure and public reporting,
  never victim data or credentials.

## Re-verification

```bash
deploy/onionclaw-setup.sh --test     # builds venv, runs the suite, reports status
# or, directly:
cd tools/onionclaw/vendor
../venv/bin/python -m pytest tests/ -q     # expect 117 passed, 1 skipped
../venv/bin/python doctor.py               # capability report, honest about Tor
```

Verified on the vendored copy 2026-12-03: **117 passed, 1 skipped**.

To update: re-clone upstream at a newer commit, re-run both commands, then update
the commit line at the top of this file.
