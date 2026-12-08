import argparse
import glob
import os
import sys

from .config import Config
from .engine import run_validation

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="payroll_validator",
                                 description="Pre-payroll data quality validation (synthetic data).")
    ap.add_argument("--demo", action="store_true", help="validate the bundled synthetic dataset")
    ap.add_argument("--employees")
    ap.add_argument("--payroll", nargs="+", help="payroll CSVs in chronological order")
    ap.add_argument("--rules")
    ap.add_argument("--config", help="JSON file overriding rounding_tolerance, period_change_threshold, ...")
    ap.add_argument("--out", default=os.path.join(ROOT, "runs"))
    a = ap.parse_args(argv)
    if a.demo:
        d = os.path.join(ROOT, "data", "synthetic")
        a.employees = os.path.join(d, "employee_master.csv")
        a.payroll = sorted(glob.glob(os.path.join(d, "payroll_*.csv")))
        a.rules = os.path.join(d, "rule_catalog.csv")
    if not (a.employees and a.payroll and a.rules):
        ap.error("give --demo, or --employees, --payroll and --rules")
    cfg = Config.from_json(a.config) if a.config else Config()
    res = run_validation(a.employees, a.payroll, a.rules, cfg, a.out)
    m = res.manifest
    print(f"Run {res.run_id}: {m['status']}, {m['finding_counts']['total']} findings")
    for k, v in sorted(m["finding_counts"]["by_dimension"].items()):
        print(f"  {k:<20} {v}")
    print(f"Saved to {res.output_dir}")
    return 0 if m["status"] == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
