import csv
import io
import os
import unittest

from tests.review_helpers import make_workspace
from payroll_validator import review_store as rs
from payroll_validator import dashboard_data as dd


def rows(text):
    return list(csv.DictReader(io.StringIO(text)))


class Dashboard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.w = make_workspace()
        cls.conn, cls.run_id = cls.w["conn"], cls.w["run_id"]

    def test_totals_by_severity_jurisdiction_period(self):
        s = dd.summarize(self.conn, self.run_id)
        self.assertEqual(s["total"], 15)
        self.assertEqual(s["by_severity"], {"error": 9, "review": 6})
        for key in ("by_jurisdiction", "by_period", "by_dimension", "by_status"):
            self.assertEqual(sum(s[key].values()), 15, key)
        self.assertTrue(any("2026-10" in p for p in s["by_period"]))

    def test_records_checked_and_records_with_issues(self):
        t = dd.run_totals(self.conn, self.run_id)
        import csv as _csv
        expected = 0
        for name in ("employee_master.csv", "payroll_2026-10-01_to_2026-10-15.csv",
                     "payroll_2026-10-16_to_2026-10-31.csv", "rule_catalog.csv"):
            with open(os.path.join(self.w["inputs"], name), newline="") as f:
                expected += sum(1 for _ in _csv.DictReader(f))
        self.assertEqual(t["records_checked"], expected)
        self.assertEqual(sum(t["records_by_file"].values()), expected)
        # the duplicate finding cites two rows (2; 107) and counts both; no row is counted twice
        self.assertGreaterEqual(t["records_with_issues"], 14)
        self.assertLessEqual(t["records_with_issues"], 16)
        self.assertGreaterEqual(t["employees_with_findings"], 13)
        self.assertLess(t["records_with_issues"], t["records_checked"])
        self.assertEqual(t["issue_rate"], round(t["records_with_issues"] / expected, 4))

    def test_records_with_issues_counts_each_row_once(self):
        # no two findings should double count: distinct (file, line) pairs are at most the cited lines
        t = dd.run_totals(self.conn, self.run_id)
        cited = set()
        for f in dd.query_findings(self.conn, self.run_id):
            for part in str(f["source_row"] or "").split(";"):
                if part.strip().isdigit():
                    cited.add((f["source_file"], int(part)))
        self.assertEqual(t["records_with_issues"], len(cited))

    def test_filters_narrow_results(self):
        errs = dd.query_findings(self.conn, self.run_id, severity="error")
        self.assertEqual(len(errs), 9)
        self.assertTrue(all(f["severity"] == "error" for f in errs))
        j = next(iter(dd.summarize(self.conn, self.run_id)["by_jurisdiction"]))
        got = dd.query_findings(self.conn, self.run_id, jurisdiction=j)
        self.assertTrue(got and all(dd.jurisdiction_label(f) == j for f in got))
        emp = dd.query_findings(self.conn, self.run_id)[0]["employee_id"]
        got = dd.query_findings(self.conn, self.run_id, text=emp)
        self.assertTrue(got and all(emp in str(dict(f)) for f in got))
        self.assertEqual(dd.query_findings(self.conn, self.run_id, severity="error", status="Resolved"), [])

    def test_status_filter_follows_reviews(self):
        f = dd.query_findings(self.conn, self.run_id)[-1]
        w = make_workspace()
        g = dd.query_findings(w["conn"], w["run_id"])[-1]
        rs.add_review(w["conn"], g["finding_id"], "In review", "Minh")
        got = dd.query_findings(w["conn"], w["run_id"], status="In review")
        self.assertEqual([x["finding_id"] for x in got], [g["finding_id"]])
        self.assertEqual(dd.summarize(w["conn"], w["run_id"])["by_status"], {"Open": 14, "In review": 1})

    def test_source_rows_come_from_original_file(self):
        for f in dd.query_findings(self.conn, self.run_id):
            if not f["source_row"] or not f["source_file"]:
                continue
            src = dd.source_records(self.conn, f)
            self.assertTrue(src["available"])
            self.assertTrue(src["rows"], f["rule_id"])
            for r in src["rows"]:
                if "employee_id" in r and f["employee_id"]:
                    self.assertEqual(r["employee_id"], f["employee_id"])

    def test_clean_and_flagged_lookup(self):
        clean = dd.clean_employee_ids(self.conn, self.run_id)
        self.assertTrue(clean)
        r = dd.employee_lookup(self.conn, self.run_id, clean[0])
        self.assertEqual((r["verdict"], r["findings"]), ("clean", []))
        self.assertTrue(r["master"])
        flagged = dd.query_findings(self.conn, self.run_id)[0]["employee_id"]
        self.assertEqual(dd.employee_lookup(self.conn, self.run_id, flagged)["verdict"], "flagged")
        self.assertEqual(dd.employee_lookup(self.conn, self.run_id, "EMP-DOES-NOT-EXIST")["verdict"], "not found")

    def test_findings_export_matches_selected_run(self):
        got = rows(dd.export_findings_csv(self.conn, self.run_id))
        self.assertEqual(len(got), 15)
        self.assertEqual({r["finding_id"] for r in got},
                         {f["finding_id"] for f in dd.query_findings(self.conn, self.run_id)})
        with open(os.path.join(self.w["runs"], self.run_id, "findings.csv")) as f:
            engine_rows = list(csv.DictReader(f))
        self.assertEqual(sorted((r["employee_id"], r["rule_id"]) for r in got),
                         sorted((r["employee_id"], r["rule_id"]) for r in engine_rows))

    def test_filtered_export_matches_filter(self):
        got = rows(dd.export_findings_csv(self.conn, self.run_id, severity="review"))
        self.assertEqual(len(got), 6)
        self.assertEqual({r["severity"] for r in got}, {"review"})

    def test_run_summary_export_totals(self):
        got = rows(dd.export_run_summary_csv(self.conn, self.run_id))
        lookup = {(r["section"], r["item"]): r["value"] for r in got}
        self.assertEqual(lookup[("run", "run_id")], self.run_id)
        self.assertEqual(lookup[("totals", "findings")], "15")
        self.assertEqual(int(lookup[("totals", "records_checked")]), dd.run_totals(self.conn, self.run_id)["records_checked"])
        self.assertIn(("totals", "records_with_issues"), lookup)
        self.assertEqual(lookup[("by_severity", "error")], "9")
        self.assertEqual(lookup[("by_severity", "review")], "6")

    def test_audit_history_export_has_reviewer_status_note(self):
        w = make_workspace()
        f = dd.query_findings(w["conn"], w["run_id"])[0]
        rs.add_review(w["conn"], f["finding_id"], "Dismissed", "Minh", "valid final payment")
        got = rows(dd.export_audit_history_csv(w["conn"], w["run_id"]))
        self.assertEqual(len(got), 1)
        self.assertEqual((got[0]["new_status"], got[0]["reviewer"], got[0]["note"]),
                         ("Dismissed", "Minh", "valid final payment"))
        self.assertTrue(got[0]["created_at"])
        self.assertEqual((got[0]["run_id"], got[0]["finding_id"]), (w["run_id"], f["finding_id"]))

    def test_audit_history_keeps_every_change_with_previous_status(self):
        w = make_workspace()
        a, b = dd.query_findings(w["conn"], w["run_id"])[:2]
        rs.add_review(w["conn"], a["finding_id"], "In review", "Minh")
        rs.add_review(w["conn"], b["finding_id"], "Dismissed", "Minh", "ok")
        rs.add_review(w["conn"], a["finding_id"], "Resolved", "Aditya", "fixed; see ticket 1")
        rs.add_review(w["conn"], a["finding_id"], "Open", "Minh", "reopened")
        got = rows(dd.export_audit_history_csv(w["conn"], w["run_id"]))
        mine = [(r["previous_status"], r["new_status"]) for r in got if r["finding_id"] == a["finding_id"]]
        self.assertEqual(mine, [("Open", "In review"), ("In review", "Resolved"), ("Resolved", "Open")])
        other = [(r["previous_status"], r["new_status"]) for r in got if r["finding_id"] == b["finding_id"]]
        self.assertEqual(other, [("Open", "Dismissed")])
        self.assertEqual(len(got), 4)
        hist = dd.finding_history(w["conn"], a["finding_id"])
        self.assertEqual([(h["previous_status"], h["new_status"]) for h in hist], mine)

    def test_severity_display_labels(self):
        self.assertEqual(dd.severity_label("error"), "Rule violation")
        self.assertEqual(dd.severity_label("review"), "Needs review")
        got = rows(dd.export_findings_csv(self.conn, self.run_id))
        self.assertEqual({(r["severity"], r["severity_label"]) for r in got},
                         {("error", "Rule violation"), ("review", "Needs review")})


class SourceIntegrity(unittest.TestCase):
    def test_reviews_never_change_source_files(self):
        w = make_workspace()
        before = {r["file"]: r["actual"] for r in dd.verify_sources(w["conn"], w["run_id"])}
        for f in dd.query_findings(w["conn"], w["run_id"]):
            rs.add_review(w["conn"], f["finding_id"], "Dismissed", "Minh", "test")
        after = dd.verify_sources(w["conn"], w["run_id"])
        self.assertTrue(all(r["result"] == "unchanged" for r in after))
        self.assertEqual({r["file"]: r["actual"] for r in after}, before)

    def test_changed_and_missing_sources_are_detected(self):
        w = make_workspace()
        pay = os.path.join(w["inputs"], "payroll_2026-10-01_to_2026-10-15.csv")
        with open(pay, "a") as f:
            f.write("\n")
        os.remove(os.path.join(w["inputs"], "employee_master.csv"))
        res = {r["file"]: r["result"] for r in dd.verify_sources(w["conn"], w["run_id"])}
        self.assertEqual(res["payroll_2026-10-01_to_2026-10-15.csv"], "CHANGED")
        self.assertEqual(res["employee_master.csv"], "missing")
        src = dd.source_records(w["conn"], {"run_id": w["run_id"], "source_file": "employee_master.csv",
                                            "source_row": "2"})
        self.assertFalse(src["available"])


if __name__ == "__main__":
    unittest.main()
