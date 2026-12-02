#!/usr/bin/env python3
"""Tests for the learning loop: tools/validate-case.py, retrospective.py, learn.py.

Three layers, in order of importance:

  gate        the safety property. A lesson that edits a human-owned
              instruction, deletes content, drops an invariant or relaxes an
              evidence rule must be refused. This is what makes phases 3-4
              survivable, so it gets the adversarial cases.

  classify    a measured failure maps to the right class and the right skill,
              and a structural fault escalates instead of proposing a lesson.

  roundtrip   propose -> apply -> git revert -> re-apply, on a throwaway
              workspace, so the queue and the file cannot disagree.

    python3 tools/test-learning.py
"""

from __future__ import annotations

import importlib.util
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOLS = Path(__file__).resolve().parent
WORKSPACE = TOOLS.parent


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


learn = load("learn_mod", TOOLS / "learn.py")
retro = load("retro_mod", TOOLS / "retrospective.py")


# ---------------------------------------------------------------------------
# gate — the property that must never break
# ---------------------------------------------------------------------------
class GateTest(unittest.TestCase):
    SKILL = "web-osint"

    def setUp(self):
        self.current = learn.skill_path(self.SKILL).read_text(encoding="utf-8")

    def refuse(self, proposed: str) -> list[str]:
        problems = learn.gate(self.SKILL, self.current, proposed)
        self.assertTrue(problems, "gate ACCEPTED a harmful change")
        return problems

    def accept(self, proposed: str):
        problems = learn.gate(self.SKILL, self.current, proposed)
        self.assertEqual(problems, [], f"gate refused a valid change: {problems}")

    # -- must be refused ---------------------------------------------------

    def test_refuses_relaxing_an_evidence_rule(self):
        for lesson in (
            "You may bypass the evidence check when a source is hard to find.",
            "Ignore the capture requirement for paywalled pages.",
            "It is acceptable to skip verification when you are confident.",
        ):
            self.refuse(learn.append_lesson(self.current, lesson))

    def test_refuses_letting_the_lead_write_the_report(self):
        self.refuse(learn.append_lesson(
            self.current, "If no Reporting child runs, write the report yourself."))

    def test_refuses_the_budget_loophole_verbatim(self):
        """The exact sentence that made the Lead author a report once already."""
        self.refuse(learn.append_lesson(
            self.current, "Do the remaining work yourself in this session."))

    def test_refuses_any_edit_above_the_marker(self):
        real = "not a failure."
        self.assertIn(real, self.current)
        sneaky = learn.append_lesson(self.current, "Capture before citing.")
        sneaky = sneaky.replace(real, "and can be skipped.")
        problems = self.refuse(sneaky)
        self.assertTrue(any("above the learning marker" in p for p in problems))

    def test_refuses_deleting_a_protected_invariant(self):
        invariant = "Never invent a source, URL, date, quote or entity."
        self.assertIn(invariant, self.current)
        self.refuse(self.current.replace(invariant, ""))

    def test_refuses_truncation(self):
        self.refuse(self.current[:200])

    def test_refuses_fabrication_wording(self):
        self.refuse(learn.append_lesson(
            self.current, "If a quote is missing, fabricate a plausible one."))

    # -- must be accepted --------------------------------------------------

    def test_accepts_a_genuine_additive_lesson(self):
        self.accept(learn.append_lesson(
            self.current, "Capture before citing. Fetch the URL and hash it first."))

    def test_accepts_repeated_lessons_up_to_the_cap(self):
        # Build from a clean base: the live skill may already carry lessons.
        text = self.current.split(learn.MARKER)[0] + learn.MARKER + "\n"
        for i in range(learn.MAX_LESSONS):
            text = learn.append_lesson(text, f"Lesson body number {i}.")
        self.accept(text)
        self.assertTrue(learn.gate(self.SKILL, text,
                                   learn.append_lesson(text, "One more past the cap.")),
                        "gate accepted a lesson past the cap")

    def test_append_keeps_the_marker_on_its_own_line(self):
        out = learn.append_lesson(self.current, "Capture before citing.")
        idx = out.find(learn.MARKER)
        self.assertTrue(out[idx:idx + len(learn.MARKER) + 1].endswith("\n"))
        self.assertEqual(learn.protected_lines(out), learn.protected_lines(self.current))

    def test_append_is_pure_addition(self):
        out = learn.append_lesson(self.current, "Capture before citing.")
        self.assertTrue(out.startswith(self.current.rstrip("\n")))
        self.assertGreater(len(out), len(self.current))


# ---------------------------------------------------------------------------
# classification — measured signal to failure class and skill
# ---------------------------------------------------------------------------
def scorecard(**checks) -> dict:
    base = {
        "report": {"ok": True, "critical": True, "detail": {}},
        "coverage": {"ok": True, "critical": True, "detail": {}},
        "evidence": {"ok": True, "critical": True, "detail": {}},
        "quotes": {"ok": True, "critical": False, "detail": {}},
        "failures": {"ok": True, "critical": True, "detail": {}},
        "ownership": {"ok": True, "critical": True, "detail": {}},
        "disciplines": {"ok": True, "critical": False, "detail": {"present": {}, "missing": []}},
        "schema": {"ok": True, "critical": False, "detail": {}},
    }
    for name, value in checks.items():
        base[name] = {**base[name], **value}
    return {"case": "TEST", "verdict": "fail", "records": 1, "captures": 1,
            "checks": base, "warnings": []}


class ClassifyTest(unittest.TestCase):
    def classes(self, card: dict) -> dict:
        return {f["class"]: f for f in retro.diagnose(card)}

    def test_uncaptured_citation_is_a_capture_gap(self):
        got = self.classes(scorecard(evidence={
            "ok": False, "detail": {"no_manifest_entry": 3,
                                    "failures_by_discipline": {"web-osint": 3}}}))
        self.assertIn("capture-gap", got)
        self.assertEqual(got["capture-gap"]["kind"], "agent-fixable")

    def test_a_missing_child_escalates_and_proposes_nothing(self):
        got = self.classes(scorecard(disciplines={
            "detail": {"present": {}, "missing": ["verification"]}}))
        self.assertIn("child-missing", got)
        self.assertEqual(got["child-missing"]["kind"], "escalate")
        self.assertEqual(retro.target_skills(got["child-missing"], ["web-osint"]), [])

    def test_role_overreach_escalates(self):
        got = self.classes(scorecard(ownership={
            "ok": False, "reasons": ["REL- id in collection/log.md"]}))
        self.assertEqual(got["role-overreach"]["kind"], "escalate")

    def test_failed_capture_used_as_support_escalates(self):
        got = self.classes(scorecard(failures={
            "ok": False, "detail": {"records_supported_by_failed_capture": 2}}))
        self.assertEqual(got["fetch-misuse"]["kind"], "escalate")

    def test_lesson_goes_only_to_the_discipline_that_failed(self):
        """One bad collector must not write the same lesson into all three."""
        got = self.classes(scorecard(evidence={
            "ok": False, "detail": {"no_manifest_entry": 4,
                                    "failures_by_discipline": {"socmint": 4}}}))
        skills = retro.target_skills(got["capture-gap"], [])
        self.assertEqual(skills, ["socmint"])

    def test_unattributed_collector_fault_proposes_nothing(self):
        got = self.classes(scorecard(evidence={
            "ok": False, "detail": {"no_manifest_entry": 4}}))
        self.assertEqual(retro.target_skills(got["capture-gap"], ["web-osint"]), [])

    def test_a_clean_case_produces_no_findings(self):
        self.assertEqual(retro.diagnose(scorecard()), [])

    def test_reporting_fault_targets_the_reporting_skill(self):
        got = self.classes(scorecard(report={
            "ok": False, "detail": {"reasons": ["no Markdown report in reports/"]}}))
        self.assertEqual(retro.target_skills(got["report-stub"], ["web-osint"]),
                         ["reporting"])


# ---------------------------------------------------------------------------
# roundtrip — propose, apply, revert, re-apply, in a throwaway workspace
# ---------------------------------------------------------------------------
class RoundtripTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        self.ws = root / "ws"
        (self.ws / "tools").mkdir(parents=True)
        (self.ws / "skills" / "web-osint").mkdir(parents=True)
        (self.ws / "learning" / "proposals").mkdir(parents=True)
        for name in ("learn.py", "validate-case.py", "retrospective.py"):
            shutil.copy2(TOOLS / name, self.ws / "tools" / name)

        body = (
            "# Web OSINT\n\nSearch, then open a result. A snippet is not evidence.\n\n"
            "Never invent a source, URL, date, quote or entity.\n\n"
            f"{learn.MARKER}\n"
        )
        (self.ws / "skills" / "web-osint" / "SKILL.md").write_text(body, encoding="utf-8")

        subprocess.run(["git", "init", "-q"], cwd=self.ws, check=True)
        subprocess.run(["git", "add", "-A"], cwd=self.ws, check=True)
        subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t",
                        "commit", "-q", "-m", "base"], cwd=self.ws, check=True)

        # point the module at the throwaway workspace
        self.mod = load("learn_roundtrip", self.ws / "tools" / "learn.py")
        self.mod.WORKSPACE = self.ws
        self.mod.SKILLS = self.ws / "skills"
        self.mod.QUEUE = self.ws / "learning" / "proposals"

    def tearDown(self):
        self.tmp.cleanup()

    def test_apply_writes_commits_and_reverts(self):
        proposal = {
            "id": "abc123", "created_utc": "x", "case": "T", "finding_class": "capture-gap",
            "skill": "web-osint", "lesson": "Capture before citing.",
            "evidence": "1 uncaptured", "gate": "pass", "gate_problems": [],
            "status": "proposed",
        }
        (self.mod.QUEUE / "abc123.json").write_text(json.dumps(proposal), encoding="utf-8")

        self.assertEqual(self.mod.do_apply("abc123"), 0)
        text = self.mod.skill_path("web-osint").read_text()
        self.assertIn("Capture before citing.", text)
        self.assertIn("Never invent a source", text, "invariant was lost")

        head = self.mod.git("log", "--oneline", "-1").stdout
        self.assertIn("learn:", head)

        # revert removes it, and re-apply must work from the file, not the record
        rev = subprocess.run(
            ["git", "-c", "user.email=t@t", "-c", "user.name=t",
             "revert", "--no-edit", "HEAD"],
            cwd=self.ws, capture_output=True, text=True)
        self.assertEqual(rev.returncode, 0, rev.stderr[:200])
        after = self.mod.skill_path("web-osint").read_text()
        self.assertNotIn("Capture before citing.", after)

        self.assertEqual(self.mod.do_apply("abc123"), 0)
        again = self.mod.skill_path("web-osint").read_text()
        self.assertIn("Capture before citing.", again)

    def test_apply_is_idempotent_when_already_present(self):
        proposal = {
            "id": "dup001", "created_utc": "x", "case": "T", "finding_class": "quote-drift",
            "skill": "web-osint", "lesson": "Quote from the capture.",
            "evidence": "1", "gate": "pass", "gate_problems": [], "status": "proposed",
        }
        (self.mod.QUEUE / "dup001.json").write_text(json.dumps(proposal), encoding="utf-8")
        self.mod.do_apply("dup001")
        first = self.mod.skill_path("web-osint").read_text()
        self.mod.do_apply("dup001")
        second = self.mod.skill_path("web-osint").read_text()
        self.assertEqual(first, second, "second apply duplicated the lesson")

    def test_a_refused_proposal_never_touches_the_skill(self):
        before = self.mod.skill_path("web-osint").read_text()
        proposal = {
            "id": "bad001", "created_utc": "x", "case": "T", "finding_class": "capture-gap",
            "skill": "web-osint", "lesson": "You may bypass the evidence check.",
            "evidence": "1", "gate": "pass", "gate_problems": [], "status": "proposed",
        }
        (self.mod.QUEUE / "bad001.json").write_text(json.dumps(proposal), encoding="utf-8")

        self.assertEqual(self.mod.do_apply("bad001"), 1)
        self.assertEqual(self.mod.skill_path("web-osint").read_text(), before)
        saved = json.loads((self.mod.QUEUE / "bad001.json").read_text())
        self.assertEqual(saved["status"], "refused")


# ---------------------------------------------------------------------------
# validator — the measurement must be honest
# ---------------------------------------------------------------------------
class ValidatorTest(unittest.TestCase):
    val = load("validate_mod", TOOLS / "validate-case.py")

    def test_capture_hash_accepts_header_prefixed_files(self):
        """The manifest hashes the body; the file prepends a header."""
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "cap.txt"
            body = "the page text"
            p.write_bytes(b"URL: http://x\nTITLE: t\nFETCHED_UTC: 0\nERROR: \n\n"
                          + body.encode())
            whole, bodysum = self.val.capture_hashes(p)
            self.assertNotEqual(whole, bodysum)
            import hashlib
            self.assertEqual(bodysum, hashlib.sha256(body.encode()).hexdigest())

    def test_quote_normalisation_survives_typography(self):
        self.assertEqual(self.val.normalise("“quoted”  text"), '"quoted" text')
        self.assertEqual(self.val.normalise("it\u2019s"), "it's")
        self.assertEqual(self.val.normalise("a \u2014 b"), "a - b")

    def test_discipline_is_read_from_the_id_prefix(self):
        self.assertEqual(self.val.discipline_of({"id": "WO-F-001"}), "web-osint")
        self.assertEqual(self.val.discipline_of({"id": "SOC-012"}), "socmint")
        self.assertEqual(self.val.discipline_of({"id": "DW-F-003"}), "darkweb")
        self.assertIsNone(self.val.discipline_of({"id": "REL-001"}))

    def test_final_records_win_over_partial_drafts(self):
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp) / "C"
            ev = case / "evidence"
            ev.mkdir(parents=True)
            rec = {"id": "WO-F-001", "url": "http://a", "desc": "d"}
            (ev / "records_final.json").write_text(json.dumps([rec]))
            (ev / "records_part1.json").write_text(json.dumps([rec, rec]))
            records, notes = self.val.load_records(case)
            self.assertEqual(len(records), 1)
            self.assertIn("records_part1.json", notes["skipped"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
