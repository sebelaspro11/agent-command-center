# SPDX-License-Identifier: Apache-2.0
# Local patch — not part of upstream OnionClaw. See ../PROVENANCE.md.
"""
Force IPv4 for clearnet HTTP(S) made by the vendored engine.

Why this exists
---------------
`api.ransomware.live` publishes an A record and an AAAA record that resolve to
different backends. The IPv6 backend serves the marketing site for every path,
so `GET /v2/recentvictims` over IPv6 returns the site's own HTML **404** page,
while the same request over IPv4 returns the JSON. Pointed at the IPv6 address,
every endpoint looks deleted.

Their own API page states the limitation outright: API v1 and v2 are marked
"🚫 No IPv6 support".

On a host whose resolver returns AAAA first — which is the normal case — urllib3
connects over IPv6, gets a 404 HTML page, and `r.json()` fails. The collector
then reports the feed as unavailable, which reads as "no victims found". That is
the failure mode this patch removes.

Why it is safe here
-------------------
* `.onion` requests never go through DNS: the hostname is resolved by the Tor
  SOCKS proxy, so address-family selection does not apply to them.
* The Tor SOCKS and ControlPort listeners are IPv4 (127.0.0.1).
* Everything this engine fetches over clearnet is a public HTTPS API that serves
  IPv4. Falling back to IPv4-only loses reachability only to a host that is
  IPv6-only, and none of the configured sources are.

Scope: process-wide, set once at import. `OC_ALLOW_IPV6=1` restores upstream
behaviour for a host that needs it.
"""

from __future__ import annotations

import os

PATCHED = False


def apply() -> bool:
    """Disable IPv6 in urllib3's resolver. Returns True if applied."""
    global PATCHED
    if os.environ.get("OC_ALLOW_IPV6", "").strip() in {"1", "true", "yes"}:
        return False
    try:
        from urllib3.util import connection
    except Exception:  # pragma: no cover - urllib3 always present via requests
        return False
    connection.HAS_IPV6 = False
    PATCHED = True
    return True
