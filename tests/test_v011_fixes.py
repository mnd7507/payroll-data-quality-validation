"""Engine v0.1.1: the three sponsor-review fixes (December 2026).

1. A payroll row with a blank employee ID is reported (COMPLETE-PAYROLLID).
2. (scoring) matching includes the pay period: see test_scoring.py.
3. The rounding tolerance is compared with exact decimals, with tests below, at and above the tolerance.
"""
import unittest
from decimal import Decimal

from tests.helpers import run_case, hourly, salary, base_p1, base_p2, P1, P2
from payroll_validator import __version__
from payroll_validator.config import Config
from payroll_validator.loader import parse_decimal


def rule(res, rule_id):
    return [f for f in res.findings if f.rule_id == rule_id]


def a1_row(period, gross, net=None, ded="352.00"):
    """A1 is hourly: 80 h x 20.00 = 1600.00 expected gross; deductions 352.00 => expected net 1248.00."""
    r = hourly("A1", period)
    r["gross_pay"] = gross
    r["deductions"] = ded
    r["net_pay"] = net if net is not None else "1248.00"
    return r


class Version(unittest.TestCase):
    def test_live_engine_is_the_updated_version(self):
        self.assertEqual(__version__, "0.1.1")


class BlankPayrollEmployeeId(unittest.TestCase):
    def blank(self, period, **kw):
        r = hourly("", period, **kw)
        return r

    def test_blank_id_row_is_reported_once_with_its_location(self):
        p1 = base_p1() + [self.blank(P1)]
        res = run_case(p1=p1)
        found = rule(res, "COMPLETE-PAYROLLID")
        self.assertEqual(len(found), 1)
        f = found[0]
        self.assertEqual((f.severity, f.category, f.field, f.observed_value), ("error", "completeness", "employee_id", "<blank>"))
        self.assertEqual(f.employee_id, "")
        self.assertEqual((f.period_start, f.period_end), P1)
        self.assertEqual(f.source_file, "payroll_2026-10-01_to_2026-10-15.csv")
        self.assertEqual(f.source_row, "5")                     # header + 3 base rows + this row = line 5
        self.assertEqual(sorted(x.rule_id for x in res.findings if not x.employee_id), ["COMPLETE-PAYROLLID"])

    def test_whitespace_only_id_counts_as_blank(self):
        res = run_case(p1=base_p1() + [self.blank(P1)][:0] + [dict(hourly("", P1), employee_id="   ")])
        self.assertEqual(len(rule(res, "COMPLETE-PAYROLLID")), 1)

    def test_blank_id_in_the_second_period(self):
        res = run_case(p2=base_p2() + [self.blank(P2)])
        found = rule(res, "COMPLETE-PAYROLLID")
        self.assertEqual([(f.period_start, f.source_file) for f in found], [(P2[0], "payroll_2026-10-16_to_2026-10-31.csv")])

    def test_two_blank_id_rows_in_one_period_get_one_finding_each_and_no_duplicate_finding(self):
        res = run_case(p1=base_p1() + [self.blank(P1), self.blank(P1)])
        self.assertEqual(len(rule(res, "COMPLETE-PAYROLLID")), 2)
        self.assertEqual(rule(res, "UNIQ-DUPROW"), [])
        self.assertEqual(rule(res, "REF-NOMASTER"), [])

    def test_blank_id_row_does_not_hide_other_problems_on_the_row(self):
        bad = hourly("", P1)
        bad["gross_pay"] = 9999.00
        res = run_case(p1=base_p1() + [bad])
        self.assertEqual(len(rule(res, "COMPLETE-PAYROLLID")), 1)
        self.assertEqual(len(rule(res, "CONSIST-GROSSPAY")), 1)

    def test_rows_with_ids_are_unaffected(self):
        self.assertEqual(run_case().findings, [])
        dup = run_case(p1=base_p1() + [hourly("A1", P1)])
        self.assertEqual(len(rule(dup, "UNIQ-DUPROW")), 1)
        self.assertEqual(rule(dup, "COMPLETE-PAYROLLID"), [])
        orphan = run_case(p1=base_p1() + [hourly("ZZ9", P1)])
        self.assertEqual(len(rule(orphan, "REF-NOMASTER")), 1)

    def test_blank_id_in_the_master_is_still_reported_as_before(self):
        master = [dict(m) for m in __import__("tests.helpers", fromlist=["base_master"]).base_master()]
        master.append({"employee_id": "", "jurisdiction": "Avalon", "employment_status": "Active",
                       "pay_basis": "hourly", "currency": "USD"})
        res = run_case(master=master)
        self.assertEqual(len(rule(res, "COMPLETE-MASTERFIELD")), 1)
        self.assertEqual(rule(res, "COMPLETE-PAYROLLID"), [])


class ToleranceBoundary(unittest.TestCase):
    """Rounding tolerance is 0.01. A difference of exactly 0.01 is accepted; anything above it is flagged."""

    def gross_findings(self, gross):
        res = run_case(p1=[a1_row(P1, gross, net=str(Decimal(gross) - Decimal("352.00")))] + base_p1()[1:])
        return rule(res, "CONSIST-GROSSPAY")

    def net_findings(self, net):
        res = run_case(p1=[a1_row(P1, "1600.00", net=net)] + base_p1()[1:])
        return rule(res, "CONSIST-NETPAY")

    # ---- gross pay: expected 1600.00 ------------------------------------------------------------
    def test_gross_below_tolerance_is_accepted(self):
        for g in ("1600.00", "1600.005", "1600.009", "1599.991"):
            self.assertEqual(self.gross_findings(g), [], g)

    def test_gross_exactly_at_tolerance_is_accepted_in_both_directions(self):
        for g in ("1600.01", "1599.99"):
            self.assertEqual(self.gross_findings(g), [], g)

    def test_gross_above_tolerance_is_flagged_in_both_directions(self):
        for g in ("1600.011", "1600.02", "1599.989", "1599.98"):
            self.assertEqual(len(self.gross_findings(g)), 1, g)

    def test_flagged_message_shows_the_real_difference(self):
        f = self.gross_findings("1600.011")[0]
        self.assertIn("Difference 0.011 exceeds tolerance 0.01", f.explanation)
        self.assertEqual((f.observed_value, f.expected_value_or_condition), ("1600.011", "1600.00"))
        f2 = self.gross_findings("1600.02")[0]
        self.assertIn("Difference 0.02 exceeds", f2.explanation)
        self.assertEqual(f2.observed_value, "1600.02")

    def test_the_row_that_floating_point_got_wrong_in_v0_1_0(self):
        """EMP1015 in the evaluation set: gross is exactly 0.01 above the formula. Float arithmetic gave
        0.010000000000218, which is above 0.01, so v0.1.0 flagged it. Exact decimals accept it."""
        row = {"employee_id": "C1", "period_start": P1[0], "period_end": P1[1], "regular_hours": "77.99",
               "overtime_hours": "3.5", "hourly_rate": "32.0", "salary_per_period": "", "gross_pay": "2663.69",
               "deductions": "586.01", "net_pay": "2077.68"}
        self.assertGreater(abs(2663.69 - round(77.99 * 32.0 + 3.5 * 32.0 * 1.5, 2)), 0.01)     # the float trap
        res = run_case(p1=base_p1()[:2] + [row])
        self.assertEqual(rule(res, "CONSIST-GROSSPAY"), [])
        row2 = dict(row, gross_pay="2663.70", net_pay="2077.69")                                 # 0.02 above: flagged
        self.assertEqual(len(rule(run_case(p1=base_p1()[:2] + [row2]), "CONSIST-GROSSPAY")), 1)

    # ---- net pay: expected 1600.00 - 352.00 = 1248.00 ---------------------------------------------
    def test_net_below_at_and_above_tolerance(self):
        for n in ("1248.00", "1248.009", "1247.991"):
            self.assertEqual(self.net_findings(n), [], n)
        for n in ("1248.01", "1247.99"):
            self.assertEqual(self.net_findings(n), [], n)
        for n in ("1248.011", "1248.02", "1247.989", "1247.98"):
            self.assertEqual(len(self.net_findings(n)), 1, n)

    # ---- salaried rows and the configurable tolerance ----------------------------------------------
    def test_salaried_rows_use_the_same_boundary(self):
        def b1(gross):
            r = salary("B1", P1)
            r["gross_pay"] = gross
            r["net_pay"] = str(Decimal(gross) - Decimal("750.00"))
            return [base_p1()[0], r, base_p1()[2]]
        self.assertEqual(rule(run_case(p1=b1("3000.01")), "CONSIST-GROSSPAY"), [])
        self.assertEqual(len(rule(run_case(p1=b1("3000.02")), "CONSIST-GROSSPAY")), 1)

    def test_a_different_tolerance_has_the_same_inclusive_boundary(self):
        cfg = Config(rounding_tolerance=0.05)
        ok = run_case(p1=[a1_row(P1, "1600.05", net="1248.05")] + base_p1()[1:], config=cfg)
        self.assertEqual(rule(ok, "CONSIST-GROSSPAY"), [])
        bad = run_case(p1=[a1_row(P1, "1600.051", net="1248.051")] + base_p1()[1:], config=cfg)
        self.assertEqual(len(rule(bad, "CONSIST-GROSSPAY")), 1)

    def test_overtime_pay_is_computed_exactly(self):
        # 77.99 h x 32.00 + 3.5 h x 32.00 x 1.5 = 2495.68 + 168.00 = 2663.68 exactly
        row = {"employee_id": "C1", "period_start": P1[0], "period_end": P1[1], "regular_hours": "77.99",
               "overtime_hours": "3.5", "hourly_rate": "32.0", "salary_per_period": "", "gross_pay": "2663.68",
               "deductions": "586.01", "net_pay": "2077.67"}
        res = run_case(p1=base_p1()[:2] + [row])
        self.assertEqual(rule(res, "CONSIST-GROSSPAY") + rule(res, "CONSIST-NETPAY"), [])

    def test_half_cent_expected_values_round_half_up(self):
        # 33.333 h x 15.00 = 499.995 -> expected 500.00; gross 500.00 and 500.01 are within tolerance, 500.02 is not
        def case(g):
            row = {"employee_id": "C1", "period_start": P1[0], "period_end": P1[1], "regular_hours": "33.333",
                   "overtime_hours": "0", "hourly_rate": "15.00", "salary_per_period": "", "gross_pay": g,
                   "deductions": "100.00", "net_pay": str(Decimal(g) - Decimal("100.00"))}
            return rule(run_case(p1=base_p1()[:2] + [row]), "CONSIST-GROSSPAY")
        self.assertEqual(case("500.00"), [])
        self.assertEqual(case("500.01"), [])
        self.assertEqual(len(case("500.02")), 1)


class ParseDecimal(unittest.TestCase):
    def test_parse_decimal(self):
        self.assertEqual(parse_decimal(" 12.50 "), Decimal("12.50"))
        self.assertEqual(parse_decimal("1e2"), Decimal("1E+2"))
        for bad in ("", "  ", "abc", "nan", "inf", "-Infinity", None):
            self.assertIsNone(parse_decimal(bad), bad)


if __name__ == "__main__":
    unittest.main()
