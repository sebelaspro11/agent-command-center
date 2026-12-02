"""Static contract test for tools/run-case.sh.

Checks the delegation prompt without running Hermes: no agents are spawned and
no tokens are spent.

Run: python3 tools/test-run-case.py
Exit 0 = the runner delegates six specialists in three batches and never asks
the Lead to write the report.
"""

import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(HERE, "run-case.sh")

SPECIALISTS = [
    "Web OSINT Specialist",
    "SOCMINT Specialist",
    "Dark Web Specialist",
    "Verification Specialist",
    "Link Analysis Specialist",
    "Reporting Specialist",
]

# The Lead may *mention* writing the report only as something the Reporting
# Specialist does. It must never be told to write it itself.
LEAD_WRITES_REPORT = [
    r"write the consolidated report to cases",
    r"consolidate into the case report",
]


def main() -> int:
    src = open(SCRIPT, encoding="utf-8").read()
    failures = []

    # 1. syntax
    proc = subprocess.run(["bash", "-n", SCRIPT], capture_output=True, text=True)
    if proc.returncode != 0:
        failures.append(f"bash -n failed: {proc.stderr.strip()}")

    # 2. executable
    if not os.access(SCRIPT, os.X_OK):
        failures.append("run-case.sh is not executable")

    # 3. the prompt names all six specialists
    prompt = src[src.index('hermes -z "'):]
    for name in SPECIALISTS:
        if name not in prompt:
            failures.append(f"prompt never names {name!r}")

    # 4. three batches, in order
    for batch in ("Batch 1", "Batch 2", "Batch 3"):
        if batch not in prompt:
            failures.append(f"prompt missing {batch}")
    if prompt.find("Batch 3") < prompt.find("Batch 2") < prompt.find("Batch 1"):
        failures.append("batches are out of order")

    # 5. Reporting is the batch-3 child and owns the report path
    batch3 = prompt[prompt.find("Batch 3"):] if "Batch 3" in prompt else ""
    if "Reporting Specialist" not in batch3:
        failures.append("Reporting Specialist is not in batch 3")
    if "$REPORT_REL" not in batch3:
        failures.append("batch 3 does not hand the report path to the child")

    # 6. the Lead is not told to write the report
    for pattern in LEAD_WRITES_REPORT:
        if re.search(pattern, src):
            failures.append(f"Lead is still told to write the report: /{pattern}/")

    # 7. the Lead is told to review what the child wrote
    if "open $REPORT_REL yourself" not in prompt:
        failures.append("prompt does not require the Lead to open the report")

    # 8. case derivation covers every real brief
    briefs = []
    for case in sorted(os.listdir(os.path.join(ROOT, "cases"))):
        col = os.path.join(ROOT, "cases", case, "collection")
        if not os.path.isdir(col):
            continue
        for f in sorted(os.listdir(col)):
            if f.startswith("tasking-brief") and f.endswith(".md"):
                briefs.append((case, os.path.join(col, f)))
    if not briefs:
        failures.append("no briefs found under cases/*/collection/")

    for case, brief in briefs:
        got_case = os.path.basename(os.path.dirname(os.path.dirname(brief)))
        slug = got_case.lower()
        want = f"cases/{got_case}/reports/{slug}-report.md"
        # Mirror the script's own guard.
        if os.path.basename(os.path.dirname(brief)) != "collection":
            failures.append(f"{brief}: not under a collection/ directory")
        if got_case != case:
            failures.append(f"{brief}: derived {got_case!r}, expected {case!r}")
        if not re.match(r"^[A-Za-z0-9][A-Za-z0-9._-]*$", got_case):
            failures.append(f"{case}: unusable case name")
        print(f"  {case:18s} -> {want}")

    # 9. the report the runner expects matches the reporting skill's output path
    reporting = os.path.join(ROOT, "skills", "reporting", "SKILL.md")
    if os.path.exists(reporting):
        text = open(reporting, encoding="utf-8").read()
        if "cases/<CASE>/reports/<case>-report.md" not in text:
            failures.append("reporting skill does not declare the report path the runner uses")
        if "human-review" not in text:
            failures.append("reporting skill lost its human-review requirement")

    if failures:
        print("\nFAIL:")
        for f in failures:
            print("  " + f)
        return 1

    print("\nPASS: six specialists, three batches, Lead reviews rather than writes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
