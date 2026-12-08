"""SQLite review store: imported run findings plus an append-only review history.

Design rules (from the project proposal and the sponsor's feedback):
  * Source payroll files are never modified. Reviews live only in this database.
  * Findings are immutable once imported; review decisions are append-only events,
    so the audit history shows every decision, who made it, and when.
  * The current status of a finding is the status of its latest event
    (Open if it has none).
"""
import csv
import json
import os
import sqlite3
from datetime import datetime, timezone

STATUSES = ("Open", "In review", "Resolved", "Dismissed")
NOTE_REQUIRED_FOR = ("Resolved", "Dismissed")   # closing a finding needs a reason

FINDING_FIELDS = ["finding_id", "run_id", "severity", "dimension", "category", "rule_id",
                  "employee_id", "jurisdiction", "period_start", "period_end", "field",
                  "observed_value", "expected_value_or_condition", "explanation",
                  "source_file", "source_row"]

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    run_id         TEXT PRIMARY KEY,
    imported_at    TEXT NOT NULL,
    status         TEXT,
    started_at     TEXT,
    finished_at    TEXT,
    engine_version TEXT,
    config_json    TEXT,
    inputs_json    TEXT,
    finding_count  INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
    finding_id TEXT PRIMARY KEY,
    run_id     TEXT NOT NULL REFERENCES runs(run_id),
    severity   TEXT NOT NULL,
    dimension  TEXT, category TEXT, rule_id TEXT,
    employee_id TEXT, jurisdiction TEXT, period_start TEXT, period_end TEXT,
    field TEXT, observed_value TEXT, expected_value_or_condition TEXT,
    explanation TEXT, source_file TEXT, source_row TEXT
);
CREATE INDEX IF NOT EXISTS idx_findings_run ON findings(run_id);
CREATE TABLE IF NOT EXISTS review_events (
    event_id   INTEGER PRIMARY KEY AUTOINCREMENT,
    finding_id TEXT NOT NULL REFERENCES findings(finding_id),
    status     TEXT NOT NULL CHECK (status IN ('Open','In review','Resolved','Dismissed')),
    reviewer   TEXT NOT NULL CHECK (length(trim(reviewer)) > 0),
    note       TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_events_finding ON review_events(finding_id);
CREATE VIEW IF NOT EXISTS current_review AS
    SELECT e.* FROM review_events e
    WHERE e.event_id = (SELECT MAX(event_id) FROM review_events WHERE finding_id = e.finding_id);

CREATE TRIGGER IF NOT EXISTS review_events_no_update BEFORE UPDATE ON review_events
    BEGIN SELECT RAISE(ABORT, 'review history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS review_events_no_delete BEFORE DELETE ON review_events
    BEGIN SELECT RAISE(ABORT, 'review history is append-only'); END;
CREATE TRIGGER IF NOT EXISTS findings_no_update BEFORE UPDATE ON findings
    BEGIN SELECT RAISE(ABORT, 'findings are immutable after import'); END;
CREATE TRIGGER IF NOT EXISTS findings_no_delete BEFORE DELETE ON findings
    BEGIN SELECT RAISE(ABORT, 'findings are immutable after import'); END;
CREATE TRIGGER IF NOT EXISTS runs_no_update BEFORE UPDATE ON runs
    BEGIN SELECT RAISE(ABORT, 'runs are immutable after import'); END;
CREATE TRIGGER IF NOT EXISTS runs_no_delete BEFORE DELETE ON runs
    BEGIN SELECT RAISE(ABORT, 'runs are immutable after import'); END;
"""


class ReviewError(ValueError):
    """Raised for invalid review input (shown to the reviewer as a message)."""


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(db_path):
    """Open (creating if needed) the review database."""
    if db_path != ":memory:":
        folder = os.path.dirname(os.path.abspath(db_path))
        os.makedirs(folder, exist_ok=True)
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(SCHEMA)
    return conn


def import_run(conn, run_dir):
    """Import one run folder (findings.csv + run_manifest.json).

    Returns (run_id, imported). Importing the same run again does nothing, so
    existing review decisions are never disturbed.
    """
    with open(os.path.join(run_dir, "run_manifest.json")) as f:
        manifest = json.load(f)
    run_id = manifest["run_id"]
    if conn.execute("SELECT 1 FROM runs WHERE run_id = ?", (run_id,)).fetchone():
        return run_id, False
    with open(os.path.join(run_dir, "findings.csv"), newline="") as f:
        rows = list(csv.DictReader(f))
    expected = manifest["finding_counts"]["total"]
    if len(rows) != expected:
        raise ReviewError(f"Run {run_id}: findings.csv has {len(rows)} rows but the manifest "
                          f"says {expected}; refusing to import an inconsistent run.")
    with conn:
        conn.execute(
            "INSERT INTO runs (run_id, imported_at, status, started_at, finished_at, engine_version,"
            " config_json, inputs_json, finding_count) VALUES (?,?,?,?,?,?,?,?,?)",
            (run_id, utc_now(), manifest.get("status"), manifest.get("started_at"),
             manifest.get("finished_at"), manifest.get("engine_version"),
             json.dumps(manifest.get("config", {})), json.dumps(manifest.get("inputs", [])),
             len(rows)))
        conn.executemany(
            f"INSERT INTO findings ({', '.join(FINDING_FIELDS)}) VALUES ({', '.join('?' * len(FINDING_FIELDS))})",
            [tuple(r.get(k, "") for k in FINDING_FIELDS) for r in rows])
    return run_id, True


def import_all_runs(conn, runs_dir):
    """Import every run folder under runs_dir that is not yet in the database."""
    imported = []
    if not os.path.isdir(runs_dir):
        return imported
    for name in sorted(os.listdir(runs_dir)):
        d = os.path.join(runs_dir, name)
        if os.path.isfile(os.path.join(d, "run_manifest.json")) and \
                os.path.isfile(os.path.join(d, "findings.csv")):
            run_id, new = import_run(conn, d)
            if new:
                imported.append(run_id)
    return imported


def add_review(conn, finding_id, status, reviewer, note="", now=None):
    """Record one review decision (append-only). Returns the stored event as a dict."""
    reviewer = (reviewer or "").strip()
    note = (note or "").strip()
    if status not in STATUSES:
        raise ReviewError(f"Status must be one of: {', '.join(STATUSES)}.")
    if not reviewer:
        raise ReviewError("Enter your name before saving a review decision.")
    if status in NOTE_REQUIRED_FOR and not note:
        raise ReviewError(f"A note explaining the decision is required to mark a finding {status}.")
    if not conn.execute("SELECT 1 FROM findings WHERE finding_id = ?", (finding_id,)).fetchone():
        raise ReviewError(f"Unknown finding: {finding_id}")
    ts = now or utc_now()
    with conn:
        cur = conn.execute(
            "INSERT INTO review_events (finding_id, status, reviewer, note, created_at) VALUES (?,?,?,?,?)",
            (finding_id, status, reviewer, note, ts))
    return {"event_id": cur.lastrowid, "finding_id": finding_id, "status": status,
            "reviewer": reviewer, "note": note, "created_at": ts}
