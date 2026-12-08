import glob
import os
import shutil
import tempfile

from tests.helpers import Config, run_case  # noqa: F401  (sets sys.path)
from payroll_validator import review_store as rs
from payroll_validator.engine import run_validation

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.path.join(ROOT, "data", "synthetic")


def make_workspace(copy_inputs=True):
    """A temp folder with its own copy of the demo inputs, one validation run, and a review DB."""
    base = tempfile.mkdtemp(prefix="pv_review_")
    inputs = os.path.join(base, "inputs")
    if copy_inputs:
        shutil.copytree(DATA, inputs)
    else:
        inputs = DATA
    runs = os.path.join(base, "runs")
    res = run_validation(os.path.join(inputs, "employee_master.csv"),
                         sorted(glob.glob(os.path.join(inputs, "payroll_*.csv"))),
                         os.path.join(inputs, "rule_catalog.csv"), Config(), runs)
    db = os.path.join(base, "review.db")
    conn = rs.connect(db)
    rs.import_all_runs(conn, runs)
    return {"base": base, "inputs": inputs, "runs": runs, "db": db, "conn": conn,
            "run_id": res.run_id, "result": res}


def by_rule(conn, run_id, rule_id):
    from payroll_validator import dashboard_data as dd
    return [f for f in dd.query_findings(conn, run_id) if f["rule_id"] == rule_id]
