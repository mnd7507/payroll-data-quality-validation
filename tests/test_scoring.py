import unittest

import tests.helpers  # noqa: F401  (sets sys.path)
from payroll_validator import scoring as sc


def F(i, emp, rule, sev="error", dim="Completeness"):
    return {"finding_id": i, "employee_id": emp, "rule_id": rule, "severity": sev, "dimension": dim}


def T(i, emp, rule, cls="rule violation", dim="Completeness", scope="in_scope"):
    return {"issue_id": i, "employee_id": emp, "rule_id": rule, "expected_classification": cls,
            "dimension": dim, "scope": scope, "description": ""}


class Scoring(unittest.TestCase):
    def test_perfect_match(self):
        s = sc.score([F("f1", "E1", "R1"), F("f2", "", "RC", "review")],
                     [T("x1", "E1", "R1"), T("x2", "", "RC", "review alert")], [], ["E1"])
        self.assertEqual((s["overall"]["precision"], s["overall"]["recall"]), (1.0, 1.0))
        self.assertEqual(s["by_classification"]["review alert"]["recall"], 1.0)

    def test_false_positive_and_miss(self):
        s = sc.score([F("f1", "E1", "R1"), F("f2", "E2", "R9")],
                     [T("x1", "E1", "R1"), T("x2", "E3", "R2")], [], ["E1", "E2", "E3"])
        o = s["overall"]
        self.assertEqual((o["true_positives"], o["false_positives"], o["missed"]), (1, 1, 1))
        self.assertEqual((o["precision"], o["recall"]), (0.5, 0.5))
        self.assertEqual([m["issue_id"] for m in s["missed"]], ["x2"])

    def test_matching_needs_both_employee_and_rule(self):
        s = sc.score([F("f1", "E1", "R2")], [T("x1", "E1", "R1")], [], ["E1"])
        self.assertEqual(s["overall"]["true_positives"], 0)

    def test_repeat_finding_for_one_fault_counts_as_false_positive(self):
        s = sc.score([F("f1", "E1", "R1"), F("f2", "E1", "R1")], [T("x1", "E1", "R1")], [], ["E1"])
        self.assertEqual(s["overall"]["true_positives"], 1)
        self.assertEqual(s["overall"]["false_positives"], 1)
        self.assertEqual([o["outcome"] for o in s["outcomes"]], ["TP", "DUPLICATE"])

    def test_classes_scored_separately_and_wrong_class_is_detected_but_not_correct(self):
        findings = [F("f1", "E1", "R1", "error"), F("f2", "E2", "R2", "error")]
        faults = [T("x1", "E1", "R1", "rule violation"), T("x2", "E2", "R2", "review alert")]
        s = sc.score(findings, faults, [], ["E1", "E2"])
        self.assertEqual(s["overall"]["recall"], 1.0)                       # both detected
        rv = s["by_classification"]["rule violation"]
        self.assertEqual((rv["true_positives"], rv["findings"], rv["detected_but_wrong_class"]), (1, 2, 1))
        self.assertEqual(s["by_classification"]["review alert"]["true_positives"], 0)

    def test_scope_split(self):
        s = sc.score([F("f1", "E1", "R1")],
                     [T("x1", "E1", "R1"), T("x2", "E2", "OUT", scope="out_of_scope")], [], ["E1", "E2"])
        self.assertEqual(s["in_scope_faults"]["recall"], 1.0)
        self.assertEqual(s["out_of_scope_faults"]["recall"], 0.0)

    def test_clean_records_and_controls(self):
        controls = [{"control_id": "C1", "employee_id": "E3", "kind": "unusual_valid", "description": ""},
                    {"control_id": "C2", "employee_id": "E4", "kind": "borderline_valid", "description": ""}]
        findings = [F("f1", "E3", "PERIOD-MATERIALCHANGE", "review"), F("f2", "E4", "CONSIST-GROSSPAY"),
                    F("f3", "E5", "COMPLETE-PAYVALUE")]
        s = sc.score(findings, [T("x1", "E1", "R1")], controls, ["E1", "E2", "E3", "E4", "E5"])
        self.assertEqual(s["controls_by_kind"]["borderline_valid"]["flagged"], 1)
        self.assertEqual(s["controls_by_kind"]["unusual_valid"]["flag_rate"], 1.0)
        self.assertEqual(s["clean_records"], {"records": 2, "flagged": 1, "false_alarm_rate": 0.5})
        # E3's alert is accepted by design in the lenient review-alert precision
        self.assertEqual(s["review_alert_precision_lenient"]["precision"], 1.0)

    def test_empty_inputs_do_not_divide_by_zero(self):
        s = sc.score([], [], [], [])
        self.assertIsNone(s["overall"]["precision"])
        self.assertIsNone(s["overall"]["recall"])


if __name__ == "__main__":
    unittest.main()
