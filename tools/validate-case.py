#!/usr/bin/env python3
"""Score a case from its artefacts alone — no agent, no LLM, no self-report.

This is the measurement half of the learning loop. An agent grading its own run
is how a case ends up "finished" with the Lead having written the report. Every
check here reads files and hashes; none of them asks a model whether the work
was good.

    python3 tools/validate-case.py MY-CYBERATTACK-2026
    python3 tools/validate-case.py MY-CYBERATTACK-2026 --json
    python3 tools/validate-case.py --newest

Exit code 0 when every *critical* check passes, 1 otherwise. Warnings do not
fail the run; they are recorded because a learning pass needs them.

Checks
------
report      the report exists, is non-trivial, has no TBD, and carries the
            required sections and a human-review line
coverage    every RQ-id in the tasking brief is answered or declared a gap
evidence    every cited URL has a captured page whose SHA-256 matches the
            manifest — the claim that a source was retrieved is verifiable
quotes      each record's excerpt actually appears in the captured page text
failures    a page that failed to fetch is never presented as support
ownership   each artefact type appears only where its owner may write it
disciplines the six specialist outputs that the method requires are present
schema      records carry the fields and value domains the schema requires
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
import unicodedata
from datetime import datetime, timezone
from pathlib import Path

WORKSPACE = Path(__file__).resolve().parent.parent
CASES = WORKSPACE / "cases"
SCHEMAS = WORKSPACE / "schemas"

CASE_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]*$")
RQ_RE = re.compile(r"RQ-\d{2}")
TBD_RE = re.compile(r"\b(TBD|TODO|FIXME|XXX|\[insert|placeholder)\b", re.I)

REQUIRED_SECTIONS = [
    ("bottom line", r"bottom\s*line"),
    ("requirement coverage", r"requirement\s+coverage|\bRQ-01\b"),
    ("findings", r"##.*findings|##.*\brecords\b"),
    ("contradictions", r"contradiction"),
    ("gaps", r"\bgaps?\b"),
    ("human review", r"human\s+review"),
]

ASSERTION_CLASSES = {"fact-eligible", "claim-by-interested-party", "indicator"}
VERIFICATION_STATUS = {"unverified", "single-source", "corroborated", "contested", "orphaned"}
CONFIDENCE = {"High", "Moderate", "Low", "N/A"}


# --------------------------------------------------------------------------
# text normalisation — the quote test must not fail on typography alone
# --------------------------------------------------------------------------

_QUOTES = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"',
    "\u2013": "-", "\u2014": "-", "\u2015": "-", "\u2212": "-",
    "\u00a0": " ", "\u2007": " ", "\u202f": " ", "\u2009": " ",
    "\u200b": "", "\u200c": "", "\u200d": "", "\ufeff": "",
    "\u00ad": "", "\u2026": "...",
}


def normalise(text: str) -> str:
    """Collapse typography and whitespace so a quote test compares words."""
    if not text:
        return ""
    text = unicodedata.normalize("NFKC", text)
    for bad, good in _QUOTES.items():
        text = text.replace(bad, good)
    # extractors insert a space before punctuation; strip it on both sides
    text = re.sub(r"\s+([,.;:!?)\]])", r"\1", text)
    text = re.sub(r"([(\[])\s+", r"\1", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip().lower()


def sha256_of(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def capture_hashes(path: Path) -> tuple[str, str]:
    """(hash of the whole file, hash of the page body).

    Captured pages carry a small header — URL, TITLE, FETCHED_UTC, ERROR —
    before the page text. The manifest hashes the BODY, not that header, so
    hashing the file naively reports every capture as tampered with. Both are
    returned; a capture is intact if either matches.
    """
    raw = path.read_bytes()
    whole = hashlib.sha256(raw).hexdigest()
    idx = raw.find(b"\n\n")
    # The header is four short labelled lines; only strip it when it looks like one.
    if 0 <= idx < 600 and raw.startswith(b"URL:"):
        body = hashlib.sha256(raw[idx + 2:]).hexdigest()
    else:
        body = whole
    return whole, body


# --------------------------------------------------------------------------
# case discovery
# --------------------------------------------------------------------------

def resolve_case(name: str | None, newest: bool) -> Path:
    if newest:
        cases = [p for p in CASES.iterdir() if p.is_dir() and (p / "reports").is_dir()]
        if not cases:
            raise SystemExit("no case directories with a reports/ folder")
        return max(cases, key=lambda p: p.stat().st_mtime)
    if not name:
        raise SystemExit("give a case id, or --newest")
    if not CASE_RE.match(name):
        raise SystemExit(f"unusable case id: {name!r}")
    path = CASES / name
    if not path.is_dir():
        raise SystemExit(f"no such case: {path}")
    return path


# --------------------------------------------------------------------------
# checks
# --------------------------------------------------------------------------

def check_report(case: Path) -> dict:
    reports = sorted((case / "reports").glob("*.md"))
    out = {"name": "report", "critical": True, "ok": False, "detail": {}, "warnings": []}
    if not reports:
        out["reasons"] = ["no Markdown report in reports/"]
        return out

    report = reports[-1]
    text = report.read_text(encoding="utf-8", errors="replace")
    words = len(text.split())

    missing_sections = [label for label, pat in REQUIRED_SECTIONS
                        if not re.search(pat, text, re.I)]
    tbd = TBD_RE.findall(text)
    out["detail"] = {
        "file": report.name,
        "lines": text.count("\n") + 1,
        "words": words,
        "missing_sections": missing_sections,
        "tbd_hits": len(tbd),
    }
    if missing_sections:
        out["warnings"].append(f"report is missing sections: {', '.join(missing_sections)}")
    if tbd:
        out["warnings"].append(f"report contains {len(tbd)} placeholder marker(s): {set(tbd)}")
    if words < 150:
        out["warnings"].append(f"report is short ({words} words)")

    # critical: there is a report, and it is not a stub
    out["ok"] = words >= 150 and not tbd
    out["reasons"] = [] if out["ok"] else ["report is a stub or carries placeholders"]
    return out


def check_coverage(case: Path, report_text: str) -> dict:
    """Every requirement the brief states must be visible in the report."""
    out = {"name": "coverage", "critical": True, "ok": False, "detail": {}, "warnings": []}
    briefs = sorted((case / "collection").glob("*brief*.md"))
    if not briefs:
        out["detail"] = {"note": "no tasking brief found; coverage not assessable"}
        out["ok"] = True                      # not a failure: nothing to cover
        out["warnings"].append("no tasking brief — coverage could not be checked")
        return out

    brief = briefs[-1].read_text(encoding="utf-8", errors="replace")
    required = sorted(set(RQ_RE.findall(brief)))
    present = set(RQ_RE.findall(report_text))
    missing = [r for r in required if r not in present]

    out["detail"] = {
        "brief": briefs[-1].name,
        "required": required,
        "covered": sorted(present & set(required)),
        "missing": missing,
        "coverage_pct": round(100 * (len(required) - len(missing)) / len(required), 1)
        if required else 100.0,
    }
    out["ok"] = not missing
    if missing:
        out["reasons"] = [f"requirements absent from the report: {', '.join(missing)}"]
    return out


def load_evidence(case: Path) -> tuple[dict, dict]:
    """(manifest url->entry, url->captured text). Either may be empty."""
    ev = case / "evidence"
    manifest: dict = {}
    mfile = ev / "manifest.json"
    if mfile.is_file():
        try:
            manifest = json.loads(mfile.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            manifest = {}

    pages: dict[str, str] = {}
    pdir = ev / "pages"
    if pdir.is_dir():
        for entry in manifest.items():
            url, meta = entry
            if not isinstance(meta, dict):
                continue
            name = meta.get("file")
            if not name:
                continue
            f = pdir / name
            if f.is_file():
                pages[url] = f.read_text(encoding="utf-8", errors="replace")
    return manifest, pages


DISCIPLINE_BY_ID = (
    (re.compile(r"^WO-F-"), "web-osint"),
    (re.compile(r"^SOC-"), "socmint"),
    (re.compile(r"^DW-"), "darkweb"),
)


def discipline_of(record: dict) -> str | None:
    """Which collector produced this record, from its finding id.

    The id prefix is the only reliable attribution: a records file mixes all
    three disciplines. Without this, one bad citation is blamed on every
    collector at once and the learning step writes the same lesson three times.
    """
    rid = str(record.get("id") or record.get("finding_id") or "")
    for pattern, skill in DISCIPLINE_BY_ID:
        if pattern.match(rid):
            return skill
    explicit = str(record.get("discipline") or "").strip().lower()
    return explicit or None


def load_records(case: Path) -> tuple[list[dict], dict]:
    """The authoritative record set, plus notes about what was skipped.

    A case may hold partial drafts next to the final file (records_part1.json
    beside records_final.json). Scoring both double-counts the same citations
    and inflates every rate, so the final file wins when it is present.
    """
    ev = case / "evidence"
    notes: dict = {"files": [], "skipped": []}

    def read(path: Path) -> list[dict]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError):
            return []
        items = data if isinstance(data, list) else list(data.values())
        return [i for i in items if isinstance(i, dict)
                and ("url" in i or "rel_id" in i)]

    final = ev / "records_final.json"
    if final.is_file():
        records = read(final)
        notes["files"].append(final.name)
        for path in sorted(ev.glob("*.json")):
            if path.name in ("manifest.json", final.name):
                continue
            notes["skipped"].append(path.name)
    else:
        records = []
        for path in sorted(ev.glob("*.json")):
            if path.name == "manifest.json":
                continue
            got = read(path)
            if got:
                records += got
                notes["files"].append(path.name)

    # de-duplicate identical citations, keeping the richest copy
    seen: dict[tuple, dict] = {}
    for rec in records:
        key = (rec.get("id") or rec.get("rel_id") or "",
               rec.get("url") or "", (rec.get("desc") or "")[:60])
        if key in seen:
            if len(rec) > len(seen[key]):
                seen[key] = rec
        else:
            seen[key] = rec
    return list(seen.values()), notes


def check_evidence(case: Path, records: list[dict], manifest: dict,
                   pages: dict) -> dict:
    out = {"name": "evidence", "critical": True, "ok": False, "detail": {}, "warnings": []}
    if not manifest:
        out["detail"] = {"note": "no evidence/manifest.json; capture not verifiable"}
        out["warnings"].append("no evidence manifest — the claim that sources were "
                               "retrieved cannot be verified from disk")
        out["ok"] = True
        return out

    cited = [r for r in records if r.get("url")]
    if not cited:
        out["detail"] = {"note": "no records cite a url"}
        out["ok"] = True
        return out

    no_entry, bad_hash, file_missing, ok_count = [], [], [], 0
    pdir = case / "evidence" / "pages"
    for rec in cited:
        url = rec["url"]
        meta = manifest.get(url)
        if not meta:
            no_entry.append(url)
            continue
        name = meta.get("file")
        f = pdir / name if name else None
        if not f or not f.is_file():
            file_missing.append(url)
            continue
        expected = meta.get("sha256")
        if expected:
            whole, body = capture_hashes(f)
            if expected not in (whole, body):
                bad_hash.append(url)
                continue
        ok_count += 1

    by_discipline: dict[str, int] = {}
    for rec in cited:
        url = rec["url"]
        meta = manifest.get(url)
        bad = (not meta) or (meta.get("file") and
                             not (pdir / meta["file"]).is_file())
        if meta and not bad:
            f = pdir / meta.get("file", "")
            expected = meta.get("sha256")
            if expected and expected not in capture_hashes(f):
                bad = True
        if bad:
            d = discipline_of(rec) or "unknown"
            by_discipline[d] = by_discipline.get(d, 0) + 1

    total = len(cited)
    out["detail"] = {
        "cited": total,
        "verified": ok_count,
        "failures_by_discipline": by_discipline,
        "no_manifest_entry": len(no_entry),
        "hash_mismatch": len(bad_hash),
        "capture_missing": len(file_missing),
        "integrity_pct": round(100 * ok_count / total, 1) if total else 100.0,
        "examples": {"no_manifest_entry": no_entry[:3], "hash_mismatch": bad_hash[:3],
                     "capture_missing": file_missing[:3]},
    }
    # critical: nothing cited may be uncaptured or tampered with
    out["ok"] = not (no_entry or bad_hash or file_missing)
    reasons = []
    if no_entry:
        reasons.append(f"{len(no_entry)} cited URL(s) have no captured evidence")
    if bad_hash:
        reasons.append(f"{len(bad_hash)} capture(s) no longer match their manifest hash")
    if file_missing:
        reasons.append(f"{len(file_missing)} manifest entr(ies) point at a missing file")
    if reasons:
        out["reasons"] = reasons
    return out


def check_quotes(records: list[dict], pages: dict) -> dict:
    out = {"name": "quotes", "critical": False, "ok": True, "detail": {}, "warnings": []}
    checked = strict = normalized = unverifiable = 0
    failures: list[dict] = []

    for rec in records:
        exc = (rec.get("exc") or "").strip()
        url = rec.get("url")
        if not exc or not url:
            continue
        page = pages.get(url)
        if page is None:
            unverifiable += 1
            continue
        checked += 1
        if exc in page:
            strict += 1
            normalized += 1
            continue
        if normalise(exc) and normalise(exc) in normalise(page):
            normalized += 1
            continue
        failures.append({
            "id": rec.get("id") or rec.get("rel_id") or "?",
            "url": url,
            "excerpt": exc[:90],
        })

    by_discipline: dict[str, int] = {}
    for rec in records:
        exc = (rec.get("exc") or "").strip()
        url = rec.get("url")
        page = pages.get(url) if url else None
        if not exc or page is None:
            continue
        if exc in page or (normalise(exc) and normalise(exc) in normalise(page)):
            continue
        d = discipline_of(rec) or "unknown"
        by_discipline[d] = by_discipline.get(d, 0) + 1

    out["detail"] = {
        "checked": checked,
        "exact_match": strict,
        "failures_by_discipline": by_discipline,
        "normalised_match": normalized,
        "not_found": len(failures),
        "unverifiable_no_capture": unverifiable,
        "match_pct": round(100 * normalized / checked, 1) if checked else 100.0,
        "examples": failures[:5],
    }
    if failures:
        out["ok"] = False
        out["warnings"].append(
            f"{len(failures)} excerpt(s) do not appear in the captured page — "
            "a quote that cannot be found is the signature of a fabricated citation")
    if unverifiable:
        out["warnings"].append(f"{unverifiable} record(s) have no capture to test against")
    return out


def check_failures(records: list[dict], manifest: dict) -> dict:
    """A page that failed to fetch must not carry a corroborated status."""
    out = {"name": "failures", "critical": True, "ok": True, "detail": {}, "warnings": []}
    failed_urls = {u for u, m in manifest.items()
                   if isinstance(m, dict) and m.get("error")}
    if not failed_urls:
        out["detail"] = {"failed_captures": 0}
        return out

    misused = []
    for rec in records:
        url = rec.get("url")
        if url in failed_urls:
            status = (rec.get("status") or rec.get("verification_status") or "").lower()
            if status in {"corroborated", "single-source", "supported"}:
                misused.append({"id": rec.get("id"), "url": url, "status": status})

    out["detail"] = {
        "failed_captures": len(failed_urls),
        "records_supported_by_failed_capture": len(misused),
        "examples": misused[:3],
    }
    if misused:
        out["ok"] = False
        out["reasons"] = [
            f"{len(misused)} record(s) rest on a capture that failed to fetch"]
    return out


def check_ownership(case: Path) -> dict:
    """Each artefact type only where its owner may write it."""
    out = {"name": "ownership", "critical": True, "ok": True,
           "detail": {}, "warnings": []}
    violations = []

    # REL- edges belong to Link Analysis -> analysis/, never collection/
    for path in (case / "collection").glob("*.md"):
        if re.search(r"\bREL-\d{3,}\b", path.read_text(encoding="utf-8", errors="replace")):
            violations.append(f"REL- id in collection/{path.name} (Link Analysis owns edges)")

    # finding ids belong to the collectors, not the report
    reports = sorted((case / "reports").glob("*.md"))
    if reports:
        text = reports[-1].read_text(encoding="utf-8", errors="replace")
        if re.search(r"\bWO-F-\d{3,}\b", text) and not (case / "collection").exists():
            violations.append("report cites collection ids but collection/ is missing")

    out["detail"] = {"violations": violations}
    if violations:
        out["ok"] = False
        out["reasons"] = violations
    return out


def check_disciplines(case: Path) -> dict:
    """The six outputs the method requires, plus the lead's own record."""
    out = {"name": "disciplines", "critical": False, "ok": True,
           "detail": {}, "warnings": []}

    def any_file(folder: Path, *needles: str) -> bool:
        if not folder.is_dir():
            return False
        for f in folder.glob("*.md"):
            name = f.name.lower()
            if any(n in name for n in needles):
                return True
        return False

    coll, anal = case / "collection", case / "analysis"
    present = {
        "collection-web": "web" in "".join(p.name.lower() for p in coll.glob("*.md")),
        "collection-socmint": "socmint" in "".join(p.name.lower() for p in coll.glob("*.md")),
        "collection-darkweb": "darkweb" in "".join(p.name.lower() for p in coll.glob("*.md")),
        "verification": any_file(anal, "verification"),
        "link-analysis": any_file(anal, "link"),
        "report": bool(list((case / "reports").glob("*.md"))),
    }
    missing = [k for k, v in present.items() if not v]
    out["detail"] = {"present": present, "missing": missing}
    if missing:
        out["warnings"].append(f"specialist outputs absent: {', '.join(missing)}")
    return out


def check_schema(records: list[dict]) -> dict:
    out = {"name": "schema", "critical": False, "ok": True,
           "detail": {}, "warnings": []}
    problems: list[str] = []
    for rec in records:
        rid = rec.get("id") or rec.get("rel_id") or "?"
        if "url" in rec or "finding_id" in rec:
            for field in ("url",):
                if not rec.get(field):
                    problems.append(f"{rid}: missing {field}")
        cls = rec.get("assertion_class") or rec.get("cls")
        if cls and cls not in ASSERTION_CLASSES:
            problems.append(f"{rid}: assertion_class {cls!r} not in {sorted(ASSERTION_CLASSES)}")
        status = rec.get("verification_status") or rec.get("status")
        if status and status.lower() not in VERIFICATION_STATUS:
            problems.append(f"{rid}: status {status!r} not in {sorted(VERIFICATION_STATUS)}")
        conf = rec.get("confidence") or rec.get("conf")
        if conf and conf not in CONFIDENCE:
            problems.append(f"{rid}: confidence {conf!r} not in {sorted(CONFIDENCE)}")

    out["detail"] = {"records": len(records), "problems": len(problems),
                     "examples": problems[:6]}
    if problems:
        out["warnings"].append(f"{len(problems)} schema issue(s): {problems[0]}")
    return out


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Score a case from its artefacts alone.")
    parser.add_argument("case", nargs="?", help="case id, e.g. MY-CYBERATTACK-2026")
    parser.add_argument("--newest", action="store_true", help="score the most recent case")
    parser.add_argument("--json", action="store_true", help="machine-readable scorecard")
    parser.add_argument("--write", action="store_true",
                        help="also write the scorecard into the case directory")
    args = parser.parse_args(argv)

    case = resolve_case(args.case, args.newest)
    report_text = ""
    reports = sorted((case / "reports").glob("*.md"))
    if reports:
        report_text = reports[-1].read_text(encoding="utf-8", errors="replace")

    manifest, pages = load_evidence(case)
    records, record_notes = load_records(case)

    checks = [
        check_report(case),
        check_coverage(case, report_text),
        check_evidence(case, records, manifest, pages),
        check_quotes(records, pages),
        check_failures(records, manifest),
        check_ownership(case),
        check_disciplines(case),
        check_schema(records),
    ]

    critical_fail = [c["name"] for c in checks if c["critical"] and not c["ok"]]
    warnings = [w for c in checks for w in c["warnings"]]

    scorecard = {
        "case": case.name,
        "scored_utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "records": len(records),
        "record_sources": record_notes,
        "captures": len(pages),
        "critical_failures": critical_fail,
        "verdict": "pass" if not critical_fail else "fail",
        "checks": {c["name"]: {"ok": c["ok"], "critical": c["critical"],
                               "detail": c.get("detail", {}),
                               "reasons": c.get("reasons", [])} for c in checks},
        "warnings": warnings,
    }

    if args.write:
        out = case / "analysis" / "scorecard.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(scorecard, indent=2) + "\n", encoding="utf-8")

    if args.json:
        print(json.dumps(scorecard, indent=2))
        return 0 if not critical_fail else 1

    print(f"case      : {case.name}")
    print(f"records   : {len(records)}   captures: {len(pages)}")
    print(f"scored    : {scorecard['scored_utc']}")
    print()
    print(f"{'check':<14}{'result':<10}detail")
    print("-" * 74)
    for c in checks:
        detail = c.get("detail", {})
        summary = ""
        if c["name"] == "report":
            summary = f"{detail.get('words', 0)} words, {detail.get('lines', 0)} lines"
        elif c["name"] == "coverage":
            summary = f"{detail.get('coverage_pct', 0)}% of requirements"
        elif c["name"] == "evidence":
            summary = f"{detail.get('verified', 0)}/{detail.get('cited', 0)} URLs hash-verified"
        elif c["name"] == "quotes":
            summary = f"{detail.get('match_pct', 0)}% excerpts found in capture"
        elif c["name"] == "failures":
            summary = f"{detail.get('records_supported_by_failed_capture', 0)} misuse(s)"
        elif c["name"] == "ownership":
            summary = f"{len(detail.get('violations', []))} violation(s)"
        elif c["name"] == "disciplines":
            summary = f"missing: {', '.join(detail.get('missing', [])) or 'none'}"
        elif c["name"] == "schema":
            summary = f"{detail.get('problems', 0)} issue(s)"
        flag = "PASS" if c["ok"] else ("FAIL" if c["critical"] else "WARN")
        print(f"{c['name']:<14}{flag:<10}{summary}")

    if warnings:
        print("\nwarnings")
        for w in warnings:
            print(f"  - {w}")

    print()
    print(f"verdict: {scorecard['verdict'].upper()}"
          + (f"  ({', '.join(critical_fail)} failed)" if critical_fail else ""))
    return 0 if not critical_fail else 1


if __name__ == "__main__":
    raise SystemExit(main())
