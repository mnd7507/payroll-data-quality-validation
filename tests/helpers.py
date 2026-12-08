import csv
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from payroll_validator.config import Config          # noqa: E402
from payroll_validator.engine import run_validation   # noqa: E402

MASTER_COLS = ["employee_id", "jurisdiction", "employment_status", "pay_basis", "currency"]
PAY_COLS = ["employee_id", "period_start", "period_end", "regular_hours", "overtime_hours",
            "hourly_rate", "salary_per_period", "gross_pay", "deductions", "net_pay"]
RULE_COLS = ["rule_id", "jurisdiction", "category", "effective_from", "threshold_value",
             "unit", "source_reference"]

P1 = ("2026-10-01", "2026-10-15")
P2 = ("2026-10-16", "2026-10-31")


def hourly(eid, period, hours=80, rate=20.0, ot=0):
    gross = round(hours * rate + ot * rate * 1.5, 2)
    ded = round(gross * 0.22, 2)
    return {"employee_id": eid, "period_start": period[0], "period_end": period[1],
            "regular_hours": hours, "overtime_hours": ot, "hourly_rate": rate,
            "salary_per_period": "", "gross_pay": gross, "deductions": ded,
            "net_pay": round(gross - ded, 2)}


def salary(eid, period, amount=3000.0):
    ded = round(amount * 0.25, 2)
    return {"employee_id": eid, "period_start": period[0], "period_end": period[1],
            "regular_hours": "", "overtime_hours": "", "hourly_rate": "",
            "salary_per_period": amount, "gross_pay": amount, "deductions": ded,
            "net_pay": round(amount - ded, 2)}


def base_master():
    return [
        {"employee_id": "A1", "jurisdiction": "Avalon", "employment_status": "Active",
         "pay_basis": "hourly", "currency": "USD"},
        {"employee_id": "B1", "jurisdiction": "Brightholm", "employment_status": "Active",
         "pay_basis": "salary", "currency": "USD"},
        {"employee_id": "C1", "jurisdiction": "Cascadia", "employment_status": "Active",
         "pay_basis": "hourly", "currency": "USD"},
    ]


def base_rules():
    return [
        {"rule_id": "RULE-AVALON-MINWAGE-V1", "jurisdiction": "Avalon", "category": "minimum_wage",
         "effective_from": "2025-01-01", "threshold_value": 15.0, "unit": "USD/hour", "source_reference": "x"},
        {"rule_id": "RULE-AVALON-MINWAGE-V2", "jurisdiction": "Avalon", "category": "minimum_wage",
         "effective_from": "2026-11-01", "threshold_value": 16.0, "unit": "USD/hour", "source_reference": "x"},
    ]


def base_p1():
    return [hourly("A1", P1), salary("B1", P1), hourly("C1", P1)]


def base_p2():
    return [hourly("A1", P2), salary("B1", P2), hourly("C1", P2)]


def _write(path, cols, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r in rows:
            w.writerow(r)


def run_case(master=None, p1=None, p2=None, rules=None, config=None, master_cols=None,
             keep_dir=False):
    """Write the given rows to temp CSVs, run the engine, return the RunResult."""
    d = tempfile.mkdtemp(prefix="pv_test_")
    paths = {
        "m": os.path.join(d, "employee_master.csv"),
        "p1": os.path.join(d, "payroll_2026-10-01_to_2026-10-15.csv"),
        "p2": os.path.join(d, "payroll_2026-10-16_to_2026-10-31.csv"),
        "r": os.path.join(d, "rule_catalog.csv"),
    }
    _write(paths["m"], master_cols or MASTER_COLS, master if master is not None else base_master())
    _write(paths["p1"], PAY_COLS, p1 if p1 is not None else base_p1())
    _write(paths["p2"], PAY_COLS, p2 if p2 is not None else base_p2())
    _write(paths["r"], RULE_COLS, rules if rules is not None else base_rules())
    res = run_validation(paths["m"], [paths["p1"], paths["p2"]], paths["r"],
                         config or Config(), output_dir=d if keep_dir else None)
    res.paths = paths
    return res


def keys(res):
    return sorted((f.employee_id, f.rule_id) for f in res.findings)
