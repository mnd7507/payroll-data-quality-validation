"""Unit tests: one scenario per check, each on a tiny fixture that is clean
except for the single defect under test."""
import unittest

from tests.helpers import *   # noqa: F401,F403
from tests.helpers import (P1, P2, Config, base_master, base_p1, base_p2, base_rules,
                           hourly, keys, run_case, salary)


class CleanBaseline(unittest.TestCase):
    def test_clean_fixture_has_zero_findings(self):
        self.assertEqual(run_case().findings, [])


class Completeness(unittest.TestCase):
    def test_blank_hourly_rate(self):
        p1 = base_p1(); p1[0]["hourly_rate"] = ""
        self.assertEqual(keys(run_case(p1=p1)), [("A1", "COMPLETE-PAYVALUE")])

    def test_blank_salary_for_salaried(self):
        p2 = base_p2(); p2[1]["salary_per_period"] = ""
        self.assertEqual(keys(run_case(p2=p2)), [("B1", "COMPLETE-PAYVALUE")])

    def test_blank_jurisdiction(self):
        m = base_master(); m[2]["jurisdiction"] = ""
        self.assertEqual(keys(run_case(master=m)), [("C1", "COMPLETE-JURISDICTION")])

    def test_hourly_fields_not_required_for_salaried(self):
        # salaried rows legitimately have blank hours and rate: must stay clean
        self.assertEqual(run_case().findings, [])


class ReferenceIntegrity(unittest.TestCase):
    def test_duplicate_row_flagged_once(self):
        p1 = base_p1() + [dict(base_p1()[0])]
        self.assertEqual(keys(run_case(p1=p1)), [("A1", "UNIQ-DUPROW")])

    def test_duplicate_group_of_three_is_one_finding_listing_all_rows(self):
        a = base_p1()[0]
        p1 = base_p1() + [dict(a), dict(a)]
        res = run_case(p1=p1)
        self.assertEqual(keys(res), [("A1", "UNIQ-DUPROW")])
        self.assertEqual(res.findings[0].source_row, "2; 5; 6")
        self.assertIn("3 payroll rows", res.findings[0].explanation)

    def test_orphan_payroll_row(self):
        p1 = base_p1() + [hourly("ZZ9", P1)]
        self.assertEqual(keys(run_case(p1=p1)), [("ZZ9", "REF-NOMASTER")])

    def test_duplicate_master_id(self):
        m = base_master() + [dict(base_master()[0])]
        self.assertEqual(keys(run_case(master=m)), [("A1", "UNIQ-DUPMASTER")])


class Validity(unittest.TestCase):
    def test_end_before_start_gives_single_finding(self):
        p2 = base_p2(); p2[0]["period_start"], p2[0]["period_end"] = P2[1], P2[0]
        # no cascade into frequency / comprehensiveness
        self.assertEqual(keys(run_case(p2=p2)), [("A1", "VALID-DATEORDER")])

    def test_negative_hours_gives_single_finding(self):
        p1 = base_p1(); p1[0]["regular_hours"] = -12.5   # gross no longer matches, must not cascade
        self.assertEqual(keys(run_case(p1=p1)), [("A1", "VALID-NEGHOURS")])

    def test_nonnumeric_gross_gives_single_finding(self):
        p1 = base_p1(); p1[2]["gross_pay"] = "N/A"
        self.assertEqual(keys(run_case(p1=p1)), [("C1", "VALID-NONNUMERIC")])

    def test_bad_date_format(self):
        p1 = base_p1(); p1[1]["period_start"] = "10/01/2026"
        self.assertIn(("B1", "VALID-DATEFORMAT"), keys(run_case(p1=p1)))

    def test_bad_status_value(self):
        m = base_master(); m[0]["employment_status"] = "Retired"
        self.assertEqual(keys(run_case(master=m)), [("A1", "VALID-ENUM")])


class Consistency(unittest.TestCase):
    def test_gross_mismatch(self):
        p1 = base_p1(); p1[0]["gross_pay"] = 1610.0   # expected 1600.00
        p1[0]["net_pay"] = round(1610.0 - p1[0]["deductions"], 2)
        res = run_case(p1=p1)
        self.assertEqual(keys(res), [("A1", "CONSIST-GROSSPAY")])
        self.assertEqual(res.findings[0].expected_value_or_condition, "1600.00")

    def test_difference_within_tolerance_not_flagged(self):
        p1 = base_p1(); p1[0]["gross_pay"] = 1600.01
        p1[0]["net_pay"] = round(1600.01 - p1[0]["deductions"], 2)
        self.assertEqual(run_case(p1=p1).findings, [])

    def test_tolerance_is_configurable(self):
        p1 = base_p1(); p1[0]["gross_pay"] = 1600.50
        p1[0]["net_pay"] = round(1600.50 - p1[0]["deductions"], 2)
        self.assertEqual(keys(run_case(p1=p1)), [("A1", "CONSIST-GROSSPAY")])
        self.assertEqual(run_case(p1=p1, config=Config(rounding_tolerance=1.0)).findings, [])

    def test_net_pay_mismatch(self):
        p2 = base_p2(); p2[1]["net_pay"] = 1.0
        self.assertEqual(keys(run_case(p2=p2)), [("B1", "CONSIST-NETPAY")])

    def test_overtime_uses_multiplier(self):
        p1 = base_p1(); p1[0] = hourly("A1", P1, hours=80, rate=20.0, ot=5)
        p2 = base_p2(); p2[0] = hourly("A1", P2, hours=80, rate=20.0, ot=5)
        self.assertEqual(run_case(p1=p1, p2=p2).findings, [])

    def test_terminated_employee_paid_in_latest_period(self):
        m = base_master(); m[2]["employment_status"] = "Terminated"
        res = run_case(master=m)
        self.assertEqual(keys(res), [("C1", "CONSIST-TERMINATED-PAID")])
        self.assertEqual(res.findings[0].severity, "review")   # a final payment can be legitimate

    def test_terminated_employee_without_latest_row_is_clean(self):
        m = base_master(); m[2]["employment_status"] = "Terminated"
        p2 = base_p2()[:2]
        self.assertEqual(run_case(master=m, p2=p2).findings, [])


class PeriodComparison(unittest.TestCase):
    def test_large_increase_is_review_not_error(self):
        p2 = base_p2(); p2[1] = salary("B1", P2, 4050.0)   # +35%
        res = run_case(p2=p2)
        self.assertEqual(keys(res), [("B1", "PERIOD-MATERIALCHANGE")])
        self.assertEqual(res.findings[0].severity, "review")

    def test_large_decrease_flagged(self):
        p2 = base_p2(); p2[1] = salary("B1", P2, 2000.0)   # -33%
        self.assertEqual(keys(run_case(p2=p2)), [("B1", "PERIOD-MATERIALCHANGE")])

    def test_change_below_threshold_not_flagged(self):
        p2 = base_p2(); p2[1] = salary("B1", P2, 3450.0)   # +15%
        self.assertEqual(run_case(p2=p2).findings, [])

    def test_threshold_is_configurable(self):
        p2 = base_p2(); p2[1] = salary("B1", P2, 3450.0)
        res = run_case(p2=p2, config=Config(period_change_threshold=0.10))
        self.assertEqual(keys(res), [("B1", "PERIOD-MATERIALCHANGE")])

    def test_exactly_at_threshold_not_flagged(self):
        p2 = base_p2(); p2[1] = salary("B1", P2, 3600.0)   # exactly +20%
        self.assertEqual(run_case(p2=p2).findings, [])


class RuleApplicability(unittest.TestCase):
    def test_period_crossing_effective_date_requires_review(self):
        p2 = base_p2(); p2[0] = hourly("A1", ("2026-10-16", "2026-11-05"), rate=15.5)
        p1 = base_p1(); p1[0] = hourly("A1", P1, rate=15.5)
        res = run_case(p1=p1, p2=p2)
        self.assertEqual(keys(res), [("A1", "RULE-AVALON-MINWAGE")])
        self.assertEqual(res.findings[0].severity, "review")

    def test_rate_meeting_new_wage_across_effective_date_is_clean(self):
        p1 = base_p1(); p1[0] = hourly("A1", P1, rate=16.0)
        p2 = base_p2(); p2[0] = hourly("A1", ("2026-10-16", "2026-11-05"), rate=16.0)
        self.assertEqual(run_case(p1=p1, p2=p2).findings, [])

    def test_future_rule_not_applied_to_earlier_period(self):
        # $15.50 clears the in-force $15.00 wage; the $16.00 rule starts Nov 1
        p1 = base_p1(); p1[0] = hourly("A1", P1, rate=15.5)
        p2 = base_p2(); p2[0] = hourly("A1", P2, rate=15.5)
        self.assertEqual(run_case(p1=p1, p2=p2).findings, [])

    def test_below_rule_in_force_is_error(self):
        p1 = base_p1(); p1[0] = hourly("A1", P1, rate=14.0)
        p2 = base_p2(); p2[0] = hourly("A1", P2, rate=14.0)
        res = run_case(p1=p1, p2=p2)
        self.assertEqual(set(keys(res)), {("A1", "RULE-AVALON-MINWAGE")})
        self.assertTrue(all(f.severity == "error" for f in res.findings))

    def test_rule_with_blank_effective_date(self):
        r = base_rules() + [{"rule_id": "RULE-X-SURCHARGE", "jurisdiction": "Brightholm",
                             "category": "payroll_surcharge", "effective_from": "",
                             "threshold_value": 2.5, "unit": "percent", "source_reference": "x"}]
        res = run_case(rules=r)
        self.assertEqual(keys(res), [("", "RULE-X-SURCHARGE")])
        self.assertEqual(res.findings[0].severity, "review")


class Comprehensiveness(unittest.TestCase):
    def test_active_employee_missing_from_period(self):
        p2 = base_p2()[:2]
        res = run_case(p2=p2)
        self.assertEqual(keys(res), [("C1", "COMPREHENSIVE-MISSINGPERIOD")])
        self.assertEqual((res.findings[0].period_start, res.findings[0].period_end), P2)

    def test_on_leave_employee_without_row_is_clean(self):
        m = base_master(); m[2]["employment_status"] = "On Leave"
        self.assertEqual(run_case(master=m, p2=base_p2()[:2]).findings, [])


class Frequency(unittest.TestCase):
    def test_gap_between_periods(self):
        p2 = base_p2(); p2[1]["period_start"] = "2026-10-18"
        res = run_case(p2=p2)
        self.assertEqual(keys(res), [("B1", "FREQ-GAP")])
        self.assertEqual(res.findings[0].severity, "review")

    def test_overlap_between_periods(self):
        p2 = base_p2(); p2[1]["period_start"] = "2026-10-14"
        res = run_case(p2=p2)
        self.assertEqual(keys(res), [("B1", "FREQ-OVERLAP")])
        self.assertEqual(res.findings[0].severity, "error")

    def test_consecutive_periods_are_clean(self):
        self.assertEqual(run_case().findings, [])


class Structure(unittest.TestCase):
    def test_missing_required_column_stops_run(self):
        cols = [c for c in ["employee_id", "jurisdiction", "employment_status", "currency"]]
        m = [{k: v for k, v in r.items() if k in cols} for r in base_master()]
        res = run_case(master=m, master_cols=cols)
        self.assertEqual(res.manifest["status"], "stopped_structure_errors")
        self.assertEqual({f.rule_id for f in res.findings}, {"STRUCT-MISSINGCOLUMN"})
        self.assertEqual(res.manifest["checks_run"], [])

    def test_missing_file_reported(self):
        from payroll_validator.engine import run_validation
        res = run_validation("/nonexistent/employee_master.csv", [], "/nonexistent/r.csv")
        self.assertIn("STRUCT-FILEMISSING", {f.rule_id for f in res.findings})


if __name__ == "__main__":
    unittest.main()
