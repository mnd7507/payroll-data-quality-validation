"""Run ID, manifest and traceability requirements."""
import hashlib
import json
import os
import unittest

from tests.helpers import Config, base_p1, keys, run_case


def sha(path):
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


class RunEvidence(unittest.TestCase):
    def test_run_ids_are_unique(self):
        ids = {run_case().run_id for _ in range(5)}
        self.assertEqual(len(ids), 5)

    def test_every_finding_carries_run_id_rule_and_record(self):
        p1 = base_p1(); p1[0]["regular_hours"] = -1
        res = run_case(p1=p1)
        f = res.findings[0]
        self.assertEqual(f.run_id, res.run_id)
        self.assertTrue(f.finding_id.startswith(res.run_id))
        self.assertTrue(f.rule_id and f.employee_id and f.source_file and f.source_row)
        self.assertEqual(f.source_row, "2")   # first data row = file line 2

    def test_manifest_records_config_inputs_and_timing(self):
        res = run_case(config=Config(rounding_tolerance=0.5, period_change_threshold=0.3),
                       keep_dir=True)
        with open(os.path.join(res.output_dir, "run_manifest.json")) as fh:
            m = json.load(fh)
        self.assertEqual(m["run_id"], res.run_id)
        self.assertEqual(m["config"]["rounding_tolerance"], 0.5)
        self.assertEqual(m["config"]["period_change_threshold"], 0.3)
        self.assertEqual(len(m["inputs"]), 4)
        for inp in m["inputs"]:
            self.assertEqual(len(inp["sha256"]), 64)
        self.assertIn("started_at", m)
        self.assertIn("duration_seconds", m)

    def test_same_inputs_same_findings(self):
        p1 = base_p1(); p1[0]["regular_hours"] = -1
        a, b = run_case(p1=p1), run_case(p1=p1)
        strip = lambda r: [{k: v for k, v in f.as_row().items() if k not in ("run_id", "finding_id")}
                           for f in r.findings]
        self.assertEqual(strip(a), strip(b))

    def test_source_files_are_never_modified(self):
        p1 = base_p1(); p1[0]["regular_hours"] = -1
        res = run_case(p1=p1)
        before = {k: sha(p) for k, p in res.paths.items()}
        from payroll_validator.engine import run_validation
        run_validation(res.paths["m"], [res.paths["p1"], res.paths["p2"]], res.paths["r"])
        self.assertEqual(before, {k: sha(p) for k, p in res.paths.items()})

    def test_findings_csv_written(self):
        res = run_case(keep_dir=True)
        self.assertTrue(os.path.isfile(os.path.join(res.output_dir, "findings.csv")))


if __name__ == "__main__":
    unittest.main()
