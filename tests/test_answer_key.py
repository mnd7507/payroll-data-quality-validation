"""Objective 2 acceptance test: the engine run on the real synthetic dataset
must catch every seeded issue in the answer key and raise no false flags."""
import csv
import glob
import os
import unittest

from tests.helpers import Config, run_case  # noqa: F401  (sets sys.path)
from payroll_validator.engine import run_validation

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(ROOT, "data", "synthetic")           # engine inputs only
KEY = os.path.join(ROOT, "evaluation", "answer_key.csv")  # kept apart from the engine inputs


def load_key():
    with open(KEY, newline="") as f:
        return list(csv.DictReader(f))


class AnswerKey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.res = run_validation(os.path.join(DATA, "employee_master.csv"),
                                 sorted(glob.glob(os.path.join(DATA, "payroll_*.csv"))),
                                 os.path.join(DATA, "rule_catalog.csv"), Config())
        cls.key = load_key()

    def finding_keys(self):
        return {(f.employee_id, f.rule_id) for f in self.res.findings}

    def test_run_completed(self):
        self.assertEqual(self.res.manifest["status"], "completed")

    def test_every_seeded_issue_is_caught(self):
        missed = [k["issue_id"] for k in self.key
                  if (k["employee_id"], k["rule_id"]) not in self.finding_keys()]
        self.assertEqual(missed, [], f"seeded issues not caught: {missed}")

    def test_no_false_flags_on_clean_records(self):
        expected = {(k["employee_id"], k["rule_id"]) for k in self.key}
        extra = sorted(self.finding_keys() - expected)
        self.assertEqual(extra, [], f"findings not in answer key: {extra}")

    def test_one_finding_per_seeded_issue(self):
        self.assertEqual(len(self.res.findings), len(self.key))

    def test_period_matches_answer_key(self):
        got = {(f.employee_id, f.rule_id): (f.period_start, f.period_end) for f in self.res.findings}
        for k in self.key:
            self.assertEqual(got[(k["employee_id"], k["rule_id"])],
                             (k["period_start"], k["period_end"]), k["issue_id"])

    def test_severity_matches_expected_classification(self):
        sev = {(f.employee_id, f.rule_id): f.severity for f in self.res.findings}
        for k in self.key:
            want = "error" if k["expected_classification"].startswith("error") else "review"
            self.assertEqual(sev[(k["employee_id"], k["rule_id"])], want, k["issue_id"])

    def test_all_seven_dimensions_covered(self):
        dims = {f.dimension for f in self.res.findings}
        for d in ["Completeness", "Consistency", "Reference integrity", "Accuracy",
                  "Effective date applicability", "Comprehensiveness", "Frequency"]:
            self.assertIn(d, dims)

    def test_answer_key_is_not_an_engine_input(self):
        self.assertFalse(os.path.exists(os.path.join(DATA, "answer_key.csv")))
        used = {i["file"] for i in self.res.manifest["inputs"]}
        self.assertNotIn("answer_key.csv", used)

    def test_terminated_payment_is_a_review_alert(self):
        sev = {f.rule_id: f.severity for f in self.res.findings}
        self.assertEqual(sev["CONSIST-TERMINATED-PAID"], "review")

    def test_duplicate_group_is_one_finding_listing_the_rows(self):
        dup = [f for f in self.res.findings if f.rule_id == "UNIQ-DUPROW"]
        self.assertEqual(len(dup), 1)
        self.assertEqual(len(dup[0].source_row.split(";")), 2)

    def test_clean_controls_not_flagged(self):
        flagged = {f.employee_id for f in self.res.findings}
        self.assertNotIn("EMP0014", flagged)   # On Leave, no period 2 row


if __name__ == "__main__":
    unittest.main()
