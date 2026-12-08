"""Run orchestration: load -> validate structure -> run checks -> save evidence."""
import csv
import json
import os
import platform
import uuid
from datetime import datetime, timezone

from . import __version__
from .checks import ALL_CHECKS
from .config import Config
from .context import build_context
from .loader import (EMPLOYEE_COLUMNS, PAYROLL_COLUMNS, RULE_COLUMNS, load_csv, sha256_of)
from .models import FINDING_COLUMNS


class RunResult:
    def __init__(self, run_id, findings, manifest, output_dir=None):
        self.run_id = run_id
        self.findings = findings
        self.manifest = manifest
        self.output_dir = output_dir

    def by_rule(self, rule_id):
        return [f for f in self.findings if f.rule_id == rule_id]


def new_run_id(now):
    return f"RUN-{now:%Y%m%dT%H%M%SZ}-{uuid.uuid4().hex[:6]}"


def run_validation(employee_path, payroll_paths, rules_path, config=None, output_dir=None, now=None):
    """Validate one employee master + ordered payroll files + rule catalog.

    payroll_paths must be in chronological order (period 1 first).
    Returns a RunResult. If output_dir is given, writes <output_dir>/<run_id>/
    findings.csv and run_manifest.json.
    """
    config = config or Config()
    started = now or datetime.now(timezone.utc)
    run_id = new_run_id(started)

    master_rows, findings = load_csv(employee_path, EMPLOYEE_COLUMNS, "Employee master")
    rule_rows, f2 = load_csv(rules_path, RULE_COLUMNS, "Rule catalog")
    findings += f2
    payroll_sets = []
    for path in payroll_paths:
        rows, f3 = load_csv(path, PAYROLL_COLUMNS, "Payroll")
        findings += f3
        payroll_sets.append((os.path.basename(path), rows))

    structure_ok = not findings
    checks_run = []
    if structure_ok:
        ctx = build_context(master_rows, os.path.basename(employee_path), payroll_sets,
                            rule_rows, os.path.basename(rules_path), config)
        for name, fn in ALL_CHECKS:
            findings += fn(ctx)
            checks_run.append(name)
    status = "completed" if structure_ok else "stopped_structure_errors"

    findings.sort(key=lambda f: (f.employee_id, f.rule_id, f.period_start, f.source_file,
                                 int((f.source_row.split(';')[0].strip() or 0)), f.field))
    for i, f in enumerate(findings, start=1):
        f.run_id = run_id
        f.finding_id = f"{run_id}-F{i:04d}"

    finished = datetime.now(timezone.utc)
    sev, dim = {}, {}
    for f in findings:
        sev[f.severity] = sev.get(f.severity, 0) + 1
        dim[f.dimension] = dim.get(f.dimension, 0) + 1
    manifest = {
        "run_id": run_id,
        "engine_version": __version__,
        "python_version": platform.python_version(),
        "started_at": started.isoformat(),
        "finished_at": finished.isoformat(),
        "duration_seconds": round((finished - started).total_seconds(), 3),
        "status": status,
        "config": config.to_dict(),
        "inputs": [{"role": role, "file": os.path.basename(p), "path": os.path.abspath(p),
                    "sha256": sha256_of(p), "rows": n} for role, p, n in
                   [("employee_master", employee_path, len(master_rows))]
                   + [("payroll", p, len(rows)) for p, (_, rows) in zip(payroll_paths, payroll_sets)]
                   + [("rule_catalog", rules_path, len(rule_rows))] if os.path.isfile(p)],
        "checks_run": checks_run,
        "finding_counts": {"total": len(findings), "by_severity": sev, "by_dimension": dim},
    }

    out_dir = None
    if output_dir:
        out_dir = os.path.join(output_dir, run_id)
        os.makedirs(out_dir, exist_ok=True)
        with open(os.path.join(out_dir, "findings.csv"), "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=FINDING_COLUMNS)
            w.writeheader()
            for f in findings:
                w.writerow(f.as_row())
        with open(os.path.join(out_dir, "run_manifest.json"), "w") as fh:
            json.dump(manifest, fh, indent=2)
    return RunResult(run_id, findings, manifest, out_dir)
