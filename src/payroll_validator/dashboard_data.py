"""Everything the dashboard shows, as plain functions over the review database.

Kept free of any UI library so it can be tested without Streamlit.
"""
import csv
import hashlib
import io
import json
import os
import re

NO_JURISDICTION = "(none)"
NO_PERIOD = "(not period-specific)"
SEVERITY_ORDER = {"error": 0, "review": 1}

FINDING_BASE_SQL = """
SELECT f.*, COALESCE(c.status, 'Open') AS review_status, c.reviewer AS last_reviewer,
       c.note AS last_note, c.created_at AS last_reviewed_at
FROM findings f LEFT JOIN current_review c ON c.finding_id = f.finding_id
"""


PAYROLL_FILE = re.compile(r"payroll_(\d{4}-\d{2}-\d{2})_to_(\d{4}-\d{2}-\d{2})\.csv$")


def period_label(row):
    """Pay period a finding belongs to. A payroll finding belongs to the period of the file it
    came from (even when the row's own dates are the defect); other findings use their nominal
    period if they have one."""
    m = PAYROLL_FILE.search(row["source_file"] or "")
    if m:
        return f"{m.group(1)} to {m.group(2)}"
    if row["period_start"] and row["period_end"]:
        return f"{row['period_start']} to {row['period_end']}"
    return NO_PERIOD


def jurisdiction_label(row):
    return row["jurisdiction"] or NO_JURISDICTION


def list_runs(conn):
    return [dict(r) for r in conn.execute("SELECT * FROM runs ORDER BY imported_at DESC, run_id DESC")]


def get_run(conn, run_id):
    row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
    return dict(row) if row else None


def query_findings(conn, run_id, severity=None, dimension=None, jurisdiction=None, period=None,
                   status=None, text=None):
    """Findings of one run, with current review status, filtered. Errors sort first."""
    out = []
    for r in conn.execute(FINDING_BASE_SQL + " WHERE f.run_id = ?", (run_id,)):
        d = dict(r)
        d["jurisdiction_label"] = jurisdiction_label(d)
        d["period_label"] = period_label(d)
        out.append(d)
    def keep(d):
        if severity and d["severity"] != severity: return False
        if dimension and d["dimension"] != dimension: return False
        if jurisdiction and d["jurisdiction_label"] != jurisdiction: return False
        if period and d["period_label"] != period: return False
        if status and d["review_status"] != status: return False
        if text:
            hay = " ".join(str(d[k]) for k in ("finding_id", "employee_id", "rule_id", "explanation",
                                                 "field", "observed_value")).lower()
            if text.strip().lower() not in hay: return False
        return True
    out = [d for d in out if keep(d)]
    out.sort(key=lambda d: (SEVERITY_ORDER.get(d["severity"], 9), d["employee_id"], d["rule_id"], d["finding_id"]))
    return out


def _count(rows, key):
    counts = {}
    for r in rows:
        counts[r[key]] = counts.get(r[key], 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


def summarize(conn, run_id):
    """Totals by severity, jurisdiction, pay period, dimension and review status."""
    rows = query_findings(conn, run_id)
    return {
        "total": len(rows),
        "by_severity": _count(rows, "severity"),
        "by_jurisdiction": _count(rows, "jurisdiction_label"),
        "by_period": _count(rows, "period_label"),
        "by_dimension": _count(rows, "dimension"),
        "by_status": _count(rows, "review_status"),
    }


SEVERITY_LABELS = {"error": "Rule violation", "review": "Needs review"}


def severity_label(value):
    """Display name for a stored severity value (the stored values stay 'error' / 'review')."""
    return SEVERITY_LABELS.get(value, value)


def _with_previous_status(events):
    """Add previous_status / new_status to events of ONE finding, oldest first (first change is from Open)."""
    prev = "Open"
    out = []
    for e in events:
        e = dict(e)
        e["previous_status"], e["new_status"] = prev, e["status"]
        prev = e["status"]
        out.append(e)
    return out


def run_totals(conn, run_id):
    """Records checked and records with issues for one run (brief, section 5).

    Records checked = every data row in every input file of the run (from the run manifest).
    Records with issues = distinct source rows cited by at least one finding, so a duplicate group
    cited as 'lines 2; 107' counts both rows once each, and two findings on one row count that row once.
    """
    by_file = {i["file"]: i["rows"] for i in _inputs(conn, run_id)}
    cited = set()
    employees = set()
    for r in conn.execute("SELECT employee_id, source_file, source_row FROM findings WHERE run_id = ?", (run_id,)):
        if r["employee_id"]:
            employees.add(r["employee_id"])
        for part in str(r["source_row"] or "").split(";"):
            part = part.strip()
            if part.isdigit() and r["source_file"]:
                cited.add((r["source_file"], int(part)))
    checked = sum(by_file.values())
    return {"records_checked": checked, "records_by_file": by_file, "records_with_issues": len(cited),
            "issue_rate": round(len(cited) / checked, 4) if checked else None,
            "employees_with_findings": len(employees)}


def finding_history(conn, finding_id):
    rows = conn.execute(
        "SELECT e.*, f.run_id FROM review_events e JOIN findings f ON f.finding_id = e.finding_id "
        "WHERE e.finding_id = ? ORDER BY e.event_id", (finding_id,))
    return _with_previous_status(rows)


def get_finding(conn, finding_id):
    row = conn.execute(FINDING_BASE_SQL + " WHERE f.finding_id = ?", (finding_id,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["jurisdiction_label"] = jurisdiction_label(d)
    d["period_label"] = period_label(d)
    return d


# ---------------------------------------------------------------- source files
def _inputs(conn, run_id):
    run = get_run(conn, run_id)
    return json.loads(run["inputs_json"]) if run else []


def _read_csv_lines(path):
    """Return {line_number: row_dict}. Line 1 is the header, as in the engine."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        return {i: dict(r) for i, r in enumerate(reader, start=2)}


def source_records(conn, finding):
    """The original source rows a finding cites (read-only), or a note if unavailable."""
    inputs = {i["file"]: i for i in _inputs(conn, finding["run_id"])}
    inp = inputs.get(finding["source_file"])
    if not inp or not os.path.isfile(inp.get("path", "")):
        return {"available": False, "note": f"Source file {finding['source_file']} is not available "
                                              "at its recorded location.", "rows": []}
    lines = _read_csv_lines(inp["path"])
    rows = []
    for part in str(finding["source_row"]).split(";"):
        part = part.strip()
        if part.isdigit() and int(part) in lines:
            rows.append({"line": int(part), **lines[int(part)]})
    return {"available": True, "file": finding["source_file"], "rows": rows, "note": ""}


def employee_ids(conn, run_id):
    for i in _inputs(conn, run_id):
        if i["role"] == "employee_master" and os.path.isfile(i.get("path", "")):
            return sorted({r.get("employee_id", "") for r in _read_csv_lines(i["path"]).values()} - {""})
    return []


def employee_lookup(conn, run_id, employee_id):
    """Everything known about one employee in a run: source rows and findings."""
    employee_id = (employee_id or "").strip()
    master, payroll = [], []
    for i in _inputs(conn, run_id):
        if not os.path.isfile(i.get("path", "")):
            continue
        lines = _read_csv_lines(i["path"])
        hits = [{"line": n, **r} for n, r in lines.items() if (r.get("employee_id") or "").strip() == employee_id]
        if i["role"] == "employee_master":
            master += hits
        elif i["role"] == "payroll":
            payroll += [{"file": i["file"], **h} for h in hits]
    findings = [f for f in query_findings(conn, run_id) if f["employee_id"] == employee_id]
    if findings:
        verdict = "flagged"
    elif master or payroll:
        verdict = "clean"
    else:
        verdict = "not found"
    return {"employee_id": employee_id, "master": master, "payroll": payroll,
            "findings": findings, "verdict": verdict}


def clean_employee_ids(conn, run_id, limit=5):
    flagged = {f["employee_id"] for f in query_findings(conn, run_id)}
    return [e for e in employee_ids(conn, run_id) if e not in flagged][:limit]


def verify_sources(conn, run_id):
    """Recompute each source file's SHA-256 and compare with the fingerprint saved at run time."""
    results = []
    for i in _inputs(conn, run_id):
        path = i.get("path", "")
        if not os.path.isfile(path):
            results.append({"file": i["file"], "result": "missing", "expected": i["sha256"], "actual": ""})
            continue
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        results.append({"file": i["file"], "result": "unchanged" if h.hexdigest() == i["sha256"] else "CHANGED",
                        "expected": i["sha256"], "actual": h.hexdigest()})
    return results


# --------------------------------------------------------------------- exports
def _csv_text(fieldnames, rows):
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=fieldnames, extrasaction="ignore", lineterminator="\n")
    w.writeheader()
    w.writerows(rows)
    return buf.getvalue()


FINDING_EXPORT_COLUMNS = ["finding_id", "run_id", "severity", "severity_label", "dimension", "category", "rule_id",
                          "employee_id", "jurisdiction", "period_start", "period_end", "field",
                          "observed_value", "expected_value_or_condition", "explanation",
                          "source_file", "source_row", "review_status", "last_reviewer",
                          "last_note", "last_reviewed_at"]


def export_findings_csv(conn, run_id, **filters):
    """All findings of the selected run (or the filtered subset) with their current review status."""
    rows = [{**f, "severity_label": severity_label(f["severity"])}
            for f in query_findings(conn, run_id, **filters)]
    return _csv_text(FINDING_EXPORT_COLUMNS, rows)


def export_audit_history_csv(conn, run_id):
    """Every review decision of the run, oldest first, with previous and new status per finding."""
    events = [dict(r) for r in conn.execute(
        "SELECT e.event_id, f.run_id, e.finding_id, f.employee_id, f.rule_id, f.severity, e.status, "
        "e.reviewer, e.note, e.created_at "
        "FROM review_events e JOIN findings f ON f.finding_id = e.finding_id "
        "WHERE f.run_id = ? ORDER BY e.event_id", (run_id,))]
    prev, rows = {}, []
    for e in events:
        e["previous_status"] = prev.get(e["finding_id"], "Open")
        e["new_status"] = e["status"]
        prev[e["finding_id"]] = e["status"]
        e["severity"] = severity_label(e["severity"])
        rows.append(e)
    return _csv_text(["event_id", "run_id", "finding_id", "employee_id", "rule_id", "severity",
                      "previous_status", "new_status", "reviewer", "note", "created_at"], rows)


def export_run_summary_csv(conn, run_id):
    run = get_run(conn, run_id)
    s = summarize(conn, run_id)
    rows = [{"section": "run", "item": "run_id", "value": run_id},
            {"section": "run", "item": "run_status", "value": run["status"]},
            {"section": "run", "item": "started_at", "value": run["started_at"]},
            {"section": "run", "item": "engine_version", "value": run["engine_version"]},
            {"section": "totals", "item": "findings", "value": s["total"]}]
    t = run_totals(conn, run_id)
    rows += [{"section": "totals", "item": "records_checked", "value": t["records_checked"]},
             {"section": "totals", "item": "records_with_issues", "value": t["records_with_issues"]},
             {"section": "totals", "item": "employees_with_findings", "value": t["employees_with_findings"]}]
    rows += [{"section": "records_checked_by_file", "item": k, "value": v} for k, v in t["records_by_file"].items()]
    for section in ("by_severity", "by_dimension", "by_jurisdiction", "by_period", "by_status"):
        rows += [{"section": section, "item": k, "value": v} for k, v in s[section].items()]
    for k, v in json.loads(run["config_json"]).items():
        rows.append({"section": "config", "item": k, "value": v})
    return _csv_text(["section", "item", "value"], rows)
