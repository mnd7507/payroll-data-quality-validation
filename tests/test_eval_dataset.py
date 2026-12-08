"""Checks that the evaluation set is a trustworthy yardstick: clean rows are really valid,
the answer key is consistent, and the files have not been edited since they were built."""
import csv
import hashlib
import json
import os
import unittest

from tests.review_helpers import ROOT

SET = os.path.join(ROOT, "evaluation", "eval_set_v1")


def rows(p):
    with open(p, newline="") as f:
        return list(csv.DictReader(f))


class EvalDataset(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.load(open(os.path.join(SET, "dataset_manifest.json")))
        cls.key = rows(os.path.join(SET, "answer_key.csv"))
        cls.controls = rows(os.path.join(SET, "controls.csv"))
        inp = os.path.join(SET, "inputs")
        cls.master = rows(os.path.join(inp, "employee_master.csv"))
        cls.pay = rows(os.path.join(inp, "payroll_2026-10-01_to_2026-10-15.csv")) + \
            rows(os.path.join(inp, "payroll_2026-10-16_to_2026-10-31.csv"))

    def test_files_unchanged_since_build(self):
        for rel, h in self.manifest["sha256"].items():
            with open(os.path.join(SET, rel), "rb") as f:
                self.assertEqual(hashlib.sha256(f.read()).hexdigest(), h, rel)

    def test_counts_match_manifest(self):
        self.assertEqual(len(self.key), self.manifest["faults"])
        self.assertEqual(len(self.controls), self.manifest["controls"])
        self.assertEqual(sum(k["scope"] == "in_scope" for k in self.key), self.manifest["faults_in_scope"])
        self.assertEqual(len({k["issue_id"] for k in self.key}), len(self.key))

    def test_all_seven_dimensions_have_faults(self):
        dims = {k["dimension"] for k in self.key}
        for d in ("Completeness", "Consistency", "Reference integrity", "Accuracy",
                  "Effective date applicability", "Comprehensiveness", "Frequency"):
            self.assertIn(d, dims)

    def test_no_overlap_with_demo_dataset_ids(self):
        demo = rows(os.path.join(ROOT, "data", "synthetic", "employee_master.csv"))
        self.assertFalse({r["employee_id"] for r in demo} & {r["employee_id"] for r in self.master})

    def test_untouched_rows_satisfy_the_documented_formulas(self):
        """Rows of employees with no fault and no borderline control must be exactly right,
        otherwise the engine would be blamed for flagging a bad yardstick."""
        touched = {k["employee_id"].lower() for k in self.key} | {c["employee_id"].lower() for c in self.controls}
        checked = 0
        for r in self.pay:
            if r["employee_id"].lower() in touched:
                continue
            if r["hourly_rate"]:
                gross = round(float(r["regular_hours"]) * float(r["hourly_rate"]) +
                              float(r["overtime_hours"]) * float(r["hourly_rate"]) * 1.5, 2)
            else:
                gross = float(r["salary_per_period"])
            self.assertAlmostEqual(float(r["gross_pay"]), gross, places=2, msg=r["employee_id"])
            self.assertAlmostEqual(float(r["net_pay"]), float(r["gross_pay"]) - float(r["deductions"]), delta=0.011)
            checked += 1
        self.assertGreater(checked, 150)


if __name__ == "__main__":
    unittest.main()
