"""Run one engine version on a folder of inputs and print the run id as JSON.

  python3 -I evaluation/run_engine.py --version 0.1.0|0.1.1 --inputs DIR --out DIR

Each engine version is a separate copy of the package named payroll_validator (releases/v0.1.0/src for the
original, src for the live one), so it runs in its own process; two versions are never imported together.
"""
import argparse
import glob
import json
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ap = argparse.ArgumentParser()
ap.add_argument("--version", required=True)
ap.add_argument("--inputs", required=True)
ap.add_argument("--out", required=True)
a = ap.parse_args()
src = os.path.join(ROOT, "releases", "v" + a.version, "src") if a.version == "0.1.0" else os.path.join(ROOT, "src")
sys.path.insert(0, src)

from payroll_validator import __version__                     # noqa: E402
from payroll_validator.config import Config                    # noqa: E402
from payroll_validator.engine import run_validation            # noqa: E402

if __version__ != a.version:
    sys.exit(f"expected engine {a.version} but found {__version__} at {src}")
res = run_validation(os.path.join(a.inputs, "employee_master.csv"),
                     sorted(glob.glob(os.path.join(a.inputs, "payroll_*.csv"))),
                     os.path.join(a.inputs, "rule_catalog.csv"), Config(), a.out)
print(json.dumps({"run_id": res.run_id, "engine_version": __version__}))
