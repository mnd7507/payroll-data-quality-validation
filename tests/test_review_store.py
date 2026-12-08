import csv
import json
import os
import shutil
import sqlite3
import subprocess
import sys
import unittest

from tests.review_helpers import ROOT, make_workspace
from payroll_validator import review_store as rs
from payroll_validator import dashboard_data as dd


class Import(unittest.TestCase):
    def setUp(self):
        self.w = make_workspace()
        self.conn, self.run_id = self.w["conn"], self.w["run_id"]

    def test_all_findings_imported(self):
        n = self.conn.execute("SELECT COUNT(*) FROM findings WHERE run_id=?", (self.run_id,)).fetchone()[0]
        self.assertEqual(n, len(self.w["result"].findings))
        self.assertEqual(dd.get_run(self.conn, self.run_id)["finding_count"], n)

    def test_everything_starts_open(self):
        self.assertEqual(dd.summarize(self.conn, self.run_id)["by_status"], {"Open": 15})

    def test_reimport_does_not_duplicate_or_disturb_reviews(self):
        f = dd.query_findings(self.conn, self.run_id)[0]
        rs.add_review(self.conn, f["finding_id"], "In review", "Minh")
        self.assertEqual(rs.import_all_runs(self.conn, self.w["runs"]), [])
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM findings").fetchone()[0], 15)
        self.assertEqual(dd.get_finding(self.conn, f["finding_id"])["review_status"], "In review")

    def test_inconsistent_run_is_rejected(self):
        folder = os.path.join(self.w["runs"], self.run_id)
        bad = os.path.join(self.w["base"], "bad_runs", "RUN-bad")
        shutil.copytree(folder, bad)
        with open(os.path.join(bad, "findings.csv")) as f:
            lines = f.read().splitlines()
        with open(os.path.join(bad, "findings.csv"), "w") as f:
            f.write("\n".join(lines[:-1]) + "\n")           # drop one finding
        m = json.load(open(os.path.join(bad, "run_manifest.json")))
        m["run_id"] = "RUN-bad"
        json.dump(m, open(os.path.join(bad, "run_manifest.json"), "w"))
        with self.assertRaises(rs.ReviewError):
            rs.import_run(self.conn, bad)
        self.assertIsNone(dd.get_run(self.conn, "RUN-bad"))


class Reviews(unittest.TestCase):
    def setUp(self):
        self.w = make_workspace()
        self.conn, self.run_id = self.w["conn"], self.w["run_id"]
        self.fid = dd.query_findings(self.conn, self.run_id)[0]["finding_id"]

    def test_decision_records_status_name_note_and_utc_timestamp(self):
        ev = rs.add_review(self.conn, self.fid, "Resolved", "  Minh Dang ", " fixed at source ")
        self.assertEqual((ev["status"], ev["reviewer"], ev["note"]), ("Resolved", "Minh Dang", "fixed at source"))
        self.assertTrue(ev["created_at"].endswith("+00:00"))
        f = dd.get_finding(self.conn, self.fid)
        self.assertEqual((f["review_status"], f["last_reviewer"], f["last_note"]),
                         ("Resolved", "Minh Dang", "fixed at source"))

    def test_latest_decision_wins_and_history_keeps_all(self):
        rs.add_review(self.conn, self.fid, "In review", "Minh")
        rs.add_review(self.conn, self.fid, "Dismissed", "Aditya", "valid final payment")
        rs.add_review(self.conn, self.fid, "Open", "Minh", "reopened")
        self.assertEqual(dd.get_finding(self.conn, self.fid)["review_status"], "Open")
        hist = dd.finding_history(self.conn, self.fid)
        self.assertEqual([h["status"] for h in hist], ["In review", "Dismissed", "Open"])
        self.assertEqual([h["reviewer"] for h in hist], ["Minh", "Aditya", "Minh"])

    def test_name_is_required(self):
        for name in ("", "   ", None):
            with self.assertRaises(rs.ReviewError):
                rs.add_review(self.conn, self.fid, "In review", name)
        self.assertEqual(dd.finding_history(self.conn, self.fid), [])

    def test_note_required_to_close_but_not_to_open_or_start_review(self):
        for st in ("Resolved", "Dismissed"):
            with self.assertRaises(rs.ReviewError):
                rs.add_review(self.conn, self.fid, st, "Minh", "  ")
        rs.add_review(self.conn, self.fid, "In review", "Minh")
        rs.add_review(self.conn, self.fid, "Open", "Minh")

    def test_invalid_status_and_unknown_finding_rejected(self):
        with self.assertRaises(rs.ReviewError):
            rs.add_review(self.conn, self.fid, "Approved", "Minh")
        with self.assertRaises(rs.ReviewError):
            rs.add_review(self.conn, "NOPE", "In review", "Minh")

    def test_history_is_append_only(self):
        rs.add_review(self.conn, self.fid, "In review", "Minh")
        with self.assertRaises(sqlite3.DatabaseError):
            self.conn.execute("UPDATE review_events SET status='Open'")
        with self.assertRaises(sqlite3.DatabaseError):
            self.conn.execute("DELETE FROM review_events")
        self.assertEqual(len(dd.finding_history(self.conn, self.fid)), 1)

    def test_findings_and_runs_are_immutable(self):
        for sql in ("UPDATE findings SET severity='error'", "DELETE FROM findings",
                    "UPDATE runs SET status='x'", "DELETE FROM runs"):
            with self.assertRaises(sqlite3.DatabaseError, msg=sql):
                self.conn.execute(sql)


class Persistence(unittest.TestCase):
    """Objective 3 metric: review decisions survive an app restart."""

    def test_decisions_survive_closing_and_reopening_the_database(self):
        w = make_workspace()
        fid = dd.query_findings(w["conn"], w["run_id"])[0]["finding_id"]
        rs.add_review(w["conn"], fid, "Dismissed", "Minh", "legitimate final payment")
        w["conn"].close()
        conn2 = rs.connect(w["db"])
        f = dd.get_finding(conn2, fid)
        self.assertEqual((f["review_status"], f["last_reviewer"], f["last_note"]),
                         ("Dismissed", "Minh", "legitimate final payment"))

    def test_decisions_survive_a_separate_process_restart(self):
        w = make_workspace()
        fid = dd.query_findings(w["conn"], w["run_id"])[0]["finding_id"]
        rs.add_review(w["conn"], fid, "Resolved", "Minh", "checked source record")
        w["conn"].close()
        code = ("import sys; sys.path.insert(0, %r)\n"
                "from payroll_validator import review_store as rs, dashboard_data as dd\n"
                "c = rs.connect(%r); rs.import_all_runs(c, %r)\n"
                "f = dd.get_finding(c, %r)\n"
                "print(f['review_status'], f['last_reviewer'], len(dd.finding_history(c, %r)))\n"
                % (os.path.join(ROOT, "src"), w["db"], w["runs"], fid, fid))
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True)
        self.assertEqual(out.stdout.split(), ["Resolved", "Minh", "1"])


if __name__ == "__main__":
    unittest.main()
