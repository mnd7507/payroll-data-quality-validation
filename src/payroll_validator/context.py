"""Parsed, indexed view of the input files that all checks share."""
import os
import re
from collections import Counter
from dataclasses import dataclass, field

from .loader import parse_date, parse_decimal, parse_number

NUM_FIELDS = ["regular_hours", "overtime_hours", "hourly_rate", "salary_per_period",
              "gross_pay", "deductions", "net_pay"]
HOUR_FIELDS = ("regular_hours", "overtime_hours")


@dataclass
class PayrollRow:
    raw: dict
    file: str
    period_index: int
    row_no: int
    start: object = None
    end: object = None
    nums: dict = field(default_factory=dict)       # field -> float or None
    dec: dict = field(default_factory=dict)        # field -> exact Decimal or None (v0.1.1)
    num_state: dict = field(default_factory=dict)  # field -> ok / blank / bad
    master: dict = None
    dup_extra: bool = False
    missing_required: list = field(default_factory=list)

    @property
    def employee_id(self):
        return (self.raw.get("employee_id") or "").strip()

    @property
    def basis(self):
        """Pay basis from the master record; inferred from the row if there is no master."""
        if self.master and self.master.get("pay_basis") in ("hourly", "salary"):
            return self.master["pay_basis"]
        if self.master is None:
            if self.num_state.get("hourly_rate") != "blank":
                return "hourly"
            if self.num_state.get("salary_per_period") != "blank":
                return "salary"
        return None

    @property
    def dates_ok(self):
        return self.start is not None and self.end is not None and self.start <= self.end

    @property
    def numeric_ok(self):
        for f in NUM_FIELDS:
            if self.num_state[f] == "bad":
                return False
            v = self.nums[f]
            if v is not None and v < 0:
                return False
        return True

    @property
    def complete(self):
        return not self.missing_required and self.start is not None and self.end is not None

    @property
    def usable(self):
        """Safe for numeric/date business checks: no structural, completeness or validity problem."""
        return (not self.dup_extra) and self.complete and self.numeric_ok and self.dates_ok

    @property
    def start_text(self):
        return self.raw.get("period_start", "")

    @property
    def end_text(self):
        return self.raw.get("period_end", "")


@dataclass
class Period:
    index: int
    file: str
    rows: list
    nominal: tuple = ("", "")

    def first_by_employee(self):
        out = {}
        for r in self.rows:
            if not r.dup_extra and r.employee_id and r.employee_id not in out:
                out[r.employee_id] = r
        return out


@dataclass
class Rule:
    raw: dict
    row_no: int
    effective_from: object
    threshold: object

    @property
    def rule_id(self):
        return self.raw["rule_id"]


@dataclass
class Context:
    master_rows: list
    master_file: str
    master: dict            # employee_id -> first master row
    periods: list
    rules: list
    rules_file: str
    config: object


def required_pay_fields(row):
    req = ["gross_pay", "deductions", "net_pay"]
    if row.basis == "hourly":
        req = ["regular_hours", "overtime_hours", "hourly_rate"] + req
    elif row.basis == "salary":
        req = ["salary_per_period"] + req
    return req


def build_context(master_rows, master_file, payroll_sets, rule_rows, rules_file, config):
    master = {}
    for r in master_rows:
        eid = (r.get("employee_id") or "").strip()
        if eid and eid not in master:
            master[eid] = r

    periods = []
    for idx, (fname, rows) in enumerate(payroll_sets):
        seen = set()
        prows = []
        for raw in rows:
            pr = PayrollRow(raw=raw, file=fname, period_index=idx, row_no=raw["_row"])
            pr.start = parse_date(raw.get("period_start"))
            pr.end = parse_date(raw.get("period_end"))
            for f in NUM_FIELDS:
                pr.nums[f], pr.num_state[f] = parse_number(raw.get(f))
                pr.dec[f] = parse_decimal(raw.get(f))
            pr.master = master.get(pr.employee_id)
            key = (pr.employee_id, raw.get("period_start", "").strip(), raw.get("period_end", "").strip())
            # a blank employee_id is reported once per row as COMPLETE-PAYROLLID, not as a duplicate
            if pr.employee_id and key in seen:
                pr.dup_extra = True
            seen.add(key)
            pr.missing_required = [f for f in required_pay_fields(pr) if pr.num_state[f] == "blank"]
            prows.append(pr)
        nominal = Counter((r.start_text, r.end_text) for r in prows if r.dates_ok and not r.dup_extra)
        period = Period(index=idx, file=fname, rows=prows)
        if nominal:
            period.nominal = nominal.most_common(1)[0][0]
        periods.append(period)

    rules = []
    for raw in rule_rows:
        thr, state = parse_number(raw.get("threshold_value"))
        rules.append(Rule(raw=raw, row_no=raw["_row"],
                          effective_from=parse_date(raw.get("effective_from")),
                          threshold=thr if state == "ok" else None))
    return Context(master_rows=master_rows, master_file=master_file, master=master,
                   periods=periods, rules=rules, rules_file=rules_file, config=config)


def rule_family(rule_id):
    """RULE-AVALON-MINWAGE-V2 -> RULE-AVALON-MINWAGE (versions share a family)."""
    return re.sub(r"-V\d+$", "", rule_id)
