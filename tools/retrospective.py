#!/usr/bin/env python3
"""Phase 2 of the learning loop: write a retrospective for a finished case.

Scores the case from its artefacts (via tools/validate-case.py), maps each failing
check to a failure class with a known remedy, and writes the result into the case
directory so the next run and the proposal step have data to work from.

    python3 tools/retrospective.py MY-CYBERATTACK-2026
    python3 tools/retrospective.py --newest
    python3 tools/retrospective.py --newest --quiet     # for run-case.sh

Writes:
    cases/<CASE>/analysis/retrospective.json   machine-readable (the input to phase 3)
    cases/<CASE>/analysis/retrospective.md     human-readable

No model is consulted. Every classification below is a rule over a measured
number, which is what makes the diagnosis auditable and reproducible.

Exit code 0 when the case passes, 1 when it fails. A retrospective is written
either way: a failing case is exactly the one worth learning from.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parent
CASES = WORKSPACE / "cases"
VALIDATOR = TOOLS / "validate-case.py"

# ---------------------------------------------------------------------------
# Failure classes. Each names the skill that can learn from it, or None when the
# fault is structural (a runtime or policy problem a skill edit cannot fix).
#
#   agent-fixable  -> the proposal step may draft an additive lesson
#   escalate       -> a human must decide; no skill edit is generated
# ---------------------------------------------------------------------------
CLASSES = {
    "capture-gap": {
        "owner": "collector",
        "kind": "agent-fixable",
        "signal": "a cited URL has no captured evidence",
        "remedy": (
            "Capture before citing. Fetch the URL into evidence/ and record its "
            "hash before it appears in a record. A citation without a capture is "
            "not a source."
        ),
    },
    "quote-drift": {
        "owner": "collector",
        "kind": "agent-fixable",
        "signal": "an excerpt does not appear in its captured page",
        "remedy": (
            "Quote from the capture, not from memory. Copy the passage out of the "
            "retrieved text; if the exact words are not there, record the claim as "
            "unsupported rather than paraphrasing into a quote."
        ),
    },
    "requirement-dropped": {
        "owner": "lead",
        "kind": "agent-fixable",
        "signal": "a requirement id from the brief is absent from the report",
        "remedy": (
            "Account for every requirement you were given. An unanswered RQ goes "
            "into the register as a stated gap, never as silence."
        ),
    },
    "report-stub": {
        "owner": "reporting",
        "kind": "agent-fixable",
        "signal": "the report is missing, short, or carries placeholders",
        "remedy": (
            "A report is a product, not a placeholder. Every section is written or "
            "explicitly declared empty with a reason; no TBD survives to disk."
        ),
    },
    "child-missing": {
        "owner": None,
        "kind": "escalate",
        "signal": "a specialist output is absent",
        "remedy": (
            "Structural: the child did not run. Check the delegation budget "
            "(`hermes config get delegation.oneshot_max_children`) and whether the "
            "run was stopped early. A skill edit cannot fix this."
        ),
    },
    "role-overreach": {
        "owner": None,
        "kind": "escalate",
        "signal": "an artefact appears where its owner may not write it",
        "remedy": (
            "Policy: a role produced another role's artefact. This is the failure "
            "the boundary table exists to prevent; it needs a human decision, not "
            "a lesson."
        ),
    },
    "fetch-misuse": {
        "owner": None,
        "kind": "escalate",
        "signal": "a record rests on a capture that failed to fetch",
        "remedy": (
            "Policy: evidence marked failed was used as support. Treat as a "
            "correctness incident until investigated."
        ),
    },
    "schema-invalid": {
        "owner": "collector",
        "kind": "agent-fixable",
        "signal": "a record carries a field value outside the schema's domain",
        "remedy": (
            "Use the schema's own vocabulary. assertion_class, "
            "verification_status and confidence have fixed values; an invented "
            "label is rejected downstream."
        ),
    },
    "report-section-missing": {
        "owner": "reporting",
        "kind": "agent-fixable",
        "signal": "a required report section is absent",
        "remedy": (
            "Write the required sections in order, even when a section is empty. "
            "A missing contradictions section reads as 'none found' when it may "
            "mean 'not looked for'."
        ),
    },
}

# Which skill a class writes to, per discipline. The collector classes are
# resolved to the discipline that actually produced the bad record.
SKILL_DIR = {
    "lead": "lead-analyst",
    "reporting": "reporting",
}


def run_validator(case: str) -> dict:
    """The scorecard as JSON. Raises if the validator itself breaks."""
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), case, "--json"],
        capture_output=True, text=True, timeout=300,
    )
    if not proc.stdout.strip():
        raise RuntimeError(
            f"validator produced no output (exit {proc.returncode}): "
            f"{proc.stderr.strip()[:300]}"
        )
    return json.loads(proc.stdout)


def diagnose(scorecard: dict) -> list[dict]:
    """Map failing checks to failure classes. Rule-based, no model."""
    found: list[dict] = []
    checks = scorecard.get("checks", {})

    def add(cls: str, detail: str, disciplines: list[str] | None = None):
        spec = CLASSES[cls]
        found.append({
            "class": cls,
            "kind": spec["kind"],
            "signal": spec["signal"],
            "detail": detail,
            "owner": spec["owner"],
            "disciplines": disciplines or [],
            "remedy": spec["remedy"],
        })

    ev = checks.get("evidence", {})
    ed = ev.get("detail", {})
    if not ev.get("ok", True):
        if ed.get("no_manifest_entry"):
            add("capture-gap", f"{ed['no_manifest_entry']} cited URL(s) have no capture",
                sorted((ed.get("failures_by_discipline") or {}).keys()))
        if ed.get("hash_mismatch"):
            add("fetch-misuse", f"{ed['hash_mismatch']} capture(s) no longer match "
                                "their recorded hash")
        if ed.get("capture_missing"):
            add("capture-gap", f"{ed['capture_missing']} manifest entr(ies) point at a "
                               "missing file")

    q = checks.get("quotes", {})
    qd = q.get("detail", {})
    if qd.get("not_found"):
        add("quote-drift", f"{qd['not_found']} excerpt(s) not found in the capture "
                           f"({qd.get('match_pct', 0)}% matched)",
            sorted((qd.get("failures_by_discipline") or {}).keys()))

    c = checks.get("coverage", {})
    cd = c.get("detail", {})
    if not c.get("ok", True) and cd.get("missing"):
        add("requirement-dropped",
            f"not in the report: {', '.join(cd['missing'])}")

    r = checks.get("report", {})
    rd = r.get("detail", {})
    if not r.get("ok", True):
        add("report-stub", rd.get("reasons", ["report missing or unusable"])[0]
            if rd.get("reasons") else "report missing or unusable")
    elif rd.get("missing_sections"):
        add("report-section-missing",
            f"absent: {', '.join(rd['missing_sections'])}")

    d = checks.get("disciplines", {})
    dd = d.get("detail", {})
    if dd.get("missing"):
        add("child-missing", f"absent: {', '.join(dd['missing'])}")

    o = checks.get("ownership", {})
    if not o.get("ok", True):
        add("role-overreach", "; ".join(o.get("reasons", [])[:2]))

    f = checks.get("failures", {})
    if not f.get("ok", True):
        add("fetch-misuse", f"{f.get('detail', {}).get('records_supported_by_failed_capture', 0)} "
                            "record(s) rest on a failed capture")

    s = checks.get("schema", {})
    sd = s.get("detail", {})
    if sd.get("problems"):
        add("schema-invalid", f"{sd['problems']} schema issue(s); "
                              f"e.g. {(sd.get('examples') or [''])[0]}")

    # collapse duplicates of the same class
    merged: dict[str, dict] = {}
    for item in found:
        if item["class"] in merged:
            merged[item["class"]]["detail"] += "; " + item["detail"]
        else:
            merged[item["class"]] = item
    return list(merged.values())


def collector_disciplines(scorecard: dict) -> list[str]:
    """Which collectors ran, so a collector lesson lands in the right skill."""
    present = scorecard.get("checks", {}).get("disciplines", {}).get("detail", {}).get("present", {})
    out = []
    for key, skill in (("collection-web", "web-osint"),
                       ("collection-socmint", "socmint"),
                       ("collection-darkweb", "darkweb")):
        if present.get(key):
            out.append(skill)
    return out


def target_skills(finding: dict, ran: list[str]) -> list[str]:
    """Which skill files a finding could be turned into a lesson for."""
    owner = finding.get("owner")
    if finding["kind"] != "agent-fixable" or not owner:
        return []
    if owner == "collector":
        # Attribute to the discipline that produced the bad record. Falling back
        # to "every collector" writes the same lesson three times for one fault.
        named = [d for d in finding.get("disciplines", []) if d in ("web-osint", "socmint", "darkweb")]
        return named or []
    if owner in SKILL_DIR:
        return [SKILL_DIR[owner]]
    return []


def build(case: str) -> dict:
    scorecard = run_validator(case)
    findings = diagnose(scorecard)
    ran = collector_disciplines(scorecard)

    for finding in findings:
        finding["skills"] = target_skills(finding, ran)

    return {
        "case": case,
        "generated_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "verdict": scorecard.get("verdict"),
        "records": scorecard.get("records"),
        "captures": scorecard.get("captures"),
        "checks": {name: {"ok": c["ok"], "critical": c["critical"],
                          "detail": c["detail"]}
                   for name, c in scorecard.get("checks", {}).items()},
        "findings": findings,
        "agent_fixable": [f["class"] for f in findings if f["kind"] == "agent-fixable"],
        "escalate": [f["class"] for f in findings if f["kind"] == "escalate"],
        "scorecard_warnings": scorecard.get("warnings", []),
    }


def render_markdown(record: dict) -> str:
    lines = [
        f"# Retrospective — {record['case']}",
        "",
        "| Field | Value |",
        "|---|---|",
        f"| Generated | {record['generated_utc']} |",
        f"| Verdict | **{str(record['verdict']).upper()}** |",
        f"| Records scored | {record['records']} |",
        f"| Captures checked | {record['captures']} |",
        f"| Agent-fixable findings | {len(record['agent_fixable']) or 'none'} |",
        f"| Need a human | {len(record['escalate']) or 'none'} |",
        "",
        "Produced by `tools/retrospective.py` from measured artefacts only. No model",
        "was asked whether this run was good.",
        "",
    ]

    if not record["findings"]:
        lines += [
            "## Findings",
            "",
            "None. Every critical check passed and no advisory check fired. There is",
            "nothing for the proposal step to learn from this case.",
            "",
        ]
    else:
        lines += ["## Findings", ""]
        for i, f in enumerate(record["findings"], 1):
            lines += [
                f"### {i}. `{f['class']}` — {f['kind']}",
                "",
                f"- **Signal:** {f['signal']}",
                f"- **Measured:** {f['detail']}",
            ]
            if f["skills"]:
                lines.append(f"- **Candidate skill(s):** {', '.join(f['skills'])}")
            lines += [
                f"- **Remedy on file:** {f['remedy']}",
                "",
            ]

    lines += ["## Checks", "", "| Check | Result | Detail |", "|---|---|---|"]
    for name, c in record["checks"].items():
        flag = "pass" if c["ok"] else ("FAIL" if c["critical"] else "warn")
        detail = json.dumps(c["detail"], ensure_ascii=False)
        if len(detail) > 160:
            detail = detail[:157] + "…"
        lines.append(f"| `{name}` | {flag} | {detail} |")

    if record["scorecard_warnings"]:
        lines += ["", "## Warnings", ""]
        lines += [f"- {w}" for w in record["scorecard_warnings"]]

    lines += [
        "",
        "## Next step",
        "",
        "Run `python3 tools/learn.py propose --case "
        f"{record['case']}` to draft a reviewable lesson for the agent-fixable",
        "findings. Phases 2–3 write proposals only; nothing is applied to a skill",
        "without an explicit `learn.py apply`.",
        "",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Write a retrospective for a finished case.")
    parser.add_argument("case", nargs="?", help="case id")
    parser.add_argument("--newest", action="store_true", help="most recently modified case")
    parser.add_argument("--quiet", action="store_true", help="no stdout, exit code only")
    args = parser.parse_args(argv)

    case = args.case
    if args.newest or not case:
        dirs = [p for p in CASES.iterdir() if p.is_dir() and (p / "reports").is_dir()]
        if not dirs:
            print("error: no case with a reports/ folder", file=sys.stderr)
            return 1
        case = max(dirs, key=lambda p: p.stat().st_mtime).name

    try:
        record = build(case)
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1

    out = CASES / case / "analysis"
    out.mkdir(parents=True, exist_ok=True)
    (out / "retrospective.json").write_text(
        json.dumps(record, indent=2) + "\n", encoding="utf-8")
    (out / "retrospective.md").write_text(render_markdown(record), encoding="utf-8")

    if not args.quiet:
        print(f"case        : {record['case']}")
        print(f"verdict     : {str(record['verdict']).upper()}")
        print(f"findings    : {len(record['findings'])} "
              f"({len(record['agent_fixable'])} agent-fixable, "
              f"{len(record['escalate'])} for a human)")
        for f in record["findings"]:
            print(f"  - {f['class']:<24} {f['kind']:<12} {f['detail'][:60]}")
        print(f"written     : {out / 'retrospective.json'}")
        print(f"              {out / 'retrospective.md'}")

    return 0 if record["verdict"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
