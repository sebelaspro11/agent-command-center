#!/usr/bin/env python3
"""Shared helpers for the report screen and the Telegram sender.

Two jobs only:

  * find and read the report Markdown that the Reporting Specialist writes;
  * turn that Markdown into HTML for the wall display.

No third-party packages. Reports are treated as untrusted text: everything is
HTML-escaped before any tag is added, so a report cannot inject markup into the
display page by containing raw HTML.
"""

from __future__ import annotations

import html
import re
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent
CASES = WORKSPACE / "cases"

_CASE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


class ReportError(Exception):
    """A report could not be located or read."""


def list_reports(case: str | None = None) -> list[Path]:
    """Every report Markdown file, newest first. Optionally pinned to one case."""
    if case:
        if not _CASE_RE.match(case):
            raise ReportError(f"unusable case name: {case!r}")
        found = [p for p in (CASES / case / "reports").glob("*.md") if p.is_file()]
    else:
        found = [p for p in CASES.glob("*/reports/*.md") if p.is_file()]

    return sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)


def resolve_report(case: str | None = None, path: str | None = None) -> Path:
    """Pick the report to show: an explicit path, a pinned case, or newest."""
    if path:
        candidate = Path(path).expanduser()
        if not candidate.is_absolute():
            candidate = WORKSPACE / candidate
        candidate = candidate.resolve()
        # The display and the sender read reports and nothing else. A path that
        # escaped cases/ (a typo, a symlink, a hand-edited URL) is refused rather
        # than served.
        if CASES.resolve() not in candidate.parents:
            raise ReportError(f"refusing a report outside cases/: {candidate}")
        if not candidate.is_file():
            raise ReportError(f"no such report file: {candidate}")
        return candidate

    reports = list_reports(case)
    if not reports:
        scope = f"case {case}" if case else "any case"
        raise ReportError(f"no report found under cases/ for {scope}")
    return reports[0]


def read_report(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ReportError(f"cannot read {path}: {exc}") from exc


def case_of(path: Path) -> str:
    """cases/<CASE>/reports/<file>.md -> <CASE>; 'case' as a fallback."""
    parts = path.parts
    try:
        idx = parts.index("cases")
        return parts[idx + 1]
    except (ValueError, IndexError):
        return "case"


def title_of(markdown: str) -> str:
    for line in markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
        if stripped:
            return stripped[:120]
    return "(untitled report)"


# --------------------------------------------------------------------------
# Markdown -> HTML
# --------------------------------------------------------------------------

_CODE_SPAN = re.compile(r"`([^`]+)`")
_LINK = re.compile(r"\[([^\]]+)\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
_BOLD = re.compile(r"\*\*(.+?)\*\*", re.S)
_STRIKE = re.compile(r"~~(.+?)~~", re.S)
_ITALIC_STAR = re.compile(r"(?<!\*)\*([^*\n]+)\*(?!\*)")
_ITALIC_UNDER = re.compile(r"(?<![\w])_([^_\n]+)_(?![\w])")

_BLOCK_START = re.compile(
    r"^(?:#{1,6}\s|```|>|\||[-*+]\s|\d+[.)]\s|-{3,}$|\*{3,}$|_{3,}$)"
)
_LIST_ITEM = re.compile(r"^(?:[-*+]|\d+[.)])\s+(.*)$")
_ORDERED_ITEM = re.compile(r"^\d+[.)]\s+")


def _inline(text: str) -> str:
    """Escape, then apply the inline spans. Code spans are stashed first."""
    code_bits: list[str] = []

    def stash(match: re.Match[str]) -> str:
        code_bits.append(html.escape(match.group(1), quote=False))
        return f"\x00{len(code_bits) - 1}\x00"

    text = _CODE_SPAN.sub(stash, text)
    text = html.escape(text, quote=False)

    def link(match: re.Match[str]) -> str:
        label = match.group(1)
        href = html.unescape(match.group(2))
        if not re.match(r"^(?:https?://|mailto:|#)", href, re.I):
            return match.group(0)
        safe = html.escape(href, quote=True)
        return f'<a href="{safe}" target="_blank" rel="noopener noreferrer">{label}</a>'

    text = _LINK.sub(link, text)
    text = _BOLD.sub(r"<strong>\1</strong>", text)
    text = _STRIKE.sub(r"<del>\1</del>", text)
    text = _ITALIC_STAR.sub(r"<em>\1</em>", text)
    text = _ITALIC_UNDER.sub(r"<em>\1</em>", text)

    for index, bit in enumerate(code_bits):
        text = text.replace(f"\x00{index}\x00", f"<code>{bit}</code>")
    return text


def _cells(row: str) -> list[str]:
    row = row.strip()
    if row.startswith("|"):
        row = row[1:]
    if row.endswith("|"):
        row = row[:-1]
    return [cell.strip() for cell in row.split("|")]


def _table(rows: list[str]) -> str:
    if not rows:
        return ""
    header = _cells(rows[0])
    body = rows[1:]
    if body and re.match(r"^[\s:|-]+$", body[0]):
        body = body[1:]

    head = "".join(f"<th>{_inline(c)}</th>" for c in header)
    out = [f"<table><thead><tr>{head}</tr></thead><tbody>"]
    for row in body:
        tds = "".join(f"<td>{_inline(c)}</td>" for c in _cells(row))
        out.append(f"<tr>{tds}</tr>")
    out.append("</tbody></table>")
    return "".join(out)


def _list(items: list[tuple[int, str, bool]]) -> str:
    """Render (indent, text, ordered) tuples as a nested list."""

    def render(block: list[tuple[int, str, bool]]) -> str:
        if not block:
            return ""
        base = min(indent for indent, _, _ in block)
        tag = "ol" if block[0][2] else "ul"
        out = [f"<{tag}>"]
        i = 0
        while i < len(block):
            indent, text, _ = block[i]
            out.append(f"<li>{_inline(text)}")
            j = i + 1
            nested: list[tuple[int, str, bool]] = []
            while j < len(block) and block[j][0] > base:
                nested.append(block[j])
                j += 1
            if nested:
                out.append(render(nested))
            out.append("</li>")
            i = j
        out.append(f"</{tag}>")
        return "".join(out)

    return render(items)


def md_to_html(markdown: str) -> str:
    lines = markdown.splitlines()
    out: list[str] = []
    i = 0

    while i < len(lines):
        raw = lines[i]
        stripped = raw.strip()

        if not stripped:
            i += 1
            continue

        if stripped.startswith("```"):
            lang = stripped[3:].strip().split()[0] if stripped[3:].strip() else ""
            i += 1
            code: list[str] = []
            while i < len(lines) and not lines[i].strip().startswith("```"):
                code.append(lines[i])
                i += 1
            i += 1  # closing fence (or EOF)
            cls = f' class="lang-{html.escape(lang, quote=True)}"' if lang else ""
            body = html.escape("\n".join(code), quote=False)
            out.append(f"<pre><code{cls}>{body}</code></pre>")
            continue

        heading = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if heading:
            level = len(heading.group(1))
            text = heading.group(2).rstrip("#").strip()
            out.append(f"<h{level}>{_inline(text)}</h{level}>")
            i += 1
            continue

        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            out.append("<hr>")
            i += 1
            continue

        if stripped.startswith(">"):
            quoted: list[str] = []
            while i < len(lines) and lines[i].strip().startswith(">"):
                quoted.append(re.sub(r"^>\s?", "", lines[i].strip()))
                i += 1
            out.append(f"<blockquote>{md_to_html(chr(10).join(quoted))}</blockquote>")
            continue

        if stripped.startswith("|"):
            rows: list[str] = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                rows.append(lines[i].strip())
                i += 1
            out.append(_table(rows))
            continue

        if _LIST_ITEM.match(stripped):
            items: list[tuple[int, str, bool]] = []
            while i < len(lines):
                line = lines[i]
                text = line.strip()
                match = _LIST_ITEM.match(text)
                if match:
                    indent = len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip())
                    items.append((indent, match.group(1).strip(), bool(_ORDERED_ITEM.match(text))))
                    i += 1
                elif text and line[:1] in (" ", "\t") and items:
                    # Wrapped continuation of the previous item.
                    indent, prev, ordered = items[-1]
                    items[-1] = (indent, f"{prev} {text}", ordered)
                    i += 1
                else:
                    break
            out.append(_list(items))
            continue

        paragraph: list[str] = [stripped]
        i += 1
        while i < len(lines):
            text = lines[i].strip()
            if not text or _BLOCK_START.match(text):
                break
            paragraph.append(text)
            i += 1
        out.append(f"<p>{_inline(' '.join(paragraph))}</p>")

    return "\n".join(out)
