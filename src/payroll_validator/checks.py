"""Business checks, grouped by data quality dimension.

Each check takes the shared Context and returns a list of Finding objects.
A check only judges rows that passed the earlier completeness/validity
checks (row.usable), so one broken field produces one finding, not a cascade.
"""
from datetime import timedelta
from decimal import Decimal, ROUND_HALF_UP

from .context import NUM_FIELDS, HOUR_FIELDS, rule_family
from .models import Finding, SEVERITY_ERROR, SEVERITY_REVIEW

MASTER_FIELDS = ["employee_id", "jurisdiction", "employment_status", "pay_basis", "currency"]


def _row_finding(row, category, rule_id, severity, explanation, field="", observed="", expected=""):
    return Finding(category=category, rule_id=rule_id, severity=severity, explanation=explanation,
                   employee_id=row.employee_id,
                   jurisdiction=(row.master or {}).get("jurisdiction", "") or "",
                   period_start=row.start_text, period_end=row.end_text, field=field,
                   observed_value=str(observed), expected_value_or_condition=str(expected),
                   source_file=row.file, source_row=str(row.row_no))


def _master_finding(ctx, m, category, rule_id, severity, explanation, field="", observed="", expected=""):
    return Finding(category=category, rule_id=rule_id, severity=severity, explanation=explanation,
                   employee_id=(m.get("employee_id") or "").strip(),
                   jurisdiction=m.get("jurisdiction", "") or "", field=field,
                   observed_value=str(observed), expected_value_or_condition=str(expected),
                   source_file=ctx.master_file, source_row=str(m["_row"]))


# --------------------------------------------------------------------------
# Completeness
# --------------------------------------------------------------------------
def check_completeness(ctx):
    out = []
    for m in ctx.master_rows:
        for f in MASTER_FIELDS:
            if not (m.get(f) or "").strip():
                rule = "COMPLETE-JURISDICTION" if f == "jurisdiction" else "COMPLETE-MASTERFIELD"
                out.append(_master_finding(
                    ctx, m, "completeness", rule, SEVERITY_ERROR,
                    f"Employee master row is missing its {f}.", f, "<blank>", f"non-blank {f}"))
    for p in ctx.periods:
        for r in p.rows:
            if r.dup_extra:
                continue
            if not r.employee_id:
                out.append(_row_finding(r, "completeness", "COMPLETE-PAYROLLID", SEVERITY_ERROR,
                                        "Payroll row has no employee_id, so it cannot be matched to an "
                                        "employee or checked against the employee master.",
                                        "employee_id", "<blank>", "non-blank employee_id"))
            for f in ("period_start", "period_end"):
                if not (r.raw.get(f) or "").strip():
                    out.append(_row_finding(r, "completeness", "COMPLETE-PERIOD", SEVERITY_ERROR,
                                            f"Payroll row is missing {f}.", f, "<blank>", f"non-blank {f}"))
            for f in r.missing_required:
                need = f"non-blank {f}"
                if f in ("hourly_rate", "regular_hours", "overtime_hours"):
                    need += " (required when pay_basis = hourly)"
                elif f == "salary_per_period":
                    need += " (required when pay_basis = salary)"
                out.append(_row_finding(r, "completeness", "COMPLETE-PAYVALUE", SEVERITY_ERROR,
                                        f"Payroll row is missing {f}.", f, "<blank>", need))
    return out


# --------------------------------------------------------------------------
# Uniqueness and references (reference integrity)
# --------------------------------------------------------------------------
def check_uniqueness_and_references(ctx):
    out = []
    seen = {}
    for m in ctx.master_rows:
        eid = (m.get("employee_id") or "").strip()
        if not eid:
            continue
        if eid in seen:
            out.append(_master_finding(
                ctx, m, "uniqueness_and_references", "UNIQ-DUPMASTER", SEVERITY_ERROR,
                f"employee_id {eid} appears more than once in the employee master "
                f"(first on line {seen[eid]}).", "employee_id", eid, "unique employee_id"))
        else:
            seen[eid] = m["_row"]
    for p in ctx.periods:
        groups = {}
        for r in p.rows:
            if not r.employee_id:
                continue                      # reported by COMPLETE-PAYROLLID, not as a duplicate
            groups.setdefault((r.employee_id, r.start_text.strip(), r.end_text.strip()), []).append(r)
        for key, rows in groups.items():
            if len(rows) > 1:
                lines = "; ".join(str(r.row_no) for r in rows)
                f = _row_finding(
                    rows[0], "uniqueness_and_references", "UNIQ-DUPROW", SEVERITY_ERROR,
                    f"{len(rows)} payroll rows share the same employee-period key (file lines {lines}); "
                    f"summary totals must count the group once.",
                    "employee_id,period_start,period_end",
                    f"{len(rows)} rows for the same employee-period key",
                    "exactly 1 row per employee-period key")
                f.source_row = lines
                out.append(f)
            first = rows[0]
            if first.employee_id and first.master is None:
                out.append(_row_finding(
                    first, "uniqueness_and_references", "REF-NOMASTER", SEVERITY_ERROR,
                    f"Payroll row for {first.employee_id} has no matching record in the employee master.",
                    "employee_id", first.employee_id, "employee_id present in employee_master.csv"))
    return out


# --------------------------------------------------------------------------
# Validity (accuracy of individual values)
# --------------------------------------------------------------------------
def check_validity(ctx):
    cfg = ctx.config
    out = []
    for m in ctx.master_rows:
        st = (m.get("employment_status") or "").strip()
        if st and st not in cfg.allowed_statuses:
            out.append(_master_finding(ctx, m, "validity", "VALID-ENUM", SEVERITY_ERROR,
                                       f"employment_status '{st}' is not an allowed value.",
                                       "employment_status", st, " / ".join(cfg.allowed_statuses)))
        pb = (m.get("pay_basis") or "").strip()
        if pb and pb not in cfg.allowed_pay_basis:
            out.append(_master_finding(ctx, m, "validity", "VALID-ENUM", SEVERITY_ERROR,
                                       f"pay_basis '{pb}' is not an allowed value.",
                                       "pay_basis", pb, " / ".join(cfg.allowed_pay_basis)))
    for p in ctx.periods:
        for r in p.rows:
            if r.dup_extra:
                continue
            for f in ("period_start", "period_end"):
                txt = (r.raw.get(f) or "").strip()
                val = r.start if f == "period_start" else r.end
                if txt and val is None:
                    out.append(_row_finding(r, "validity", "VALID-DATEFORMAT", SEVERITY_ERROR,
                                            f"{f} '{txt}' is not a valid YYYY-MM-DD date.",
                                            f, txt, "YYYY-MM-DD date"))
            if r.start and r.end and r.end < r.start:
                out.append(_row_finding(r, "validity", "VALID-DATEORDER", SEVERITY_ERROR,
                                        "Period end date is earlier than the period start date.",
                                        "period_end", f"{r.end_text} (before period_start {r.start_text})",
                                        "period_end on/after period_start"))
            for f in NUM_FIELDS:
                if r.num_state[f] == "bad":
                    out.append(_row_finding(r, "validity", "VALID-NONNUMERIC", SEVERITY_ERROR,
                                            f"{f} is non-numeric.", f, r.raw.get(f), "numeric value"))
                elif r.num_state[f] == "ok" and r.nums[f] < 0:
                    if f in HOUR_FIELDS:
                        out.append(_row_finding(r, "validity", "VALID-NEGHOURS", SEVERITY_ERROR,
                                                f"Negative {f} value.", f, r.nums[f], ">= 0"))
                    else:
                        out.append(_row_finding(r, "validity", "VALID-NEGAMOUNT", SEVERITY_ERROR,
                                                f"Negative {f} value.", f, r.nums[f], ">= 0"))
    return out


# --------------------------------------------------------------------------
# Consistency (internal arithmetic, and payroll vs. employee status)
# --------------------------------------------------------------------------
CENT = Decimal("0.01")


def _cents(x):
    return x.quantize(CENT, rounding=ROUND_HALF_UP)


def _money(d):
    """Show a Decimal with two decimals, or all its decimals if it has more (so 100.011 is not shown as 100.01)."""
    return format(d.quantize(CENT) if d.as_tuple().exponent >= -2 else d, "f")


def expected_gross_exact(row, cfg):
    """Expected gross pay as an exact Decimal, rounded to whole cents (half up)."""
    d = row.dec
    if row.basis == "hourly":
        mult = Decimal(str(cfg.overtime_multiplier))
        return _cents(d["regular_hours"] * d["hourly_rate"] + d["overtime_hours"] * d["hourly_rate"] * mult)
    return _cents(d["salary_per_period"])


def check_consistency(ctx):
    cfg = ctx.config
    tol = Decimal(str(cfg.rounding_tolerance))       # compared exactly: a difference equal to the tolerance passes
    out = []
    for p in ctx.periods:
        for r in p.rows:
            if not r.usable or r.basis is None:
                continue
            need = ("regular_hours", "overtime_hours", "hourly_rate") if r.basis == "hourly" else ("salary_per_period",)
            if any(r.dec[f] is None for f in need + ("gross_pay", "deductions", "net_pay")):
                continue
            exp = expected_gross_exact(r, cfg)
            gross = r.dec["gross_pay"]
            diff = abs(gross - exp)
            if diff > tol:
                how = ("regular_hours x hourly_rate + overtime_hours x hourly_rate x "
                       f"{cfg.overtime_multiplier}" if r.basis == "hourly" else "salary_per_period")
                out.append(_row_finding(
                    r, "consistency", "CONSIST-GROSSPAY", SEVERITY_ERROR,
                    f"Gross pay is {_money(gross)}; expected {_money(exp)} ({how}). "
                    f"Difference {_money(diff)} exceeds tolerance {cfg.rounding_tolerance}.",
                    "gross_pay", _money(gross), _money(exp)))
            net = r.dec["net_pay"]
            net_exp = _cents(gross - r.dec["deductions"])
            if abs(net - net_exp) > tol:
                out.append(_row_finding(
                    r, "consistency", "CONSIST-NETPAY", SEVERITY_ERROR,
                    f"Net pay is {_money(net)}; expected gross - deductions = {_money(net_exp)}.",
                    "net_pay", _money(net), _money(net_exp)))
    # The master file is a snapshot as of the latest period, so a Terminated
    # status is evidence of an error only for rows in the latest period.
    if ctx.periods:
        last = ctx.periods[-1]
        for r in last.rows:
            if r.dup_extra:
                continue
            if r.master and (r.master.get("employment_status") or "").strip() == "Terminated":
                out.append(_row_finding(
                    r, "consistency", "CONSIST-TERMINATED-PAID", SEVERITY_REVIEW,
                    f"{r.employee_id} is Terminated in the employee master but has a payroll row "
                    f"in the latest period. A final payment can be legitimate, so a reviewer decides "
                    f"unless the data shows why this payment is an error.", "employment_status",
                    "Terminated, but a payroll row exists in the latest period",
                    "no payroll row for a Terminated employee in the latest period, or a documented final payment"))
    return out


# --------------------------------------------------------------------------
# Period comparison (unusual change; a review alert, not a hard error)
# --------------------------------------------------------------------------
def check_period_comparison(ctx):
    cfg = ctx.config
    out = []
    for prev, cur in zip(ctx.periods, ctx.periods[1:]):
        prev_rows = prev.first_by_employee()
        for eid, r in cur.first_by_employee().items():
            pr = prev_rows.get(eid)
            if not (pr and pr.usable and r.usable):
                continue
            before, after = pr.nums["gross_pay"], r.nums["gross_pay"]
            if before <= 0:
                continue
            change = (after - before) / before
            if abs(change) > cfg.period_change_threshold:
                direction = "increases" if change > 0 else "decreases"
                out.append(_row_finding(
                    r, "period_comparison", "PERIOD-MATERIALCHANGE", SEVERITY_REVIEW,
                    f"Gross pay {direction} by {abs(change) * 100:.0f}% versus the prior period "
                    f"({before:.2f} -> {after:.2f}); threshold is {cfg.period_change_threshold * 100:.0f}%. "
                    f"An unusual amount is not necessarily wrong; a reviewer should decide.",
                    "gross_pay", f"{after:.2f} (prior period {before:.2f})",
                    f"within {cfg.period_change_threshold * 100:.0f}% of prior period"))
    return out


# --------------------------------------------------------------------------
# Rule applicability (timeliness: is a rule in force for the pay period?)
# --------------------------------------------------------------------------
def check_rule_applicability(ctx):
    out = []
    for rule in ctx.rules:
        if rule.effective_from is None:
            raw_eff = (rule.raw.get("effective_from") or "").strip()
            why = "is missing its effective date" if not raw_eff else f"has an invalid effective date '{raw_eff}'"
            out.append(Finding(
                category="rule_applicability", rule_id=rule.rule_id, severity=SEVERITY_REVIEW,
                explanation=f"Rule {rule.rule_id} {why}, so it cannot safely be applied to any pay period.",
                jurisdiction=rule.raw.get("jurisdiction", ""), field="effective_from",
                observed_value="<blank>" if not raw_eff else raw_eff,
                expected_value_or_condition="non-blank effective_from date",
                source_file=ctx.rules_file, source_row=str(rule.row_no)))

    wage = {}
    for rule in ctx.rules:
        if (rule.raw.get("category") == "minimum_wage" and rule.effective_from
                and rule.threshold is not None):
            wage.setdefault(rule.raw["jurisdiction"], []).append(rule)
    for versions in wage.values():
        versions.sort(key=lambda x: x.effective_from)

    for p in ctx.periods:
        for r in p.rows:
            if not r.usable or r.basis != "hourly" or r.master is None:
                continue
            versions = wage.get((r.master.get("jurisdiction") or "").strip())
            if not versions:
                continue
            rate = r.nums["hourly_rate"]
            in_force = [v for v in versions if v.effective_from <= r.start]
            crossing = [v for v in versions if r.start < v.effective_from <= r.end]
            current = in_force[-1] if in_force else None
            if current and rate < current.threshold:
                out.append(_row_finding(
                    r, "rule_applicability", rule_family(current.rule_id), SEVERITY_ERROR,
                    f"Hourly rate {rate:.2f} is below the minimum wage {current.threshold:.2f} "
                    f"({current.rule_id}, effective {current.effective_from}).",
                    "hourly_rate", f"{rate:.2f}",
                    f">= {current.threshold:.2f} ({current.rule_id})"))
                continue
            for v in crossing:
                if rate < v.threshold:
                    out.append(_row_finding(
                        r, "rule_applicability", rule_family(v.rule_id), SEVERITY_REVIEW,
                        f"Pay period {r.start_text} to {r.end_text} crosses the effective date "
                        f"{v.effective_from} of {v.rule_id} (minimum {v.threshold:.2f}). Rate "
                        f"{rate:.2f} is valid before that date but not after it, and proration is "
                        f"not supported, so a reviewer must decide.",
                        "hourly_rate", f"{rate:.2f}",
                        f"rule effective_from {v.effective_from} ({v.threshold:.2f}/hr); "
                        f"period crosses the effective date"))
    return out


# --------------------------------------------------------------------------
# Comprehensiveness (is every expected record present?)
# --------------------------------------------------------------------------
def check_comprehensiveness(ctx):
    cfg = ctx.config
    out = []
    for p in ctx.periods:
        have = {r.employee_id for r in p.rows}
        for eid, m in ctx.master.items():
            if (m.get("employment_status") or "").strip() in cfg.expected_paid_statuses and eid not in have:
                f = _master_finding(
                    ctx, m, "comprehensiveness", "COMPREHENSIVE-MISSINGPERIOD", SEVERITY_REVIEW,
                    f"Active employee {eid} has no payroll row in the period {p.nominal[0]} to "
                    f"{p.nominal[1]} ({p.file}). The employee may legitimately have no pay this period.",
                    "payroll row", f"no row in period {p.index + 1}",
                    "one payroll row per Active employee per period")
                f.period_start, f.period_end = p.nominal
                out.append(f)
    return out


# --------------------------------------------------------------------------
# Frequency (do consecutive periods connect with no gap and no overlap?)
# --------------------------------------------------------------------------
def check_frequency(ctx):
    out = []
    for prev, cur in zip(ctx.periods, ctx.periods[1:]):
        prev_rows = prev.first_by_employee()
        for eid, r in cur.first_by_employee().items():
            pr = prev_rows.get(eid)
            if not (pr and pr.dates_ok and r.dates_ok):
                continue
            expected = pr.end + timedelta(days=1)
            if r.start > expected:
                days = (r.start - expected).days
                out.append(_row_finding(
                    r, "frequency", "FREQ-GAP", SEVERITY_REVIEW,
                    f"Gap between consecutive pay periods: {days} day(s) from {expected} are not "
                    f"covered. Boundaries can be legitimate (for example a new hire), so a reviewer decides.",
                    "period_start", r.start_text,
                    f"{expected} (day after prior period_end {pr.end})"))
            elif r.start < expected:
                days = (expected - r.start).days
                out.append(_row_finding(
                    r, "frequency", "FREQ-OVERLAP", SEVERITY_ERROR,
                    f"Pay period overlaps the prior period ({days} day(s) counted twice).",
                    "period_start", r.start_text,
                    f"{expected} (day after prior period_end {pr.end})"))
    return out


ALL_CHECKS = [
    ("completeness", check_completeness),
    ("uniqueness_and_references", check_uniqueness_and_references),
    ("validity", check_validity),
    ("consistency", check_consistency),
    ("period_comparison", check_period_comparison),
    ("rule_applicability", check_rule_applicability),
    ("comprehensiveness", check_comprehensiveness),
    ("frequency", check_frequency),
]
