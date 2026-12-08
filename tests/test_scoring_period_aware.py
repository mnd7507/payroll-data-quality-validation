"""Period-aware matching (added after sponsor review): a finding matches a fault only in the same pay period."""
import unittest

from tests.helpers import run_case  # noqa: F401  (sets sys.path)
from payroll_validator import scoring

P1 = ("2026-10-01", "2026-10-15")
P2 = ("2026-10-16", "2026-10-31")


def fault(i, emp, rule, period=("", ""), cls="rule violation", scope="in_scope", dim="Accuracy"):
    return {"issue_id": i, "employee_id": emp, "rule_id": rule, "period_start": period[0], "period_end": period[1],
            "dimension": dim, "expected_classification": cls, "scope": scope}


def finding(i, emp, rule, period=("", ""), sev="error", dim="Accuracy"):
    return {"finding_id": i, "employee_id": emp, "rule_id": rule, "period_start": period[0], "period_end": period[1],
            "severity": sev, "dimension": dim}


def outcomes(findings, faults, **kw):
    out, missed = scoring.match_findings(findings, faults, **kw)
    return [o["outcome"] for o in out], [m["issue_id"] for m in missed]


class PeriodAwareMatching(unittest.TestCase):
    def test_original_matching_can_credit_a_finding_to_a_fault_in_another_period(self):
        faults = [fault("X1", "E1", "CONSIST-GROSSPAY", P1)]
        fnds = [finding("F1", "E1", "CONSIST-GROSSPAY", P2)]
        self.assertEqual(outcomes(fnds, faults), (["TP"], []))                      # the flaw
        self.assertEqual(outcomes(fnds, faults, period_aware=True), (["FP"], ["X1"]))  # fixed

    def test_same_period_matches_in_both_modes(self):
        faults = [fault("X1", "E1", "CONSIST-GROSSPAY", P1)]
        fnds = [finding("F1", "E1", "CONSIST-GROSSPAY", P1)]
        for pa in (False, True):
            self.assertEqual(outcomes(fnds, faults, period_aware=pa), (["TP"], []))

    def test_fault_in_one_period_and_findings_in_two(self):
        faults = [fault("X1", "E1", "RULE-AVALON-MINWAGE", P1)]
        fnds = [finding("F1", "E1", "RULE-AVALON-MINWAGE", P1), finding("F2", "E1", "RULE-AVALON-MINWAGE", P2)]
        self.assertEqual(outcomes(fnds, faults, period_aware=True), (["TP", "FP"], []))

    def test_fault_keyed_in_both_periods_matches_each_finding_once(self):
        faults = [fault("X1", "E1", "RULE-AVALON-MINWAGE", P1), fault("P1", "E1", "RULE-AVALON-MINWAGE", P2)]
        fnds = [finding("F1", "E1", "RULE-AVALON-MINWAGE", P1), finding("F2", "E1", "RULE-AVALON-MINWAGE", P2)]
        self.assertEqual(outcomes(fnds, faults, period_aware=True), (["TP", "TP"], []))

    def test_second_finding_for_the_same_fault_is_still_a_false_positive(self):
        faults = [fault("X1", "E1", "CONSIST-GROSSPAY", P1)]
        fnds = [finding("F1", "E1", "CONSIST-GROSSPAY", P1), finding("F2", "E1", "CONSIST-GROSSPAY", P1)]
        self.assertEqual(outcomes(fnds, faults, period_aware=True)[0], ["TP", "DUPLICATE"])

    def test_dates_are_normalised(self):
        faults = [fault("X1", "E1", "VALID-DATEFORMAT", ("2026-10-16", "2026-10-31"))]
        fnds = [finding("F1", "E1", "VALID-DATEFORMAT", ("10/16/2026", "2026-10-31"))]
        self.assertEqual(outcomes(fnds, faults, period_aware=True), (["TP"], []))

    def test_unparseable_dates_are_compared_as_written(self):
        faults = [fault("X1", "E1", "COMPLETE-PERIOD", ("2026-10-16", ""))]
        self.assertEqual(outcomes([finding("F1", "E1", "COMPLETE-PERIOD", ("2026-10-16", ""))], faults, period_aware=True)[0], ["TP"])
        self.assertEqual(outcomes([finding("F1", "E1", "COMPLETE-PERIOD", ("2026-10-16", "x"))], faults, period_aware=True)[0], ["FP"])

    def test_master_and_catalog_faults_have_a_blank_period(self):
        faults = [fault("X1", "E1", "COMPLETE-JURISDICTION"), fault("X2", "", "RULE-X-SURCHARGE", dim="Effective date applicability")]
        fnds = [finding("F1", "E1", "COMPLETE-JURISDICTION"), finding("F2", "", "RULE-X-SURCHARGE")]
        self.assertEqual(outcomes(fnds, faults, period_aware=True), (["TP", "TP"], []))
        # a payroll-period finding is not a master fault
        self.assertEqual(outcomes([finding("F1", "E1", "COMPLETE-JURISDICTION", P1)], faults[:1], period_aware=True)[0], ["FP"])

    def test_blank_employee_id_payroll_faults_match_on_rule_and_period(self):
        faults = [fault("N1", "", "COMPLETE-PAYROLLID", P1, dim="Completeness")]
        self.assertEqual(outcomes([finding("F1", "", "COMPLETE-PAYROLLID", P1)], faults, period_aware=True), (["TP"], []))
        self.assertEqual(outcomes([finding("F1", "", "COMPLETE-PAYROLLID", P2)], faults, period_aware=True), (["FP"], ["N1"]))

    def test_score_reports_the_matching_mode(self):
        s = scoring.score([], [], [], [], period_aware=True)
        self.assertEqual(s["matching"], "period-aware")
        self.assertEqual(scoring.score([], [], [], [])["matching"], "original")

    def test_period_aware_score_penalises_the_cross_period_credit(self):
        faults = [fault("X1", "E1", "CONSIST-GROSSPAY", P1)]
        fnds = [finding("F1", "E1", "CONSIST-GROSSPAY", P2)]
        orig = scoring.score(fnds, faults, [], ["E1"])["overall"]
        strict = scoring.score(fnds, faults, [], ["E1"], period_aware=True)["overall"]
        self.assertEqual((orig["true_positives"], strict["true_positives"]), (1, 0))


if __name__ == "__main__":
    unittest.main()
