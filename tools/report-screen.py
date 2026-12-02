#!/usr/bin/env python3
"""Fullscreen report view for the command-centre wall display.

    tools/report-screen.py                 # newest report in any case
    tools/report-screen.py --case MY-LEAK-2026
    tools/report-screen.py --port 8787 --host 0.0.0.0

Open the printed URL on the big screen and put the browser in fullscreen
(F11, or the on-screen Fullscreen button). The page polls the report file and
swaps in a new version when the Reporting Specialist rewrites it, so the wall
display stays current without anyone touching the keyboard.

Read-only: this server never writes to cases/.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).resolve().parent))
import report_lib  # noqa: E402

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Report · OSINT Command Centre</title>
<style>
  :root {
    --bg: #05080f;
    --panel: rgba(10, 20, 32, 0.92);
    --line: #1b2a3d;
    --text: #e6edf7;
    --muted: #8fa3bf;
    --accent: #65a9ff;
    --warn: #f5b544;
    --ok: #22c55e;
  }
  * { box-sizing: border-box; }
  html { background: var(--bg); }
  body {
    margin: 0;
    color: var(--text);
    background:
      radial-gradient(1200px 600px at 20% -10%, rgba(101,169,255,0.10), transparent 60%),
      var(--bg);
    font-family: Inter, "Helvetica Neue", Helvetica, Arial, sans-serif;
    font-size: clamp(17px, 0.55vw + 11px, 24px);
    line-height: 1.6;
  }
  #bar {
    position: sticky; top: 0; z-index: 20;
    display: flex; align-items: center; gap: 1.1rem;
    flex-wrap: wrap; row-gap: 0.45rem;
    padding: 0.7rem clamp(1rem, 2.5vw, 2.5rem);
    background: var(--panel);
    border-bottom: 1px solid var(--line);
    backdrop-filter: blur(8px);
  }
  .brand {
    font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 0.62em; letter-spacing: 0.22em; color: var(--muted);
    white-space: nowrap;
  }
  .case {
    font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 0.7em; color: var(--accent);
    border: 1px solid rgba(101,169,255,0.45);
    border-radius: 999px; padding: 0.18em 0.7em;
    white-space: nowrap;
  }
  #meta { flex: 1; min-width: 0; }
  #meta .title {
    display: block; font-weight: 600; font-size: 0.82em;
    white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  #meta .sub {
    display: block; color: var(--muted);
    font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 0.58em; white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
  }
  #state {
    font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 0.62em; letter-spacing: 0.12em; padding: 0.25em 0.7em;
    border-radius: 4px; border: 1px solid var(--line); color: var(--muted);
    white-space: nowrap;
  }
  #state.live { color: var(--ok); border-color: rgba(34,197,94,0.45); }
  #state.offline { color: #ff6b6b; border-color: rgba(255,107,107,0.45); }
  #state.updated { color: var(--warn); border-color: rgba(245,181,68,0.5); }
  .buttons { display: flex; gap: 0.4rem; }
  button {
    font: inherit; font-size: 0.62em; letter-spacing: 0.06em;
    color: var(--text); background: #0d1a29;
    border: 1px solid var(--line); border-radius: 6px;
    padding: 0.45em 0.9em; cursor: pointer;
  }
  button:hover { border-color: var(--accent); color: #fff; }
  button[aria-pressed="true"] { border-color: var(--accent); color: var(--accent); }
  main {
    max-width: 1240px; margin: 0 auto;
    padding: clamp(1.2rem, 3vw, 3.2rem) clamp(1rem, 3vw, 3rem) 55vh;
    overflow-wrap: anywhere;
  }
  #doc { transition: opacity 160ms ease; }
  #doc.dim { opacity: 0.35; }
  #empty {
    display: none; margin-top: 22vh; text-align: center; color: var(--muted);
  }
  #empty code { color: var(--warn); }
  h1, h2, h3, h4, h5, h6 { line-height: 1.22; text-wrap: balance; }
  h1 { font-size: 1.85em; margin: 0 0 0.7em; letter-spacing: -0.01em; }
  h2 {
    font-size: 1.28em; margin: 1.7em 0 0.55em;
    padding-top: 0.7em; border-top: 1px solid var(--line);
  }
  h3 { font-size: 1.06em; margin: 1.3em 0 0.4em; color: var(--accent); }
  h4 { font-size: 0.96em; margin: 1.1em 0 0.3em; }
  p { margin: 0.65em 0; }
  a { color: var(--accent); text-decoration: none; border-bottom: 1px solid rgba(101,169,255,0.35); }
  a:hover { border-bottom-color: var(--accent); }
  ul, ol { margin: 0.5em 0 0.9em; padding-left: 1.5em; }
  li { margin: 0.22em 0; }
  li > ul, li > ol { margin: 0.2em 0 0.2em; }
  blockquote {
    margin: 1em 0; padding: 0.5em 1.1em;
    border-left: 3px solid var(--accent);
    background: rgba(101,169,255,0.06); color: #cfdcef;
  }
  blockquote p { margin: 0.3em 0; }
  code {
    font-family: "JetBrains Mono", ui-monospace, monospace;
    font-size: 0.82em; background: #0d1a29;
    border: 1px solid var(--line); border-radius: 4px; padding: 0.08em 0.32em;
    overflow-wrap: anywhere;
  }
  pre {
    overflow-x: auto; padding: 0.9em 1.1em; margin: 1em 0;
    background: #08121d; border: 1px solid var(--line); border-radius: 8px;
    white-space: pre-wrap; overflow-wrap: anywhere;
  }
  pre code { border: 0; background: none; padding: 0; }
  hr { border: 0; border-top: 1px solid var(--line); margin: 1.8em 0; }
  table {
    width: 100%; max-width: 100%; border-collapse: collapse; margin: 1em 0 1.4em;
    font-size: 0.84em; line-height: 1.45;
  }
  th, td {
    text-align: left; vertical-align: top;
    padding: 0.5em 0.7em; border: 1px solid var(--line);
    /* Break at spaces and hyphens only. `anywhere` here shredded record IDs
       ("WO-F-001" stacked one character per line) and split headers mid-word,
       which is worse on a wall display than a wide cell. Long unbreakable code
       spans still get `anywhere` from the `code` rule below. */
    overflow-wrap: normal;
    min-width: 5ch;
  }
  th { background: #0d1a29; color: #cddcf2; font-weight: 600; }
  tr:nth-child(even) td { background: rgba(255,255,255,0.018); }
  strong { color: #fff; }
  @media (max-width: 760px) {
    #meta .sub { display: none; }
    button { padding: 0.4em 0.6em; }
  }
  /* Narrow wall screens (this machine's X display is 839x756): a six-column
     table cannot fit at full size, so trade a little type size for the whole
     row being visible instead of clipped behind a horizontal scrollbar. */
  @media (max-width: 1000px) {
    table { font-size: 0.72em; line-height: 1.35; }
    th, td { padding: 0.38em 0.42em; }
  }
</style>
</head>
<body>
<header id="bar">
  <span class="brand">REPORT VIEW</span>
  <span class="case" id="case">—</span>
  <span id="meta">
    <span class="title" id="title">Waiting for a report…</span>
    <span class="sub" id="sub">—</span>
  </span>
  <span id="state">CONNECTING</span>
  <span class="buttons">
    <button id="btn-scroll" type="button" aria-pressed="false" title="Slow auto-scroll (S)">Auto-scroll</button>
    <button id="btn-refresh" type="button" title="Refresh now (R)">Refresh</button>
    <button id="btn-full" type="button" title="Fullscreen (F)">Fullscreen</button>
  </span>
</header>

<main>
  <div id="empty">
    <p>No report file found.</p>
    <p>When the Reporting Specialist writes one it appears here automatically.<br>
       Expected: <code>cases/&lt;CASE&gt;/reports/&lt;case&gt;-report.md</code></p>
  </div>
  <article id="doc"></article>
</main>

<script>
(function () {
  const params = new URLSearchParams(location.search);
  const pinnedCase = params.get("case") || "";
  const pinnedFile = params.get("file") || "";
  const intervalMs = Number(params.get("interval") || "5000") || 5000;

  const el = {
    doc: document.getElementById("doc"),
    empty: document.getElementById("empty"),
    case: document.getElementById("case"),
    title: document.getElementById("title"),
    sub: document.getElementById("sub"),
    state: document.getElementById("state"),
    scroll: document.getElementById("btn-scroll"),
    refresh: document.getElementById("btn-refresh"),
    full: document.getElementById("btn-full"),
  };

  let seenMtime = null;
  let scrolling = false;
  let raf = null;
  let carried = 0;
  let lastTs = 0;

  function setState(text, cls) {
    el.state.textContent = text;
    el.state.className = cls || "";
  }

  function ago(iso) {
    const then = new Date(iso).getTime();
    if (!Number.isFinite(then)) return "just now";
    const s = Math.max(0, Math.round((Date.now() - then) / 1000));
    if (s < 60) return s + "s ago";
    const m = Math.floor(s / 60);
    if (m < 60) return m + "m " + (s % 60) + "s ago";
    return Math.floor(m / 60) + "h " + (m % 60) + "m ago";
  }

  function flashUpdated() {
    setState("UPDATED", "updated");
    setTimeout(() => setState("LIVE", "live"), 2500);
  }

  async function load(isPoll) {
    const qs = pinnedFile
      ? "?file=" + encodeURIComponent(pinnedFile)
      : pinnedCase
        ? "?case=" + encodeURIComponent(pinnedCase)
        : "";
    const url = "/api/report" + qs;
    try {
      const res = await fetch(url, { cache: "no-store" });
      const data = await res.json();
      if (!res.ok || !data.ok) throw new Error(data.error || res.statusText);

      el.case.textContent = data.case;
      el.title.textContent = data.title;
      el.sub.textContent = data.file + "  ·  " + data.size + " bytes  ·  edited " + ago(data.updated_iso);
      el.empty.style.display = "none";

      if (data.mtime_ms !== seenMtime) {
        const first = seenMtime === null;
        seenMtime = data.mtime_ms;
        el.doc.classList.add("dim");
        el.doc.innerHTML = data.html;
        requestAnimationFrame(() => el.doc.classList.remove("dim"));
        setState(first ? "LIVE" : "UPDATED", "live");
        if (!first) flashUpdated();
      } else {
        setState("LIVE", "live");
      }
    } catch (err) {
      setState("OFFLINE", "offline");
      if (!isPoll) {
        el.empty.style.display = "block";
        el.doc.innerHTML = "";
      }
    }
  }

  function tick(ts) {
    if (!scrolling) return;
    if (!lastTs) lastTs = ts;
    const dt = Math.min(120, ts - lastTs);
    lastTs = ts;
    carried += (dt / 1000) * 26;
    const step = Math.floor(carried);
    if (step > 0) {
      carried -= step;
      window.scrollBy(0, step);
      if (window.innerHeight + window.scrollY >= document.body.scrollHeight - 2) {
        toggleScroll(false);
        return;
      }
    }
    raf = requestAnimationFrame(tick);
  }

  function toggleScroll(force) {
    scrolling = typeof force === "boolean" ? force : !scrolling;
    el.scroll.setAttribute("aria-pressed", scrolling ? "true" : "false");
    lastTs = 0;
    carried = 0;
    if (scrolling) raf = requestAnimationFrame(tick);
    else if (raf) cancelAnimationFrame(raf);
  }

  el.refresh.addEventListener("click", () => load(false));
  el.scroll.addEventListener("click", () => toggleScroll());
  el.full.addEventListener("click", () => {
    if (document.fullscreenElement) document.exitFullscreen();
    else document.documentElement.requestFullscreen();
  });

  document.addEventListener("keydown", (e) => {
    if (e.target.matches("input, textarea")) return;
    if (e.key === "s" || e.key === "S") toggleScroll();
    if (e.key === "r" || e.key === "R") load(false);
    if (e.key === "f" || e.key === "F") el.full.click();
  });

  load(false);
  setInterval(() => load(true), intervalMs);
})();
</script>
</body>
</html>
"""


def payload(path: Path) -> dict:
    markdown = report_lib.read_report(path)
    stat = path.stat()
    return {
        "ok": True,
        "case": report_lib.case_of(path),
        "file": str(path),
        "title": report_lib.title_of(markdown),
        "size": stat.st_size,
        "mtime_ms": int(stat.st_mtime * 1000),
        "updated_iso": datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat(),
        "markdown": markdown,
        "html": report_lib.md_to_html(markdown),
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "OSINTReportScreen/1.0"
    pinned_case: str | None = None

    def log_message(self, fmt: str, *args) -> None:  # quieter wall-display logs
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _send(self, status: int, body: bytes, ctype: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            pass

    def _json(self, status: int, obj: dict) -> None:
        body = json.dumps(obj).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802 — BaseHTTPRequestHandler API
        parsed = urlparse(self.path)

        if parsed.path in ("/", "/index.html"):
            self._send(HTTPStatus.OK, PAGE.encode("utf-8"), "text/html; charset=utf-8")
            return

        if parsed.path == "/healthz":
            self._json(HTTPStatus.OK, {"status": "ok", "service": "report-screen"})
            return

        if parsed.path == "/api/report":
            query = parse_qs(parsed.query)
            file_arg = (query.get("file") or [""])[0] or None
            case = (query.get("case") or [self.pinned_case or ""])[0] or None
            try:
                path = report_lib.resolve_report(case=case, path=file_arg)
            except report_lib.ReportError as exc:
                self._json(HTTPStatus.NOT_FOUND, {"ok": False, "error": str(exc)})
                return
            try:
                self._json(HTTPStatus.OK, payload(path))
            except report_lib.ReportError as exc:
                self._json(HTTPStatus.INTERNAL_SERVER_ERROR, {"ok": False, "error": str(exc)})
            return

        # Static files are not served; anything else is a 404.
        self._json(HTTPStatus.NOT_FOUND, {"ok": False, "error": "not found"})


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fullscreen report view for the wall display.")
    parser.add_argument("--case", help="pin the view to one case directory (default: newest report)")
    parser.add_argument("--file", help="show one specific Markdown file")
    parser.add_argument("--host", default="127.0.0.1", help="bind address (default 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8787, help="port (default 8787)")
    args = parser.parse_args(argv)

    try:
        resolved = report_lib.resolve_report(case=args.case, path=args.file)
    except report_lib.ReportError as exc:
        # Not fatal: the Reporting Specialist may not have written anything yet.
        print(f"note: {exc}", file=sys.stderr)
        resolved = None

    Handler.pinned_case = args.case
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    server.daemon_threads = True

    shown = f"{resolved} ({report_lib.case_of(resolved)})" if resolved else "no report yet"
    print(f"report screen : http://{args.host}:{args.port}/")
    print(f"showing       : {shown}")
    print("fullscreen    : open the URL and press F (or the Fullscreen button)")
    print("stop          : Ctrl-C")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
