"""Guards the Objective 4 results.

* v0.1.0 (archived) must still be frozen and still reproduce the official result exactly.
* The official result files must be byte-identical to what was recorded at archive time.
* v0.1.1 (live) must be frozen, and its rerun on eval_set_v1 (already seen data) must differ from v0.1.0
  only by the one removed one-cent false positive.
"""
import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest

from tests.review_helpers import ROOT
from payroll_validator import scoring

sys.path.insert(0, os.path.join(ROOT, "evaluation"))
import freeze  # noqa: E402

SET = os.path.join(ROOT, "evaluation", "eval_set_v1")
INPUTS = os.path.join(SET, "inputs")


def run_version(version):
    out = tempfile.mkdtemp()
    p = subprocess.run([sys.executable, "-I", os.path.join(ROOT, "evaluation", "run_engine.py"),
                        "--version", version, "--inputs", INPUTS, "--out", out],
                       capture_output=True, text=True, check=True)
    run_id = json.loads(p.stdout.strip().splitlines()[-1])["run_id"]
    return scoring.read_csv(os.path.join(out, run_id, "findings.csv"))


def score(findings, key, **kw):
    faults = scoring.read_csv(os.path.join(ROOT, "evaluation", key))
    controls = scoring.read_csv(os.path.join(SET, "controls.csv"))
    master = sorted({r["employee_id"] for r in scoring.read_csv(os.path.join(INPUTS, "employee_master.csv"))})
    return scoring.score(findings, faults, controls, master, **kw)


def ident(f):
    return (f["employee_id"], f["rule_id"], f["period_start"])


class FrozenVersions(unittest.TestCase):
    def test_v010_is_still_frozen(self):
        self.assertEqual(freeze.verify("0.1.0", quiet=True), [])

    def test_v011_is_frozen(self):
        self.assertEqual(freeze.verify("0.1.1", quiet=True), [])

    def test_official_files_are_untouched(self):
        rec = os.path.join(ROOT, "releases", "v0.1.0", "INTACT_AT_ARCHIVE.sha256")
        for line in open(rec).read().split("\n"):
            if line.strip():
                digest, path = line.split(None, 1)
                with open(os.path.join(ROOT, path.strip()), "rb") as fh:
                    self.assertEqual(hashlib.sha256(fh.read()).hexdigest(), digest, path)


class OfficialV010(unittest.TestCase):
    def test_official_counts_reproduce(self):
        s = score(run_version("0.1.0"), "eval_set_v1/answer_key.csv")
        o = s["overall"]
        self.assertEqual((o["findings"], o["true_positives"], o["false_positives"], o["missed"]), (55, 45, 10, 5))
        self.assertEqual(s["in_scope_faults"]["recall"], 1.0)
        self.assertEqual(s["out_of_scope_faults"]["found"], 0)
        self.assertEqual(s["clean_records"]["flagged"], 0)


class V011Rerun(unittest.TestCase):
    """eval_set_v1 was already seen by the time v0.1.1 was written: this is a rerun, not an independent test."""

    @classmethod
    def setUpClass(cls):
        cls.old = run_version("0.1.0")
        cls.new = run_version("0.1.1")

    def test_only_the_one_cent_false_positive_disappears(self):
        old, new = {ident(f) for f in self.old}, {ident(f) for f in self.new}
        self.assertEqual(old - new, {("EMP1015", "CONSIST-GROSSPAY", "2026-10-01")})
        self.assertEqual(new - old, set())

    def test_period_aware_counts_with_corrected_key(self):
        s = score(self.new, "answer_key_v1.1_corrected.csv", period_aware=True)
        o = s["overall"]
        self.assertEqual((o["findings"], o["true_positives"], o["false_positives"], o["missed"]), (54, 48, 6, 5))
        self.assertEqual(s["in_scope_faults"]["recall"], 1.0)
        self.assertEqual(s["clean_records"]["flagged"], 0)


if __name__ == "__main__":
    unittest.main()
