"""Score validation findings against an answer key (Objective 4).

Matching rule (from the proposal): a finding matches an injected fault when employee ID and rule ID
are equal. Faults with no employee (rule catalog rows) match on rule ID alone (employee ID blank).

Two matching modes
  original      (employee_id, rule_id)                                   used for the official v0.1.0 result
  period-aware  (employee_id, rule_id, period_start, period_end)         added after sponsor review (Dec 2026)
In period-aware mode a finding can only match a fault in the same pay period, so a finding from one period
can never be credited to a fault injected in another. Payroll record identity is employee ID plus pay period
(the payroll key in the brief); employee master faults have a blank period and match on employee ID; rule
catalog faults have a blank employee ID and match on rule ID. Dates are normalised (2026-10-16 and
10/16/2026 are the same date); anything that is not a date is compared as written, because the faulty
row's own text is what the finding reports.

Definitions
  TP   distinct injected faults matched by at least one finding
  FN   injected faults with no matching finding (missed)
  FP   findings that match no injected fault, plus repeat findings for an already-matched fault
  precision = matched findings / all findings        recall = TP / injected faults
Rule violations (severity "error") and review alerts (severity "review") are scored separately:
a finding counts as correct in its own class only when the fault's expected classification agrees.
"""
import csv
from collections import defaultdict
from datetime import datetime

CLASS_OF_SEVERITY = {"error": "rule violation", "review": "review alert"}


def read_csv(path):
    with open(path, newline="") as f:
        return list(csv.DictReader(f))


def ratio(num, den):
    return round(num / den, 4) if den else None


def _norm_date(text):
    text = (text or "").strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y"):
        try:
            return datetime.strptime(text, fmt).date().isoformat()
        except ValueError:
            pass
    return text


def _key(row, period_aware=False):
    k = ((row.get("employee_id") or "").strip(), (row.get("rule_id") or "").strip())
    if period_aware:
        k += (_norm_date(row.get("period_start")), _norm_date(row.get("period_end")))
    return k


def match_findings(findings, faults, period_aware=False):
    """Return (outcomes, missed). Each outcome describes one finding."""
    by_key = defaultdict(list)
    for f in faults:
        by_key[_key(f, period_aware)].append(f)
    claimed = set()
    outcomes = []
    for fd in findings:
        k = _key(fd, period_aware)
        cands = by_key.get(k, [])
        free = [c for c in cands if c["issue_id"] not in claimed]
        fault = (free or cands or [None])[0]
        o = {"finding_id": fd["finding_id"], "employee_id": fd["employee_id"], "rule_id": fd["rule_id"],
             "severity": fd["severity"], "dimension": fd["dimension"], "outcome": "FP", "issue_id": "",
             "period_start": fd.get("period_start", ""), "period_end": fd.get("period_end", ""),
             "classification_ok": ""}
        if fault is not None:
            o["issue_id"] = fault["issue_id"]
            o["outcome"] = "TP" if fault["issue_id"] not in claimed else "DUPLICATE"
            o["classification_ok"] = CLASS_OF_SEVERITY.get(fd["severity"]) == fault["expected_classification"]
            claimed.add(fault["issue_id"])
        outcomes.append(o)
    missed = [f for f in faults if f["issue_id"] not in claimed]
    return outcomes, missed


def _prf(tp, findings_n, faults_n):
    return {"true_positives": tp, "findings": findings_n, "faults": faults_n,
            "false_positives": findings_n - tp, "missed": faults_n - tp,
            "precision": ratio(tp, findings_n), "recall": ratio(tp, faults_n)}


def score(findings, faults, controls, master_ids, period_aware=False):
    outcomes, missed = match_findings(findings, faults, period_aware)
    fault_by_id = {f["issue_id"]: f for f in faults}
    tp_rows = [o for o in outcomes if o["outcome"] == "TP"]

    def correct(o):                               # detected AND classified (violation vs alert) correctly
        return o["outcome"] == "TP" and o["classification_ok"] is True

    result = {"matching": "period-aware" if period_aware else "original"}
    result["overall"] = _prf(len(tp_rows), len(findings), len(faults))
    in_scope = [f for f in faults if f["scope"] == "in_scope"]
    tp_in = [o for o in tp_rows if fault_by_id[o["issue_id"]]["scope"] == "in_scope"]
    result["in_scope_faults"] = {"faults": len(in_scope), "found": len(tp_in), "missed": len(in_scope) - len(tp_in),
                                 "recall": ratio(len(tp_in), len(in_scope))}
    out = [f for f in faults if f["scope"] == "out_of_scope"]
    tp_out = [o for o in tp_rows if fault_by_id[o["issue_id"]]["scope"] == "out_of_scope"]
    result["out_of_scope_faults"] = {"faults": len(out), "found": len(tp_out), "missed": len(out) - len(tp_out),
                                     "recall": ratio(len(tp_out), len(out))}

    # --- rule violations and review alerts, scored separately ----------------------------------
    classes = {}
    for sev, cls in CLASS_OF_SEVERITY.items():
        f_n = sum(1 for f in findings if f["severity"] == sev)
        truth = [f for f in faults if f["expected_classification"] == cls]
        tp = sum(1 for o in outcomes if o["severity"] == sev and correct(o))
        # wrong-class matches: detected but with the other severity
        wrong = sum(1 for o in outcomes if o["severity"] == sev and o["outcome"] == "TP" and not o["classification_ok"])
        d = _prf(tp, f_n, len(truth))
        d["detected_but_wrong_class"] = wrong
        classes[cls] = d
    result["by_classification"] = classes

    # --- by dimension and by rule ----------------------------------------------------------------
    dims = sorted({f["dimension"] for f in faults} | {fd["dimension"] for fd in findings})
    by_dim = {}
    for d in dims:
        f_n = sum(1 for fd in findings if fd["dimension"] == d)
        t_n = sum(1 for f in faults if f["dimension"] == d)
        tp = sum(1 for o in tp_rows if fault_by_id[o["issue_id"]]["dimension"] == d)
        by_dim[d] = _prf(tp, f_n, t_n)
    result["by_dimension"] = by_dim

    rules = sorted({f["rule_id"] for f in faults} | {fd["rule_id"] for fd in findings})
    by_rule = {}
    for r in rules:
        f_n = sum(1 for fd in findings if fd["rule_id"] == r)
        t_n = sum(1 for f in faults if f["rule_id"] == r)
        tp = sum(1 for o in tp_rows if fault_by_id[o["issue_id"]]["rule_id"] == r)
        by_rule[r] = _prf(tp, f_n, t_n)
    result["by_rule"] = by_rule

    # --- false alarms on valid records ------------------------------------------------------------
    flagged_emps = defaultdict(list)
    for o in outcomes:
        if o["outcome"] == "FP":
            flagged_emps[o["employee_id"]].append(o)
    ctrl_by_emp = {c["employee_id"]: c for c in controls}
    fault_emps = {f["employee_id"].lower() for f in faults if f["employee_id"]}
    control_stats = defaultdict(lambda: {"records": 0, "flagged": 0})
    for c in controls:
        s = control_stats[c["kind"]]
        s["records"] += 1
        s["flagged"] += 1 if c["employee_id"] in flagged_emps else 0
    result["controls_by_kind"] = {k: dict(v, flag_rate=ratio(v["flagged"], v["records"]))
                                  for k, v in sorted(control_stats.items())}
    clean = [e for e in master_ids if e.lower() not in fault_emps and e not in ctrl_by_emp]
    clean_flagged = [e for e in clean if e in flagged_emps]
    result["clean_records"] = {"records": len(clean), "flagged": len(clean_flagged),
                               "false_alarm_rate": ratio(len(clean_flagged), len(clean))}
    unusual_ok = {c["employee_id"] for c in controls if c["kind"] == "unusual_valid"}
    lenient_fp = sum(1 for o in outcomes if o["outcome"] == "FP" and o["employee_id"] not in unusual_ok)
    result["review_alert_precision_lenient"] = {
        "note": "alerts on unusual-but-valid records are accepted as correct by design",
        "alerts": classes["review alert"]["findings"],
        "false_alerts_after_leniency": sum(1 for o in outcomes if o["outcome"] == "FP" and o["severity"] == "review"
                                           and o["employee_id"] not in unusual_ok),
    }
    la = result["review_alert_precision_lenient"]
    la["precision"] = ratio(la["alerts"] - la["false_alerts_after_leniency"], la["alerts"])
    result["lenient_total_false_positives"] = lenient_fp

    # --- detail lists for the report ---------------------------------------------------------------
    for o in outcomes:
        c = ctrl_by_emp.get(o["employee_id"])
        o["control_kind"] = c["kind"] if c else ""
    result["outcomes"] = outcomes
    result["missed"] = missed
    return result
