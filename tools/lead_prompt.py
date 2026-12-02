#!/usr/bin/env python3
"""Render the Lead orchestration prompt — one source for every entry point.

`tools/run-case.sh` and the dashboard's tasking console both start a case with
`hermes -z`. If each carried its own prompt they would drift, and a run started
from the browser would not get the role boundaries the shell run gets. This
renders `tools/lead-prompt.txt` so there is exactly one contract.

    python3 tools/lead_prompt.py --case MY-CASE-2026 \
        --brief cases/MY-CASE-2026/collection/tasking-brief.md

    python3 tools/lead_prompt.py --case MY-CASE-2026 \
        --task "investigate X on public sources"

With neither --brief nor --task it reads the task from stdin.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parent
TEMPLATE = TOOLS / "lead-prompt.txt"

CASE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")


def report_path(case: str) -> str:
    """cases/<CASE>/reports/<case-slug>-report.md, the same rule run-case.sh uses."""
    return f"cases/{case}/reports/{case.lower()}-report.md"


def render(case: str, tasking: str) -> str:
    if not CASE_RE.match(case):
        raise ValueError(f"unusable case id: {case!r}")

    template = TEMPLATE.read_text(encoding="utf-8")
    values = {
        "{{CASE}}": case,
        "{{WORKSPACE}}": str(WORKSPACE),
        "{{REPORT}}": report_path(case),
        "{{TASKING}}": tasking.strip(),
    }
    out = template
    for key, value in values.items():
        out = out.replace(key, value)

    if "{{" in out:
        raise ValueError(f"unrendered placeholder in {TEMPLATE}")
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Render the Lead orchestration prompt for a case.")
    parser.add_argument("--case", required=True, help="case id, e.g. MY-CASE-2026")
    parser.add_argument("--brief", help="path to a tasking brief the Lead must read")
    parser.add_argument("--task", help="task text, when there is no brief file")
    parser.add_argument("--out", help="write to this file instead of stdout")
    args = parser.parse_args(argv)

    if args.brief and args.task:
        print("error: give --brief or --task, not both", file=sys.stderr)
        return 2

    if args.brief:
        brief = str(Path(args.brief).expanduser().resolve())
        tasking = (
            f"The tasking brief is at {brief}. Read it, then execute it exactly. "
            f"Everything this run produces belongs to case {args.case}."
        )
    elif args.task:
        tasking = (
            f"Tasking: {args.task.strip()}\n\n"
            f"Turn this into a numbered requirement set (RQ-01, RQ-02, ...), then "
            f"execute it. Everything this run produces belongs to case {args.case}."
        )
    else:
        raw = sys.stdin.read().strip()
        if not raw:
            print("error: no task. Pass --brief, --task, or pipe text on stdin.",
                  file=sys.stderr)
            return 2
        tasking = raw

    try:
        text = render(args.case, tasking)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
