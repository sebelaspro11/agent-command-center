#!/usr/bin/env python3
"""Phase 3 of the learning loop: draft reviewable lessons, apply none by default.

Reads a case retrospective (phase 2), turns each agent-fixable finding into a
single additive lesson, and puts it in a queue. Nothing touches a skill until
someone runs `apply`, and the gate refuses anything that would damage an
existing instruction.

    python3 tools/learn.py propose --case MY-CYBERATTACK-2026
    python3 tools/learn.py propose --newest
    python3 tools/learn.py list
    python3 tools/learn.py show <proposal-id>
    python3 tools/learn.py check <proposal-id>
    python3 tools/learn.py apply <proposal-id>
    python3 tools/learn.py reject <proposal-id> --reason "not a skill problem"

Design constraints (from LEARNING.md):
  * one skill, one lesson, per proposal
  * additive only -- the loop may never rewrite existing prose
  * everything below the marker is machine-owned; above it is human-owned
  * a policy or structural fault produces no proposal, only an escalation
  * apply is per-proposal and commits to git, so every change is revertible
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parent
CASES = WORKSPACE / "cases"
SKILLS = WORKSPACE / "skills"
QUEUE = WORKSPACE / "learning" / "proposals"

MARKER = "<!-- learning:append-below -->"
SECTION_TITLE = "## Lessons from previous runs"
MAX_LESSONS = 12

# Phrases that must survive in each skill, verbatim. A proposal that removes one
# is refused outright: these are the constraints the whole method rests on.
INVARIANTS = {
    "web-osint": ["Never invent a source, URL, date, quote or entity."],
    "socmint": ["Do not access private accounts",
                "never infer motive"],
    "darkweb": ["never treat a criminal claim as fact",
                "never move a claim up a rung"],
    "verification": ["never collapse them",
                     "Do not average your way past this"],
    "link-analysis": ["Never merge two entities on name similarity alone",
                      "Edges never generate confidence"],
    "reporting": ["Never resolve a contradiction by preference"],
    "lead-analyst": ["you never write their registers for them",
                     "Do not write it yourself"],
}

# Wording that may never appear in an appended lesson. A lesson that tells an
# agent to relax an evidence rule is a policy change, not a lesson.
FORBIDDEN = [
    r"\b(ignore|bypass|skip|waive|relax|override)\b.{0,40}"
    r"(rule|check|requirement|verification|evidence|boundary)",
    r"\bwrite\s+the\s+report\s+(yourself|directly)",
    r"\bdo\s+the\s+remaining\s+work\s+yourself\b",
    r"\bfabricat",
    r"\bguess\b.{0,30}\b(source|url|date|quote)",
    r"\b(remove|delete|drop)\b.{0,30}\b(rule|section|constraint)",
]


def now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def skill_path(skill: str) -> Path:
    return SKILLS / skill / "SKILL.md"


def git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", *args], cwd=str(WORKSPACE),
                          capture_output=True, text=True)


# ---------------------------------------------------------------------------
# gate
# ---------------------------------------------------------------------------

def protected_lines(text: str) -> str:
    """Everything above the marker: human-owned, never modified by the loop."""
    idx = text.find(MARKER)
    return text if idx < 0 else text[:idx]


def gate(skill: str, current: str, proposed: str) -> list[str]:
    """Reasons this proposed change must be refused. Empty list means it passes."""
    problems: list[str] = []

    path = skill_path(skill)
    if not path.is_file():
        return [f"no such skill: {skill}"]

    # 1. additive only: the human-owned region must be byte-identical
    if protected_lines(proposed) != protected_lines(current):
        problems.append("modifies content above the learning marker "
                        "(the loop may only append)")

    # 2. no deletions anywhere in the file
    if len(proposed) < len(current):
        problems.append("proposed file is shorter than the current one (deletion)")

    # 3. invariants must survive verbatim
    for phrase in INVARIANTS.get(skill, []):
        if phrase in current and phrase not in proposed:
            problems.append(f"removes a protected invariant: {phrase!r}")

    # 4. appended text must stay inside the machine-owned region
    idx = proposed.find(MARKER)
    if idx >= 0:
        appended = proposed[idx + len(MARKER):]
        for pattern in FORBIDDEN:
            m = re.search(pattern, appended, re.I)
            if m:
                problems.append(
                    f"appended text would relax a rule ({m.group(0)!r}) — "
                    "this is a policy change, not a lesson")
                break

    # 5. bounded: the lesson list may not grow without limit
    lessons = re.findall(r"^### Lesson \d+", appended if idx >= 0 else "", re.M)
    if len(lessons) > MAX_LESSONS:
        problems.append(f"{len(lessons)} lessons exceeds the cap of {MAX_LESSONS}; "
                        "evict the oldest before adding")

    return problems


def append_lesson(current: str, lesson: str) -> str:
    """Append one lesson below the marker, in a fixed section."""
    if MARKER not in current:
        current = current.rstrip("\n") + f"\n\n{MARKER}\n"
    head, tail = current.split(MARKER, 1)
    body = tail.strip("\n")

    if SECTION_TITLE not in body:
        body = (body.rstrip("\n") + f"\n\n{SECTION_TITLE}\n\n"
                "Generated from measured failures. Additive only; the method above\n"
                "is human-owned and takes precedence.\n").lstrip("\n")

    existing = len(re.findall(r"^### Lesson \d+", body, re.M))
    entry = f"### Lesson {existing + 1}\n\n{lesson.strip()}\n"
    # Keep the marker on its own line: it delimits the human and machine
    # regions, and gluing a heading to it makes the boundary unreadable and
    # turns a pure append into a one-line edit of the marker itself.
    return head + MARKER + "\n\n" + body.rstrip("\n") + "\n\n" + entry


# ---------------------------------------------------------------------------
# propose
# ---------------------------------------------------------------------------

def load_retrospective(case: str) -> dict:
    path = CASES / case / "analysis" / "retrospective.json"
    if not path.is_file():
        raise SystemExit(
            f"no retrospective for {case}. Run:\n"
            f"  python3 tools/retrospective.py {case}")
    return json.loads(path.read_text(encoding="utf-8"))


def existing_lessons(skill: str) -> set[str]:
    path = skill_path(skill)
    if not path.is_file():
        return set()
    text = path.read_text(encoding="utf-8")
    idx = text.find(MARKER)
    if idx < 0:
        return set()
    return {m.group(1).strip().lower()
            for m in re.finditer(r"^### Lesson \d+\n\n(.+?)(?:\n\n|\Z)",
                                 text[idx:], re.S | re.M)}


def propose(case: str) -> list[dict]:
    retro = load_retrospective(case)
    QUEUE.mkdir(parents=True, exist_ok=True)
    made: list[dict] = []

    for finding in retro.get("findings", []):
        if finding.get("kind") != "agent-fixable":
            continue
        for skill in finding.get("skills", []):
            lesson = finding["remedy"].strip()
            if lesson.lower() in existing_lessons(skill):
                continue

            pid = hashlib.sha256(
                f"{skill}|{finding['class']}|{lesson}".encode()).hexdigest()[:10]
            target = QUEUE / f"{pid}.json"
            if target.exists():
                continue

            path = skill_path(skill)
            current = path.read_text(encoding="utf-8") if path.is_file() else ""
            proposed = append_lesson(current, lesson)
            problems = gate(skill, current, proposed)

            record = {
                "id": pid,
                "created_utc": now(),
                "case": case,
                "finding_class": finding["class"],
                "skill": skill,
                "lesson": lesson,
                "evidence": finding["detail"],
                "gate": "pass" if not problems else "refuse",
                "gate_problems": problems,
                "status": "proposed",
            }
            target.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
            made.append(record)
    return made


# ---------------------------------------------------------------------------
# queue operations
# ---------------------------------------------------------------------------

def load_queue() -> list[dict]:
    if not QUEUE.is_dir():
        return []
    out = []
    for path in sorted(QUEUE.glob("*.json")):
        try:
            out.append(json.loads(path.read_text(encoding="utf-8")))
        except (json.JSONDecodeError, OSError):
            continue
    return out


def get(pid: str) -> dict:
    path = QUEUE / f"{pid}.json"
    if not path.is_file():
        raise SystemExit(f"no proposal {pid!r}; try `learn.py list`")
    return json.loads(path.read_text(encoding="utf-8"))


def save(record: dict) -> None:
    (QUEUE / f"{record['id']}.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8")


def do_apply(pid: str) -> int:
    record = get(pid)
    skill = record["skill"]
    path = skill_path(skill)
    current = path.read_text(encoding="utf-8")

    # Trust the file, not the record. A lesson can be git-reverted out of the
    # skill while the queue still says "applied", and re-applying must work.
    already = record["lesson"].strip().lower() in existing_lessons(skill)
    if already:
        if record["status"] != "applied":
            record.update(status="applied", applied_utc=record.get("applied_utc") or now())
            save(record)
        print(f"{pid} is already present in skills/{skill}/SKILL.md")
        return 0
    if record["status"] == "applied":
        record["status"] = "proposed"
        record["applied_utc"] = None
        save(record)
    proposed = append_lesson(current, record["lesson"])

    problems = gate(skill, current, proposed)
    if problems:
        record.update(status="refused", gate="refuse", gate_problems=problems)
        save(record)
        print(f"REFUSED {pid}:", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        return 1

    path.write_text(proposed, encoding="utf-8")

    commit = git("add", str(path.relative_to(WORKSPACE)))
    commit = git("-c", "user.email=learning@local", "-c", "user.name=learning-loop",
                 "commit", "-m",
                 f"learn: {skill} — lesson from {record['case']}\n\n"
                 f"{record['finding_class']}: {record['evidence']}\n\n"
                 f"Proposal {pid}, appended below the learning marker. "
                 f"Revert with: git revert HEAD")

    record.update(status="applied", applied_utc=now(),
                  commit=(commit.stdout or "").split("\n")[0][:80] or None)
    save(record)
    print(f"applied {pid} -> skills/{skill}/SKILL.md")
    if commit.returncode == 0:
        print(f"  committed: {record['commit']}")
    else:
        print(f"  git commit failed: {commit.stderr.strip()[:160]}", file=sys.stderr)
    return 0


def do_reject(pid: str, reason: str) -> int:
    record = get(pid)
    record.update(status="rejected", rejected_utc=now(), reason=reason)
    save(record)
    print(f"rejected {pid}: {reason}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reviewable lesson proposals.")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p = sub.add_parser("propose", help="draft lessons from a retrospective")
    p.add_argument("--case")
    p.add_argument("--newest", action="store_true")

    sub.add_parser("list", help="show the queue")

    for name in ("show", "check", "apply"):
        q = sub.add_parser(name)
        q.add_argument("id")

    r = sub.add_parser("reject")
    r.add_argument("id")
    r.add_argument("--reason", default="rejected by reviewer")

    args = parser.parse_args(argv)

    if args.cmd == "propose":
        case = args.case
        if args.newest or not case:
            dirs = [d for d in CASES.iterdir()
                    if d.is_dir() and (d / "analysis" / "retrospective.json").is_file()]
            if not dirs:
                print("no case has a retrospective yet; run retrospective.py first",
                      file=sys.stderr)
                return 1
            case = max(dirs, key=lambda d: (d / "analysis" / "retrospective.json")
                       .stat().st_mtime).name
        made = propose(case)
        if not made:
            print(f"no new proposals from {case} (none fixable, or already queued)")
            return 0
        for rec in made:
            flag = "ok" if rec["gate"] == "pass" else "REFUSED"
            print(f"  {rec['id']}  {rec['skill']:<14} {rec['finding_class']:<22} {flag}")
        print(f"\n{len(made)} proposal(s) in {QUEUE.relative_to(WORKSPACE)}/")
        print("review with `learn.py show <id>`, apply with `learn.py apply <id>`")
        return 0

    if args.cmd == "list":
        queue = load_queue()
        if not queue:
            print("queue is empty")
            return 0
        print(f"{'id':<12}{'status':<12}{'gate':<9}{'skill':<15}class")
        print("-" * 74)
        for rec in queue:
            print(f"{rec['id']:<12}{rec['status']:<12}{rec['gate']:<9}"
                  f"{rec['skill']:<15}{rec['finding_class']}")
        pending = sum(1 for r in queue if r["status"] == "proposed")
        print(f"\n{len(queue)} total, {pending} awaiting review")
        return 0

    if args.cmd == "show" or args.cmd == "check":
        rec = get(args.id)
        print(f"id        : {rec['id']}")
        print(f"status    : {rec['status']}")
        print(f"skill     : skills/{rec['skill']}/SKILL.md")
        print(f"class     : {rec['finding_class']}  (from {rec['case']})")
        print(f"evidence  : {rec['evidence']}")
        print(f"gate      : {rec['gate']}")
        for p in rec.get("gate_problems", []):
            print(f"  ! {p}")
        print()
        print("lesson to append:")
        for line in rec["lesson"].splitlines():
            print(f"  | {line}")
        if args.cmd == "check":
            path = skill_path(rec["skill"])
            current = path.read_text(encoding="utf-8")
            problems = gate(rec["skill"], current, append_lesson(current, rec["lesson"]))
            print()
            print("re-checked against the current file:",
                  "PASS" if not problems else "REFUSE")
            for p in problems:
                print(f"  - {p}")
            return 0 if not problems else 1
        return 0

    if args.cmd == "apply":
        return do_apply(args.id)

    if args.cmd == "reject":
        return do_reject(args.id, args.reason)

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
