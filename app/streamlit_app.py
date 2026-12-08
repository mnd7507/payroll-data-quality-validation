"""Payroll validation review dashboard (Streamlit).

Run from the project folder:
    PYTHONPATH=src python3 -m streamlit run app/streamlit_app.py

All logic lives in payroll_validator.dashboard_data / review_store (tested without Streamlit);
this file only draws it. Source payroll files are read-only here.
"""
import glob
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

import streamlit as st  # noqa: E402

from payroll_validator import dashboard_data as dd  # noqa: E402
from payroll_validator.config import Config  # noqa: E402
from payroll_validator.engine import run_validation  # noqa: E402
from payroll_validator import review_store as rs  # noqa: E402

DB_PATH = os.environ.get("PAYROLL_REVIEW_DB", os.path.join(ROOT, "review", "review.db"))
RUNS_DIR = os.environ.get("PAYROLL_RUNS_DIR", os.path.join(ROOT, "runs"))
DEMO_DIR = os.path.join(ROOT, "data", "synthetic")

SEVERITY_HELP = {"error": "Rule violation: the data violates a configured rule.",
                 "review": "Needs review: unusual or ambiguous, a person must decide."}


def rerun():
    (getattr(st, "rerun", None) or st.experimental_rerun)()


STATUS_HELP = ("**Open**: not yet looked at. **In review**: someone is investigating. "
               "**Resolved**: a corrective action was taken outside this tool (the source files are not "
               "edited here); the note must name the action and the evidence or reference. "
               "**Dismissed**: no action needed; the note must explain why, with the supporting evidence.")


def sev(value):
    return dd.severity_label(value)


def bar(title, counts):
    st.caption(title)
    if counts:
        import pandas as pd
        st.bar_chart(pd.DataFrame({"findings": list(counts.values())}, index=list(counts.keys())))
    else:
        st.write("No findings.")


def run_demo_validation():
    res = run_validation(os.path.join(DEMO_DIR, "employee_master.csv"),
                         sorted(glob.glob(os.path.join(DEMO_DIR, "payroll_*.csv"))),
                         os.path.join(DEMO_DIR, "rule_catalog.csv"), Config(), RUNS_DIR)
    return res.run_id


def main():
    st.set_page_config(page_title="Payroll Validation Review", layout="wide")
    conn = rs.connect(DB_PATH)
    rs.import_all_runs(conn, RUNS_DIR)

    # ---------------------------------------------------------------- sidebar
    st.sidebar.title("Payroll validation review")
    st.sidebar.caption("Synthetic data only. Review decisions are saved in a separate database; "
                       "source payroll files are never changed.")
    reviewer = st.sidebar.text_input("Your name (required to save a decision)", key="reviewer")
    if st.sidebar.button("Run validation on the demo data"):
        run_id = run_demo_validation()
        rs.import_all_runs(conn, RUNS_DIR)
        st.sidebar.success(f"Created {run_id}")
        rerun()

    runs = dd.list_runs(conn)
    if not runs:
        st.title("Payroll validation review")
        st.info("No validation runs yet. Click 'Run validation on the demo data' in the sidebar.")
        return
    run_ids = [r["run_id"] for r in runs]
    run_id = st.sidebar.selectbox("Validation run", run_ids)
    run = dd.get_run(conn, run_id)
    st.sidebar.caption(f"Started {run['started_at']}  |  {run['finding_count']} findings  |  "
                       f"engine {run['engine_version']}")

    st.title("Payroll validation review")
    st.caption(f"Run {run_id}")
    tab_overview, tab_findings, tab_lookup, tab_export = st.tabs(
        ["Overview", "Findings and review", "Record lookup", "Export and integrity"])

    # ---------------------------------------------------------------- overview
    with tab_overview:
        s = dd.summarize(conn, run_id)
        tot = dd.run_totals(conn, run_id)
        t = st.columns(3)
        t[0].metric("Records checked", tot["records_checked"])
        t[1].metric("Records with issues", tot["records_with_issues"])
        t[2].metric("Employees with findings", tot["employees_with_findings"])
        st.caption("Records checked = every row in the employee master, payroll files and rule catalog ("
                   + "; ".join(f"{k}: {v}" for k, v in tot["records_by_file"].items())
                   + "). Records with issues = distinct source rows cited by at least one finding "
                   + (f"({tot['issue_rate'] * 100:.1f}% of records checked)." if tot["issue_rate"] is not None else "."))
        c = st.columns(6)
        c[0].metric("Total findings", s["total"])
        c[1].metric("Rule violations", s["by_severity"].get("error", 0))
        c[2].metric("Needs review", s["by_severity"].get("review", 0))
        c[3].metric("Open", s["by_status"].get("Open", 0))
        c[4].metric("In review", s["by_status"].get("In review", 0))
        c[5].metric("Resolved or dismissed",
                    s["by_status"].get("Resolved", 0) + s["by_status"].get("Dismissed", 0))
        st.caption("Status counts add up to the total: Open + In review + Resolved + Dismissed = "
                   f"{s['total']}.")
        a, b, c2 = st.columns(3)
        with a:
            bar("By severity", {sev(k): v for k, v in s["by_severity"].items()})
            bar("By review status", s["by_status"])
        with b:
            bar("By jurisdiction", s["by_jurisdiction"])
            bar("By pay period", s["by_period"])
        with c2:
            bar("By data quality dimension", s["by_dimension"])
        st.caption("Rule violation = the data violates a configured rule. Needs review = unusual or "
                   "ambiguous; a person decides whether it is a real problem.")

    # ---------------------------------------------------------------- findings
    with tab_findings:
        s = dd.summarize(conn, run_id)
        f1, f2, f3, f4, f5 = st.columns(5)
        sev_to_value = {sev(k): k for k in s["by_severity"]}
        sev_choice = f1.selectbox("Severity", ["All"] + list(sev_to_value))
        sev_value = sev_to_value.get(sev_choice)
        dim = f2.selectbox("Dimension", ["All"] + sorted(s["by_dimension"]))
        jur = f3.selectbox("Jurisdiction", ["All"] + sorted(s["by_jurisdiction"]))
        per = f4.selectbox("Pay period", ["All"] + sorted(s["by_period"]))
        sta = f5.selectbox("Review status", ["All"] + list(rs.STATUSES))
        text = st.text_input("Search (employee ID, rule, words in the explanation)")
        rows = dd.query_findings(
            conn, run_id, severity=sev_value,
            dimension=None if dim == "All" else dim,
            jurisdiction=None if jur == "All" else jur,
            period=None if per == "All" else per,
            status=None if sta == "All" else sta, text=text or None)
        st.write(f"{len(rows)} finding(s) shown")
        st.dataframe([{"Finding": r["finding_id"].split("-F")[-1], "Severity": sev(r["severity"]),
                       "Status": r["review_status"], "Employee": r["employee_id"] or "(rule catalog)",
                       "Rule": r["rule_id"], "Dimension": r["dimension"],
                       "Jurisdiction": r["jurisdiction_label"], "Period": r["period_label"]}
                      for r in rows])

        if rows:
            labels = {f"F{r['finding_id'].split('-F')[-1]}  |  {r['employee_id'] or '(rule catalog)'}  |  "
                      f"{r['rule_id']}  |  {sev(r['severity'])}": r["finding_id"]
                      for r in rows}
            choice = st.selectbox("Open a finding to see details and record a review", list(labels))
            finding = dd.get_finding(conn, labels[choice])
            st.subheader(f"{finding['rule_id']}  ({sev(finding['severity'])})")
            st.caption(SEVERITY_HELP.get(finding["severity"], ""))
            st.write(finding["explanation"])
            d1, d2, d3 = st.columns(3)
            d1.write(f"**Employee:** {finding['employee_id'] or '(rule catalog)'}")
            d1.write(f"**Dimension:** {finding['dimension']}")
            d2.write(f"**Field:** {finding['field']}")
            d2.write(f"**Observed:** {finding['observed_value']}")
            d3.write(f"**Expected:** {finding['expected_value_or_condition']}")
            d3.write(f"**Source:** {finding['source_file']}, line {finding['source_row'] or 'n/a'}")

            st.markdown("**Original source record (read-only)**")
            src = dd.source_records(conn, finding)
            if src["available"] and src["rows"]:
                st.dataframe(src["rows"])
            elif src["available"]:
                st.write("The cited record is an absent row; see the explanation above.")
            else:
                st.write(src["note"])

            st.markdown("**Review history**")
            hist = dd.finding_history(conn, finding["finding_id"])
            if hist:
                st.dataframe([{"When (UTC)": h["created_at"], "Run": h["run_id"], "Finding": h["finding_id"],
                               "Previous status": h["previous_status"], "New status": h["new_status"],
                               "Reviewer": h["reviewer"], "Note": h["note"]} for h in hist])
            else:
                st.write("No review decisions yet (status: Open).")

            st.markdown("**Record a review decision**")
            st.caption(STATUS_HELP)
            with st.form(f"review_{finding['finding_id']}"):
                new_status = st.selectbox("Status", list(rs.STATUSES),
                                          index=rs.STATUSES.index(finding["review_status"]))
                note = st.text_area(
                    "Note (required for Resolved or Dismissed)",
                    placeholder="Resolved: corrective action + evidence/reference. "
                                "Dismissed: why no action is needed + supporting evidence.")
                submitted = st.form_submit_button("Save decision")
            if submitted:
                try:
                    rs.add_review(conn, finding["finding_id"], new_status, reviewer, note)
                except rs.ReviewError as e:
                    st.error(str(e))
                else:
                    st.success("Decision saved to the review database.")
                    rerun()

    # ------------------------------------------------------------------ lookup
    with tab_lookup:
        st.write("Look up any employee to see their source records and any findings. "
                 "An employee with records and no findings has no findings under the checks run "
                 "(this does not prove the data is correct).")
        clean = dd.clean_employee_ids(conn, run_id)
        if clean:
            st.caption("Examples with no findings under the checks run: " + ", ".join(clean))
        ids = dd.employee_ids(conn, run_id)
        emp = st.selectbox("Employee ID", ids) if ids else st.text_input("Employee ID")
        if emp:
            info = dd.employee_lookup(conn, run_id, emp)
            if info["verdict"] == "clean":
                st.success(f"{emp}: no findings under the checks run.")
            elif info["verdict"] == "flagged":
                st.warning(f"{emp}: {len(info['findings'])} finding(s) in this run.")
            else:
                st.error(f"{emp} was not found in the source files.")
            st.markdown("**Employee master record**")
            if info["master"]:
                st.dataframe(info["master"])
            else:
                st.write("None.")
            st.markdown("**Payroll records**")
            if info["payroll"]:
                st.dataframe(info["payroll"])
            else:
                st.write("None.")
            if info["findings"]:
                st.markdown("**Findings**")
                st.dataframe([{"Rule": f["rule_id"], "Severity": sev(f["severity"]), "Status": f["review_status"],
                               "Explanation": f["explanation"]} for f in info["findings"]])

    # ------------------------------------------------------------------ export
    with tab_export:
        st.write("Exports always describe the selected run and include each finding's current "
                 "review status.")
        e1, e2, e3 = st.columns(3)
        e1.download_button("Download findings (CSV)", dd.export_findings_csv(conn, run_id),
                           file_name=f"{run_id}_findings.csv", mime="text/csv")
        e2.download_button("Download run summary (CSV)", dd.export_run_summary_csv(conn, run_id),
                           file_name=f"{run_id}_summary.csv", mime="text/csv")
        e3.download_button("Download audit history (CSV)", dd.export_audit_history_csv(conn, run_id),
                           file_name=f"{run_id}_audit_history.csv", mime="text/csv")
        st.markdown("**Source file integrity**")
        st.caption("Each source file's fingerprint is compared with the one saved when the run was "
                   "made. 'unchanged' confirms the current files match the inputs recorded for this run.")
        st.dataframe([{"File": r["file"], "Result": r["result"]} for r in dd.verify_sources(conn, run_id)])


main()
