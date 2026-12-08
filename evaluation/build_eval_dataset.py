"""Build the Objective 4 evaluation dataset (synthetic) and its answer key.

This set is separate from the 15-case demo set in data/synthetic. It is larger, uses different
employee IDs and a different random seed, mixes many clean records with injected faults, and
includes borderline-valid records that a good validator should NOT flag, plus faults the engine
was not designed to catch. The truth is written at injection time; the engine never sees it.

  python3 evaluation/build_eval_dataset.py          (refuses to overwrite an existing set)

Outputs (evaluation/eval_set_v1/):
  inputs/employee_master.csv, payroll_2026-10-01_to_2026-10-15.csv,
         payroll_2026-10-16_to_2026-10-31.csv, rule_catalog.csv
  answer_key.csv       one row per injected fault (what the engine should find)
  controls.csv         valid records built to tempt false alarms (what it should NOT flag)
  dataset_manifest.json  SHA-256 of every file, seed and counts
"""
import csv
import hashlib
from decimal import Decimal, ROUND_HALF_UP
import json
import os
import random
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
OUT = os.path.join(ROOT, "evaluation", "eval_set_v1")
INPUTS = os.path.join(OUT, "inputs")
SEED = 20261130
N_EMPLOYEES = 150

P1 = ("2026-10-01", "2026-10-15")
P2 = ("2026-10-16", "2026-10-31")
F1 = "payroll_2026-10-01_to_2026-10-15.csv"
F2 = "payroll_2026-10-16_to_2026-10-31.csv"
JURS = ["Avalon", "Brightholm", "Cascadia"]
MIN_WAGE = {"Avalon": 15.0, "Cascadia": 14.5}          # in force for both periods (V2 starts 2026-11-01)

MASTER_COLS = ["employee_id", "jurisdiction", "employment_status", "pay_basis", "currency"]
PAY_COLS = ["employee_id", "period_start", "period_end", "regular_hours", "overtime_hours",
            "hourly_rate", "salary_per_period", "gross_pay", "deductions", "net_pay"]
RULE_COLS = ["rule_id", "jurisdiction", "category", "effective_from", "threshold_value", "unit",
             "source_reference"]
KEY_COLS = ["issue_id", "employee_id", "period_start", "period_end", "dimension", "rule_id",
            "field", "observed_value", "expected_condition", "expected_classification", "scope",
            "description"]
CONTROL_COLS = ["control_id", "employee_id", "kind", "description"]

RV, RA = "rule violation", "review alert"          # expected classifications


def money(x):
    return round(x + 1e-9, 2)


def exact_gross(reg, ot, rate):
    d = Decimal
    return d(str(reg)) * d(str(rate)) + d(str(ot)) * d(str(rate)) * d("1.5")


def ambiguous(x):
    """True when the exact gross sits within a hair of a half-cent, where float and decimal rounding can differ."""
    frac = (x * 100) % 1
    return abs(frac - Decimal("0.5")) < Decimal("0.02")


def hourly_row(eid, period, reg, ot, rate):
    # clean rows must be unambiguous to the cent, otherwise a one-cent rounding difference would be
    # blamed on the engine; nudge hours by 0.01 until the exact gross is not near a half-cent
    while ambiguous(exact_gross(reg, ot, rate)):
        reg = round(reg + 0.01, 2)
    gross = float(exact_gross(reg, ot, rate).quantize(Decimal("0.01"), ROUND_HALF_UP))
    ded = money(gross * 0.22)
    return {"employee_id": eid, "period_start": period[0], "period_end": period[1],
            "regular_hours": reg, "overtime_hours": ot, "hourly_rate": rate, "salary_per_period": "",
            "gross_pay": gross, "deductions": ded, "net_pay": money(gross - ded)}


def salary_row(eid, period, amount):
    ded = money(amount * 0.25)
    return {"employee_id": eid, "period_start": period[0], "period_end": period[1],
            "regular_hours": "", "overtime_hours": "", "hourly_rate": "", "salary_per_period": amount,
            "gross_pay": amount, "deductions": ded, "net_pay": money(amount - ded)}


class Builder:
    def __init__(self):
        self.rng = random.Random(SEED)
        self.emps = []            # dicts: spec for each employee
        self.faults = []
        self.controls = []
        self.extra_master = []    # additional master rows (duplicate id)
        self.extra_p1 = []
        self.extra_p2 = []

    # ---- employee specs --------------------------------------------------------------------
    def new(self, jur=None, basis=None, status="Active", role=None):
        rng = self.rng
        jur = jur or rng.choice(JURS)
        basis = basis or rng.choice(["hourly", "hourly", "salary"])
        e = {"jur": jur, "status": status, "basis": basis, "role": role, "p1": True, "p2": True}
        if basis == "hourly":
            lo = MIN_WAGE.get(jur, 15.0) + 0.5
            e["rate"] = round(rng.uniform(lo, 34.0), 2)
            e["reg1"] = round(rng.uniform(70, 84), 2)
            e["reg2"] = round(e["reg1"] * rng.uniform(0.96, 1.04), 2)
            e["ot1"] = rng.choice([0, 0, 0, 2, 3.5, 5])
            e["ot2"] = rng.choice([0, 0, 0, 2, 3.5, 5])
        else:
            e["salary"] = round(rng.uniform(2200, 5200), 2)
        self.emps.append(e)
        return e

    def rows_for(self, e, eid):
        """Valid payroll rows for an employee spec."""
        out = []
        for flag, period, k in ((e["p1"], P1, "1"), (e["p2"], P2, "2")):
            if not flag:
                out.append(None)
            elif e["basis"] == "hourly":
                out.append(hourly_row(eid, period, e["reg" + k], e["ot" + k], e["rate"]))
            else:
                out.append(salary_row(eid, period, e["salary"]))
        return out

    def fault(self, issue_id, eid, period, dimension, rule_id, field, observed, expected, cls, scope, desc):
        self.faults.append({"issue_id": issue_id, "employee_id": eid,
                            "period_start": period[0] if period else "", "period_end": period[1] if period else "",
                            "dimension": dimension, "rule_id": rule_id, "field": field,
                            "observed_value": observed, "expected_condition": expected,
                            "expected_classification": cls, "scope": scope, "description": desc})

    def control(self, eid, kind, desc):
        self.controls.append({"control_id": f"C{len(self.controls) + 1:03d}", "employee_id": eid,
                              "kind": kind, "description": desc})


def build():
    b = Builder()
    rng = b.rng

    # ---- 1. create every employee spec, tagged with the role it plays -----------------------
    roles = []

    def add(role, n=1, **kw):
        for _ in range(n):
            roles.append((role, kw))

    # faults (in scope)
    add("C_juris", 2)
    add("C_status", 1)
    add("C_basis", 1)
    add("C_rate", 1, basis="hourly")
    add("C_salary", 1, basis="salary")
    add("C_period", 1)
    add("U_dup_exact", 1, basis="hourly")
    add("U_dup_conflict", 1, basis="salary")
    add("U_dup_master", 1)
    add("R_case", 1)
    add("V_nonnum_hours", 1, basis="hourly")
    add("V_nonnum_gross", 1, basis="salary")
    add("V_neg_ot", 1, basis="hourly")
    add("V_neg_amount", 1)
    add("V_datefmt", 1)
    add("V_enum", 1)
    add("V_dateorder", 1)
    add("V_minwage_avalon", 1, basis="hourly", jur="Avalon")
    add("V_minwage_cascadia", 1, basis="hourly", jur="Cascadia")
    add("K_gross_hourly_p1", 1, basis="hourly")
    add("K_gross_hourly_p2", 1, basis="hourly")
    add("K_gross_salary", 1, basis="salary")
    add("K_net_p1", 1)
    add("K_net_p2", 1)
    add("K_term_paid", 2, status="Terminated")
    add("K_change_up_hourly", 1, basis="hourly")
    add("K_change_down_hourly", 1, basis="hourly")
    add("K_change_up_salary", 1, basis="salary")
    add("K_change_down_salary", 1, basis="salary")
    add("E_crossing", 1, basis="hourly", jur="Avalon")
    add("M_missing_p2", 3)
    add("F_gap", 2)
    add("F_overlap", 3)
    # faults (out of scope: documented as not covered by the checks)
    add("X_hours", 1, basis="hourly")
    add("X_deductions", 1)
    add("X_outlier_salary", 1, basis="salary")
    add("X_both_pay_fields", 1, basis="hourly")
    add("X_twin", 2, basis="salary")
    # controls: valid records that should NOT be flagged (or flagged only by design)
    add("L_newhire", 3)
    add("L_onleave", 3, status="On Leave")
    add("L_term_final_p1", 2, status="Terminated")
    add("L_term_none", 2, status="Terminated")
    add("B_gross_cent", 1, basis="hourly")
    add("B_net_cent", 1)
    add("B_change_19_up", 1, basis="hourly")
    add("B_change_19_down", 1, basis="salary")
    add("B_minwage_exact_av", 1, basis="hourly", jur="Avalon")
    add("B_minwage_exact_ca", 1, basis="hourly", jur="Cascadia")
    add("B_overtime", 2, basis="hourly")
    add("U_raise", 1, basis="hourly")
    add("U_bonus", 1, basis="salary")
    add("U_leave_hours", 1, basis="hourly")

    for role, kw in roles:
        b.new(role=role, **kw)
    while len(b.emps) < N_EMPLOYEES:
        b.new(role="clean")

    rng.shuffle(b.emps)
    for i, e in enumerate(b.emps):
        e["eid"] = f"EMP{1001 + i}"
    by_role = {}
    for e in b.emps:
        by_role.setdefault(e["role"], []).append(e)
    R = lambda role, i=0: by_role[role][i]            # noqa: E731

    master = {e["eid"]: {"employee_id": e["eid"], "jurisdiction": e["jur"], "employment_status": e["status"],
                         "pay_basis": e["basis"], "currency": "USD"} for e in b.emps}
    p1, p2 = {}, {}

    # role-driven adjustments of the valid specs BEFORE rows are generated --------------------
    for e in by_role.get("L_newhire", []):
        e["p1"] = False
    for e in by_role.get("L_onleave", []):
        e["p1"] = e["p2"] = False
    for e in by_role.get("L_term_final_p1", []):
        e["p2"] = False
    for e in by_role.get("L_term_none", []):
        e["p1"] = e["p2"] = False
    for e in by_role.get("M_missing_p2", []):
        e["p2"] = False
    for e in by_role.get("K_term_paid", []):
        pass                                          # Terminated but paid in both periods (default)
    R("B_minwage_exact_av")["rate"] = 15.0
    R("B_minwage_exact_ca")["rate"] = 14.5
    for e in by_role.get("B_overtime", []):
        e["ot1"], e["ot2"] = 6, 4
    # change roles: set P2 so the change vs P1 is as intended (hourly: rate; salary: amount)
    R("K_change_up_hourly")["reg2"] = round(R("K_change_up_hourly")["reg1"] * 1.38, 2)
    R("K_change_down_hourly")["reg2"] = round(R("K_change_down_hourly")["reg1"] * 0.68, 2)
    for r_ in ("K_change_up_hourly", "K_change_down_hourly", "B_change_19_up"):
        R(r_)["ot1"] = R(r_)["ot2"] = 0
    R("B_change_19_up")["reg2"] = round(R("B_change_19_up")["reg1"] * 1.19, 2)
    R("U_raise")["ot1"] = R("U_raise")["ot2"] = 0
    R("U_leave_hours")["ot1"] = R("U_leave_hours")["ot2"] = 0
    R("U_leave_hours")["reg2"] = round(R("U_leave_hours")["reg1"] * 0.70, 2)

    for e in b.emps:
        r1, r2 = b.rows_for(e, e["eid"])
        if r1: p1[e["eid"]] = r1
        if r2: p2[e["eid"]] = r2

    # salary-based changes need row edits (salary amount differs by period)
    def set_salary(eid, period_rows, amount, which):
        period_rows[eid] = salary_row(eid, P1 if which == 1 else P2, amount)
    sal = R("K_change_up_salary")["salary"]; set_salary(R("K_change_up_salary")["eid"], p2, money(sal * 1.60), 2)
    sal = R("K_change_down_salary")["salary"]; set_salary(R("K_change_down_salary")["eid"], p2, money(sal * 0.55), 2)
    sal = R("B_change_19_down")["salary"]; set_salary(R("B_change_19_down")["eid"], p2, money(sal * 0.81), 2)
    sal = R("U_bonus")["salary"]; set_salary(R("U_bonus")["eid"], p2, money(sal * 1.45), 2)
    # legitimate raise: new rate 25% higher in P2
    e = R("U_raise")
    p2[e["eid"]] = hourly_row(e["eid"], P2, e["reg2"], 0, round(e["rate"] * 1.25, 2))

    # ---- 2. inject faults, recording the truth for each -------------------------------------
    n = [0]

    def nid():
        n[0] += 1
        return f"X{n[0]:03d}"

    def per(row_set, eid):
        return P1 if row_set is p1 else P2

    # Completeness
    for i, e in enumerate(by_role["C_juris"]):
        master[e["eid"]]["jurisdiction"] = ""
        b.fault(nid(), e["eid"], None, "Completeness", "COMPLETE-JURISDICTION", "jurisdiction", "<blank>",
                "non-blank jurisdiction", RV, "in_scope", "Employee master row has no jurisdiction.")
    e = R("C_status"); master[e["eid"]]["employment_status"] = ""
    b.fault(nid(), e["eid"], None, "Completeness", "COMPLETE-MASTERFIELD", "employment_status", "<blank>",
            "non-blank employment_status", RV, "in_scope", "Employee master row has no employment_status.")
    e = R("C_basis"); master[e["eid"]]["pay_basis"] = ""
    b.fault(nid(), e["eid"], None, "Completeness", "COMPLETE-MASTERFIELD", "pay_basis", "<blank>",
            "non-blank pay_basis", RV, "in_scope", "Employee master row has no pay_basis.")
    e = R("C_rate"); p1[e["eid"]]["hourly_rate"] = ""
    b.fault(nid(), e["eid"], P1, "Completeness", "COMPLETE-PAYVALUE", "hourly_rate", "<blank>",
            "non-blank hourly_rate for hourly employee", RV, "in_scope", "Hourly row missing hourly_rate.")
    e = R("C_salary"); p2[e["eid"]]["salary_per_period"] = ""
    b.fault(nid(), e["eid"], P2, "Completeness", "COMPLETE-PAYVALUE", "salary_per_period", "<blank>",
            "non-blank salary_per_period for salary employee", RV, "in_scope", "Salary row missing salary_per_period.")
    e = R("C_period"); p2[e["eid"]]["period_end"] = ""
    b.fault(nid(), e["eid"], (P2[0], ""), "Completeness", "COMPLETE-PERIOD", "period_end", "<blank>",
            "non-blank period_end", RV, "in_scope", "Payroll row has no period_end.")

    # Uniqueness and reference integrity
    e = R("U_dup_exact"); b.extra_p1.append(dict(p1[e["eid"]]))
    b.fault(nid(), e["eid"], P1, "Reference integrity", "UNIQ-DUPROW", "employee_id,period_start,period_end",
            "2 identical rows", "exactly 1 row per employee-period", RV, "in_scope", "Exact duplicate payroll row.")
    e = R("U_dup_conflict"); dup = dict(p2[e["eid"]]); dup["gross_pay"] = money(dup["gross_pay"] + 150)
    dup["net_pay"] = money(dup["gross_pay"] - dup["deductions"]); b.extra_p2.append(dup)
    b.fault(nid(), e["eid"], P2, "Reference integrity", "UNIQ-DUPROW", "employee_id,period_start,period_end",
            "2 rows with different amounts", "exactly 1 row per employee-period", RV, "in_scope",
            "Conflicting duplicate payroll row (different gross).")
    e = R("U_dup_master"); b.extra_master.append(dict(master[e["eid"]], jurisdiction=rng.choice(
        [j for j in JURS if j != e["jur"]])))
    b.fault(nid(), e["eid"], None, "Reference integrity", "UNIQ-DUPMASTER", "employee_id",
            "2 master rows", "exactly 1 master row per employee", RV, "in_scope", "employee_id repeated in master.")
    for i, ghost in enumerate(("EMP9001", "EMP9002")):
        src = rng.choice(list(p1.values()))
        row = dict(src); row["employee_id"] = ghost; b.extra_p1.append(row)
        b.fault(nid(), ghost, P1, "Reference integrity", "REF-NOMASTER", "employee_id", ghost,
                "employee_id present in master", RV, "in_scope", "Payroll row with no master record.")
    e = R("R_case"); wrong = e["eid"].lower()
    p2[e["eid"]]["employee_id"] = wrong
    b.fault(nid(), wrong, P2, "Reference integrity", "REF-NOMASTER", "employee_id", wrong,
            "employee_id present in master", RV, "in_scope", "Payroll employee_id mis-keyed in lower case.")
    b.fault(nid(), e["eid"], P2, "Comprehensiveness", "COMPREHENSIVE-MISSINGPERIOD", "payroll row",
            "no row in period 2 (row was mis-keyed)", "one payroll row per Active employee per period", RA,
            "in_scope", "Linked consequence of the mis-keyed ID: the real ID has no period 2 row.")

    # Validity
    e = R("V_nonnum_hours"); p1[e["eid"]]["regular_hours"] = "forty"
    b.fault(nid(), e["eid"], P1, "Accuracy", "VALID-NONNUMERIC", "regular_hours", "forty", "numeric value", RV,
            "in_scope", "regular_hours is text.")
    e = R("V_nonnum_gross"); p1[e["eid"]]["gross_pay"] = "$" + f"{p1[e['eid']]['gross_pay']:,.2f}"
    b.fault(nid(), e["eid"], P1, "Accuracy", "VALID-NONNUMERIC", "gross_pay", p1[e["eid"]]["gross_pay"],
            "plain numeric value", RV, "in_scope", "gross_pay has a currency symbol and thousands separator.")
    e = R("V_neg_ot"); p1[e["eid"]]["overtime_hours"] = -2
    b.fault(nid(), e["eid"], P1, "Accuracy", "VALID-NEGHOURS", "overtime_hours", "-2", ">= 0", RV, "in_scope",
            "Negative overtime_hours.")
    e = R("V_neg_amount"); p1[e["eid"]]["deductions"] = -abs(p1[e["eid"]]["deductions"])
    b.fault(nid(), e["eid"], P1, "Accuracy", "VALID-NEGAMOUNT", "deductions", str(p1[e["eid"]]["deductions"]),
            ">= 0", RV, "in_scope", "Negative deductions amount.")
    e = R("V_datefmt"); p2[e["eid"]]["period_start"] = "10/16/2026"
    b.fault(nid(), e["eid"], (P2[0], P2[1]), "Accuracy", "VALID-DATEFORMAT", "period_start", "10/16/2026",
            "YYYY-MM-DD", RV, "in_scope", "period_start not in ISO format.")
    e = R("V_enum"); master[e["eid"]]["employment_status"] = "Actve"
    b.fault(nid(), e["eid"], None, "Accuracy", "VALID-ENUM", "employment_status", "Actve",
            "Active / On Leave / Terminated", RV, "in_scope", "employment_status misspelled.")
    e = R("V_dateorder"); p1[e["eid"]]["period_start"], p1[e["eid"]]["period_end"] = P1[1], P1[0]
    b.fault(nid(), e["eid"], (P1[1], P1[0]), "Accuracy", "VALID-DATEORDER", "period_end", P1[0],
            "period_end on/after period_start", RV, "in_scope", "period_start and period_end swapped.")
    for role, jur, bad in (("V_minwage_avalon", "Avalon", 14.25), ("V_minwage_cascadia", "Cascadia", 13.75)):
        e = R(role); e["rate"] = bad
        p1[e["eid"]] = hourly_row(e["eid"], P1, e["reg1"], e["ot1"], bad)
        p2[e["eid"]] = hourly_row(e["eid"], P2, e["reg2"], e["ot2"], bad)
        b.fault(nid(), e["eid"], P1, "Effective date applicability", f"RULE-{jur.upper()}-MINWAGE", "hourly_rate",
                str(bad), f">= {MIN_WAGE[jur]:.2f}", RV, "in_scope", f"Hourly rate below {jur} minimum wage in force.")

    # Consistency
    e = R("K_gross_hourly_p1"); p1[e["eid"]]["gross_pay"] = money(p1[e["eid"]]["gross_pay"] + 25.0)
    p1[e["eid"]]["net_pay"] = money(p1[e["eid"]]["gross_pay"] - p1[e["eid"]]["deductions"])
    b.fault(nid(), e["eid"], P1, "Consistency", "CONSIST-GROSSPAY", "gross_pay", str(p1[e["eid"]]["gross_pay"]),
            "hours x rate formula", RV, "in_scope", "Gross pay 25.00 above the formula.")
    e = R("K_gross_hourly_p2"); p2[e["eid"]]["gross_pay"] = money(p2[e["eid"]]["gross_pay"] - 12.40)
    p2[e["eid"]]["net_pay"] = money(p2[e["eid"]]["gross_pay"] - p2[e["eid"]]["deductions"])
    b.fault(nid(), e["eid"], P2, "Consistency", "CONSIST-GROSSPAY", "gross_pay", str(p2[e["eid"]]["gross_pay"]),
            "hours x rate formula", RV, "in_scope", "Gross pay 12.40 below the formula.")
    e = R("K_gross_salary"); p1[e["eid"]]["gross_pay"] = money(p1[e["eid"]]["gross_pay"] + 300.0)
    p1[e["eid"]]["net_pay"] = money(p1[e["eid"]]["gross_pay"] - p1[e["eid"]]["deductions"])
    b.fault(nid(), e["eid"], P1, "Consistency", "CONSIST-GROSSPAY", "gross_pay", str(p1[e["eid"]]["gross_pay"]),
            "equal to salary_per_period", RV, "in_scope", "Salary gross differs from salary_per_period by 300.00.")
    e = R("K_net_p1"); p1[e["eid"]]["net_pay"] = money(p1[e["eid"]]["net_pay"] + 50.0)
    b.fault(nid(), e["eid"], P1, "Consistency", "CONSIST-NETPAY", "net_pay", str(p1[e["eid"]]["net_pay"]),
            "gross - deductions", RV, "in_scope", "Net pay 50.00 above gross minus deductions.")
    e = R("K_net_p2"); p2[e["eid"]]["net_pay"] = money(p2[e["eid"]]["net_pay"] - 7.77)
    b.fault(nid(), e["eid"], P2, "Consistency", "CONSIST-NETPAY", "net_pay", str(p2[e["eid"]]["net_pay"]),
            "gross - deductions", RV, "in_scope", "Net pay 7.77 below gross minus deductions.")
    for e in by_role["K_term_paid"]:
        b.fault(nid(), e["eid"], P2, "Consistency", "CONSIST-TERMINATED-PAID", "employment_status",
                "Terminated, paid in period 2", "no pay after termination unless a documented final payment", RA,
                "in_scope", "Terminated employee has a period 2 payroll row.")
    for role, d in (("K_change_up_hourly", "up 38%"), ("K_change_down_hourly", "down 32%"),
                    ("K_change_up_salary", "up 60%"), ("K_change_down_salary", "down 45%")):
        e = R(role)
        if role.endswith("hourly"):
            p2[e["eid"]] = hourly_row(e["eid"], P2, e["reg2"], 0, e["rate"])
        b.fault(nid(), e["eid"], P2, "Consistency", "PERIOD-MATERIALCHANGE", "gross_pay", d,
                "within 20% of prior period", RA, "in_scope", f"Gross pay {d} versus the prior period.")

    # Effective date applicability
    e = R("E_crossing")
    p2[e["eid"]] = hourly_row(e["eid"], ("2026-10-16", "2026-11-05"), e["reg2"], 0, 15.5)
    b.fault(nid(), e["eid"], ("2026-10-16", "2026-11-05"), "Effective date applicability", "RULE-AVALON-MINWAGE",
            "hourly_rate", "15.50", "period crosses 2026-11-01 when minimum becomes 16.00", RA, "in_scope",
            "Pay period crosses a rule effective date; rate valid only before it.")
    b.fault(nid(), "", None, "Effective date applicability", "RULE-BRIGHTHOLM-SURCHARGE", "effective_from",
            "<blank>", "valid effective_from date", RA, "in_scope", "Rule catalog row has a blank effective date.")
    b.fault(nid(), "", None, "Effective date applicability", "RULE-CASCADIA-REPORTING", "effective_from", "TBD",
            "valid effective_from date", RA, "in_scope", "Rule catalog row has an invalid effective date.")

    # Comprehensiveness
    for e in by_role["M_missing_p2"]:
        b.fault(nid(), e["eid"], P2, "Comprehensiveness", "COMPREHENSIVE-MISSINGPERIOD", "payroll row",
                "no row in period 2", "one payroll row per Active employee per period", RA, "in_scope",
                "Active employee has a period 1 row but no period 2 row.")

    # Frequency
    for e, start in zip(by_role["F_gap"], ("2026-10-18", "2026-10-19")):
        p2[e["eid"]]["period_start"] = start
        b.fault(nid(), e["eid"], (start, P2[1]), "Frequency", "FREQ-GAP", "period_start", start,
                "2026-10-16 (day after prior period end)", RA, "in_scope", "Days between periods are not covered.")
    for e, start in zip(by_role["F_overlap"], ("2026-10-13", "2026-10-14", "2026-10-15")):
        p2[e["eid"]]["period_start"] = start
        b.fault(nid(), e["eid"], (start, P2[1]), "Frequency", "FREQ-OVERLAP", "period_start", start,
                "2026-10-16 (day after prior period end)", RV, "in_scope", "Period starts before the prior one ended.")

    # Out of scope (real problems the documented checks are not designed to detect)
    e = R("X_hours")
    p1[e["eid"]] = hourly_row(e["eid"], P1, 410.0, 0, e["rate"]); p2[e["eid"]] = hourly_row(e["eid"], P2, 405.0, 0, e["rate"])
    b.fault(nid(), e["eid"], P1, "Accuracy", "OUT-OF-SCOPE-IMPLAUSIBLE-HOURS", "regular_hours", "410",
            "plausible hours for a 15-day period", RV, "out_of_scope",
            "Implausibly high hours, internally consistent in both periods (no hours-plausibility check).")
    e = R("X_deductions"); r1 = p1[e["eid"]]; r1["deductions"] = money(r1["gross_pay"] * 0.80); r1["net_pay"] = money(r1["gross_pay"] - r1["deductions"])
    b.fault(nid(), e["eid"], P1, "Consistency", "OUT-OF-SCOPE-DEDUCTION-RATE", "deductions", str(r1["deductions"]),
            "deductions near the standard 22% / 25% rate", RV, "out_of_scope",
            "Deductions are 80% of gross; net is consistent with them (no deduction-rate check).")
    e = R("X_outlier_salary")
    p1[e["eid"]] = salary_row(e["eid"], P1, 22000.0); p2[e["eid"]] = salary_row(e["eid"], P2, 22000.0)
    b.fault(nid(), e["eid"], P1, "Accuracy", "OUT-OF-SCOPE-SALARY-OUTLIER", "salary_per_period", "22000.00",
            "salary in line with peers", RV, "out_of_scope", "Salary about 5x peers, unchanged between periods.")
    e = R("X_both_pay_fields"); p1[e["eid"]]["salary_per_period"] = 3100.0
    b.fault(nid(), e["eid"], P1, "Consistency", "OUT-OF-SCOPE-CONFLICTING-PAY-BASIS", "salary_per_period",
            "3100.00 on an hourly row", "only the fields for the employee's pay basis", RV, "out_of_scope",
            "Hourly employee row also carries a salary amount (no pay-basis conflict check).")
    a, c = by_role["X_twin"]
    for k in ("jur", "status", "basis", "salary"):
        c[k] = a[k]
    master[c["eid"]].update(jurisdiction=a["jur"]); p1[c["eid"]] = salary_row(c["eid"], P1, a["salary"]); p2[c["eid"]] = salary_row(c["eid"], P2, a["salary"])
    b.fault(nid(), c["eid"], P1, "Reference integrity", "OUT-OF-SCOPE-LIKELY-DUPLICATE-PERSON", "employee_id",
            f"same attributes and pay as {a['eid']}", "one record per person", RV, "out_of_scope",
            "Same person under two IDs (identical jurisdiction and pay); no cross-ID matching.")

    # ---- 3. controls -----------------------------------------------------------------------
    for e in by_role["L_newhire"]:
        b.control(e["eid"], "legitimate_new_hire", "Active, paid in period 2 only (new hire). Valid.")
    for e in by_role["L_onleave"]:
        b.control(e["eid"], "legitimate_on_leave", "On Leave, no payroll rows. Not expected to be paid.")
    for e in by_role["L_term_final_p1"]:
        b.control(e["eid"], "legitimate_terminated", "Terminated, paid in period 1 only. Valid.")
    for e in by_role["L_term_none"]:
        b.control(e["eid"], "legitimate_terminated", "Terminated, no payroll rows. Valid.")
    e = R("B_gross_cent"); p1[e["eid"]]["gross_pay"] = money(p1[e["eid"]]["gross_pay"] + 0.01)
    p1[e["eid"]]["net_pay"] = money(p1[e["eid"]]["gross_pay"] - p1[e["eid"]]["deductions"])
    b.control(e["eid"], "borderline_valid", "Gross 0.01 above formula (within the 0.01 rounding tolerance).")
    e = R("B_net_cent"); p2[e["eid"]]["net_pay"] = money(p2[e["eid"]]["net_pay"] - 0.01)
    b.control(e["eid"], "borderline_valid", "Net 0.01 below gross minus deductions (within tolerance).")
    b.control(R("B_change_19_up")["eid"], "borderline_valid", "Gross up about 19% vs prior period (threshold 20%).")
    b.control(R("B_change_19_down")["eid"], "borderline_valid", "Gross down about 19% vs prior period.")
    b.control(R("B_minwage_exact_av")["eid"], "borderline_valid", "Rate exactly equals Avalon minimum wage.")
    b.control(R("B_minwage_exact_ca")["eid"], "borderline_valid", "Rate exactly equals Cascadia minimum wage.")
    for e in by_role["B_overtime"]:
        b.control(e["eid"], "borderline_valid", "Overtime hours with correct 1.5x pay.")
    b.control(R("U_raise")["eid"], "unusual_valid", "Legitimate 25% raise: unusual but valid; an alert is by design.")
    b.control(R("U_bonus")["eid"], "unusual_valid", "Legitimate one-time bonus (+45%): unusual but valid.")
    b.control(R("U_leave_hours")["eid"], "unusual_valid", "Hours down 30% for approved leave: unusual but valid.")

    # ---- 4. write files ---------------------------------------------------------------------
    master_rows = sorted(master.values(), key=lambda r: r["employee_id"]) + b.extra_master
    p1_rows = [p1[k] for k in sorted(p1, key=lambda s: s.lower())] + b.extra_p1
    p2_rows = [p2[k] for k in sorted(p2, key=lambda s: s.lower())] + b.extra_p2
    rules = [
        ["RULE-AVALON-MINWAGE-V1", "Avalon", "minimum_wage", "2025-01-01", 15.0, "USD/hour", "Fictional Avalon wage order (synthetic)"],
        ["RULE-AVALON-MINWAGE-V2", "Avalon", "minimum_wage", "2026-11-01", 16.0, "USD/hour", "Fictional Avalon wage order (synthetic)"],
        ["RULE-CASCADIA-MINWAGE-V1", "Cascadia", "minimum_wage", "2026-01-01", 14.5, "USD/hour", "Fictional Cascadia notice (synthetic)"],
        ["RULE-BRIGHTHOLM-SURCHARGE", "Brightholm", "payroll_surcharge", "", 2.5, "percent", "Fictional Brightholm circular (synthetic, date TBD)"],
        ["RULE-CASCADIA-REPORTING", "Cascadia", "reporting", "TBD", 1.0, "count", "Fictional Cascadia reporting rule (synthetic)"],
    ]
    os.makedirs(INPUTS, exist_ok=True)

    def write(path, cols, rows):
        with open(path, "w", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(cols)
            for r in rows:
                w.writerow([r[c] for c in cols] if isinstance(r, dict) else r)

    write(os.path.join(INPUTS, "employee_master.csv"), MASTER_COLS, master_rows)
    write(os.path.join(INPUTS, F1), PAY_COLS, p1_rows)
    write(os.path.join(INPUTS, F2), PAY_COLS, p2_rows)
    write(os.path.join(INPUTS, "rule_catalog.csv"), RULE_COLS, rules)
    write(os.path.join(OUT, "answer_key.csv"), KEY_COLS, b.faults)
    write(os.path.join(OUT, "controls.csv"), CONTROL_COLS, b.controls)

    def sha(p):
        return hashlib.sha256(open(p, "rb").read()).hexdigest()
    files = {os.path.relpath(os.path.join(d, f), OUT): sha(os.path.join(d, f))
             for d, _, fs in os.walk(OUT) for f in sorted(fs) if f != "dataset_manifest.json"}
    manifest = {"seed": SEED, "employees": N_EMPLOYEES, "faults": len(b.faults),
                "faults_in_scope": sum(f["scope"] == "in_scope" for f in b.faults),
                "faults_out_of_scope": sum(f["scope"] == "out_of_scope" for f in b.faults),
                "controls": len(b.controls), "sha256": files}
    json.dump(manifest, open(os.path.join(OUT, "dataset_manifest.json"), "w"), indent=2, sort_keys=True)
    print({k: v for k, v in manifest.items() if k != "sha256"})


if __name__ == "__main__":
    if os.path.exists(os.path.join(OUT, "dataset_manifest.json")):
        sys.exit("evaluation/eval_set_v1 already exists; it is frozen. Remove it only on purpose.")
    build()
