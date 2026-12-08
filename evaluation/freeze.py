"""Freeze the validation rules and thresholds before an evaluation.

  python3 evaluation/freeze.py create [version]   write the frozen record (once, before evaluating)
  python3 evaluation/freeze.py verify [version]   exit non-zero if any frozen file or threshold changed

Versions
  0.1.0  the original engine used for the official Objective 4 evaluation. It lives, unchanged, in
         releases/v0.1.0/ and is checked against evaluation/frozen_rules.json (never rewritten).
  0.1.1  the live engine in src/ after the sponsor-review fixes. Checked against
         evaluation/frozen_rules_v0.1.1.json.
Default version: the live engine.

A record holds the engine version, every configurable threshold, and a SHA-256 of each file that decides
what the engine flags. An evaluation refuses to run if verify fails, so results always describe exactly the
rules that were frozen.
"""
import hashlib
import json
import os
import re
import sys
from datetime import datetime, timezone

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))

from payroll_validator import __version__ as LIVE_VERSION   # noqa: E402
from payroll_validator.config import Config                   # noqa: E402

RECORDS = {"0.1.0": {"record": "evaluation/frozen_rules.json", "base": "releases/v0.1.0"},
           "0.1.1": {"record": "evaluation/frozen_rules_v0.1.1.json", "base": ""}}
FROZEN_FILES = ["src/payroll_validator/checks.py", "src/payroll_validator/context.py",
                "src/payroll_validator/config.py", "src/payroll_validator/loader.py",
                "src/payroll_validator/models.py", "src/payroll_validator/engine.py",
                "src/payroll_validator/check_catalog.py", "docs/check_catalog.csv"]
FROZEN_PATH = os.path.join(ROOT, RECORDS["0.1.0"]["record"])     # kept for older scripts: the original record


def record_path(version):
    return os.path.join(ROOT, RECORDS[version]["record"])


def sha(version, path):
    with open(os.path.join(ROOT, RECORDS[version]["base"], path), "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def engine_version_of(version):
    if version == LIVE_VERSION:
        return LIVE_VERSION
    text = open(os.path.join(ROOT, RECORDS[version]["base"], "src/payroll_validator/__init__.py")).read()
    return re.search(r'__version__\s*=\s*"([^"]+)"', text).group(1)


def snapshot(version):
    rec = {"engine_version": engine_version_of(version),
           "file_sha256": {p: sha(version, p) for p in FROZEN_FILES}}
    if version == LIVE_VERSION:                      # thresholds of the live engine; archives are covered by config.py's hash
        rec["config"] = json.loads(json.dumps(Config().to_dict()))
    return rec


def create(version=LIVE_VERSION):
    path = record_path(version)
    if os.path.exists(path):
        sys.exit(f"{os.path.basename(path)} already exists; these rules are frozen. Delete it only on purpose.")
    if version != LIVE_VERSION:
        sys.exit("Only the live engine can be frozen; the archived version is already frozen.")
    rec = snapshot(version)
    rec["frozen_at_utc"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    rec["supersedes"] = "0.1.0"
    rec["statement"] = ("Rules and thresholds frozen after the sponsor-review fixes (blank payroll employee ID check, "
                        "exact decimal comparison of the rounding tolerance) and before the v0.1.1 evaluation runs. "
                        "eval_set_v1 had already been used to evaluate v0.1.0 and to find these defects, so any run on "
                        "it is a rerun on already seen data. No check, threshold or tolerance is changed after this "
                        "point to improve evaluation scores.")
    with open(path, "w") as f:
        json.dump(rec, f, indent=2, sort_keys=True)
    print("frozen", version, "at", rec["frozen_at_utc"])


def verify(version=LIVE_VERSION, quiet=False):
    """Return a list of differences between the frozen record and the files (empty = frozen)."""
    with open(record_path(version)) as f:
        frozen = json.load(f)
    now = snapshot(version)
    problems = []
    if now["engine_version"] != frozen["engine_version"]:
        problems.append(f"engine version {frozen['engine_version']} -> {now['engine_version']}")
    if "config" in now and "config" in frozen and now["config"] != frozen["config"]:
        problems.append(f"thresholds changed: {frozen['config']} -> {now['config']}")
    for p, h in frozen["file_sha256"].items():
        if now["file_sha256"].get(p) != h:
            problems.append(f"{p} changed since the freeze")
    if not quiet:
        print(f"FROZEN rules v{version} verified: no differences." if not problems
              else f"CHANGED (v{version}):\n  " + "\n  ".join(problems))
    return problems


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "verify"
    ver = sys.argv[2] if len(sys.argv) > 2 else LIVE_VERSION
    if ver not in RECORDS:
        sys.exit(f"unknown version {ver}; choose from {', '.join(RECORDS)}")
    if cmd == "create":
        create(ver)
    else:
        sys.exit(1 if verify(ver) else 0)
