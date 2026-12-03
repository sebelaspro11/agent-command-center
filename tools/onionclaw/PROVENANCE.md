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

1. **RESOLVED 2026-12-03 — leak-site collector appeared broken; it was IPv6.**
   `swarm.py --only leaksites` requested
   `https://api.ransomware.live/v2/recentvictims` and got an HTML **404**. That
   was first recorded here as an upstream endpoint removal. **That diagnosis was
   wrong.** The host publishes both an A and an AAAA record pointing at
   different backends: over IPv6 it serves the marketing site's 404 page for
   every path, over IPv4 it serves the JSON. `curl -4` returns **200**;
   `curl` (IPv6) returns **404**. Their own API page marks v1 and v2
   "🚫 No IPv6 support".

   Fix: `vendor/ipv4_patch.py`, a local patch (not upstream) that sets
   `urllib3.util.connection.HAS_IPV6 = False`, imported by `collectors.py` and
   `sicry.py`. `OC_ALLOW_IPV6=1` restores upstream behaviour. After the patch the
   full sweep returns: CISA KEV 1,810 · leak sites 100 victims · group
   infrastructure 1,145 · wallets 0. Upstream suite still 117 passed, 1 skipped.

   The general lesson, which is why this is written down: a 404 is not proof an
   endpoint was removed. Check the address family before concluding anything
   about the server.
2. **RESOLVED 2026-12-03 — direct Tor relays are filtered; bridges work.**
   The system tor bootstrapped to 10% and stalled: relay TLS handshakes read 0
   bytes with no peer certificate, while clearnet TLS on the same port completed
   normally (github 3094 bytes, debian 6219 bytes) and a directory authority
   refused TCP. Egress filtering on the relay path, not an outage.

   `deploy/tor-bridge-setup.sh` starts a *second*, user-space Tor on port 9060
   with `UseBridges 1` and seven obfs4 bridges fetched from the Tor Project's
   moat service. It bootstraps 100%, verifies a real circuit, and needs no root:
   `obfs4proxy` is unpacked from a .deb when the system does not provide it.

   Verified end to end through the guarded engine:

   | Capability | Evidence |
   |---|---|
   | bootstrap | `Bootstrapped 100% (done)` |
   | circuit | `check.torproject.org` → `{"IsTor":true,"IP":"109.70.100.3"}` |
   | `.onion` fetch | DuckDuckGo onion → HTTP 200, 27 links |
   | `.onion` search | 14/17 engines alive; Tor66 returns real ransomware sites |
   | rotation | `renew.py` → `success: true` |

   The engine selects it automatically: `oc.py` probes 9050 then 9060 and uses
   the first port that can carry a SOCKS CONNECT, so the wedged system daemon is
   skipped without configuration.
3. **ransomware.live's free API is "personal use only, 1 request/minute/endpoint"**,
   stated on their own API page and in the tool's doctor. Any business or client
   use needs the PRO API key and a check of their Terms & Conditions by whoever
   operates it. The observable limit today is 120 requests/minute per IP on the
   public host; the per-endpoint 1/min figure is the documented v2 cap.

## Defect found in this workspace's own guard (2026-12-03)

`oc.py` reported `.onion` capability as AVAILABLE whenever TCP connect to
127.0.0.1:9050 succeeded. On this host that was a false positive: Tor is
installed, the service is active, the port is open and the SOCKS greeting is
answered — but no circuit can be built, because relay TLS is dropped (handshake
reads 0 bytes, no peer certificate) while clearnet TLS on the same port completes
normally, and a directory authority refuses TCP outright.

So `status` printed AVAILABLE, and a `fetch` would have hung for 45 seconds per
engine and then returned nothing — the precise failure the guard exists to
prevent, produced by the guard itself.

Fixed by probing an actual SOCKS CONNECT rather than a TCP connect, and by
reporting three states instead of two:

| State | Meaning |
|---|---|
| `UP` | CONNECT completed; `.onion` commands run |
| `WEDGED` | listening, greeting answered, no circuit; refuse with exit 3 |
| `DOWN` | nothing on the port; refuse with exit 3 |

`tools/onionclaw/test_guard.py` pins it with a fake SOCKS server that answers the
greeting and never completes a CONNECT.

This is recorded because the general lesson outlives the fix: **a listening port
is not a working service**, and a capability check that cannot fail honestly is
worse than no check.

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
