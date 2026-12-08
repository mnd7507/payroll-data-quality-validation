"""CSV loading and file-structure validation (runs before any business check)."""
import csv
import hashlib
import os
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from .models import Finding, SEVERITY_ERROR

EMPLOYEE_COLUMNS = ["employee_id", "jurisdiction", "employment_status", "pay_basis", "currency"]
PAYROLL_COLUMNS = ["employee_id", "period_start", "period_end", "regular_hours", "overtime_hours",
                   "hourly_rate", "salary_per_period", "gross_pay", "deductions", "net_pay"]
RULE_COLUMNS = ["rule_id", "jurisdiction", "category", "effective_from", "threshold_value",
                "unit", "source_reference"]


def sha256_of(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def parse_date(text):
    """Return a date, or None if blank / not YYYY-MM-DD."""
    text = (text or "").strip()
    if not text:
        return None
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_number(text):
    """Return (value, state) where state is 'ok', 'blank' or 'bad'."""
    text = (text if text is not None else "").strip()
    if text == "":
        return None, "blank"
    try:
        return float(text), "ok"
    except ValueError:
        return None, "bad"


def parse_decimal(text):
    """Exact decimal value of a numeric cell, or None if blank, not a number, or not finite.

    Money comparisons use Decimal (v0.1.1) so that a difference of exactly the rounding tolerance
    is not pushed over it by binary floating point (0.01 can arrive as 0.010000000000218).
    """
    text = (text if text is not None else "").strip()
    if text == "":
        return None
    try:
        d = Decimal(text)
    except InvalidOperation:
        return None
    return d if d.is_finite() else None


def load_csv(path, required_columns, label):
    """Read a CSV as strings. Returns (rows, structure_findings).

    Each row dict gets '_row' = its line number in the file (header is line 1),
    so every finding can point back at the exact source record.
    """
    name = os.path.basename(path)
    findings = []

    def struct(rule, expl, field="", observed="", expected=""):
        findings.append(Finding(category="structure", rule_id=rule, severity=SEVERITY_ERROR,
                                explanation=expl, field=field, observed_value=observed,
                                expected_value_or_condition=expected, source_file=name))

    if not os.path.isfile(path):
        struct("STRUCT-FILEMISSING", f"{label} file not found: {name}")
        return [], findings
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        columns = reader.fieldnames or []
        missing = [c for c in required_columns if c not in columns]
        if missing:
            struct("STRUCT-MISSINGCOLUMN",
                   f"{label} file is missing required column(s): {', '.join(missing)}",
                   field=",".join(missing), observed=",".join(columns),
                   expected=",".join(required_columns))
            return [], findings
        rows = []
        for i, row in enumerate(reader, start=2):
            if None in row:  # more cells than headers
                struct("STRUCT-RAGGEDROW", f"{label} line {i} has more values than columns",
                       observed=str(row[None]))
                row.pop(None)
            if any(v is None for v in row.values()):  # fewer cells than headers
                struct("STRUCT-RAGGEDROW", f"{label} line {i} has fewer values than columns")
                row = {k: (v if v is not None else "") for k, v in row.items()}
            row["_row"] = i
            rows.append(row)
    if not rows:
        struct("STRUCT-EMPTYFILE", f"{label} file has a header but no data rows")
    return rows, findings
