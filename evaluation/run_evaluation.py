"""Run a frozen validation engine on the Objective 4 evaluation set and score it.

  python3 evaluation/run_evaluation.py                          the official v0.1.0 evaluation (reproduces it)
  python3 evaluation/run_evaluation.py --engine 0.1.1 --scoring period-aware --key corrected
                                                                 rerun of the updated engine on ALREADY SEEN data

Refuses to run if the frozen rules or the evaluation dataset have changed. Writes everything to
a results folder (results/ for the official run, results_v0.1.1/ for reruns): metrics CSVs, per-finding
outcomes, missed faults, control results, RUN_LABEL.md and a generated summary (evaluation_summary.md).
The engine runs in its own process (run_engine.py) so the v0.1.0 archive and the live v0.1.1 code are
never imported together.
"""
import argparse
import csv
import hashlib
import json
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
sys.path.insert(0, os.path.join(ROOT, "src"))
sys.path.insert(0, HERE)

import freeze                                              # noqa: E402
from payroll_validator import scoring                       # noqa: E402

SET_DIR = os.path.join(HERE, "eval_set_v1")
OFFICIAL_RUN = "RUN-20261130T220310Z-fe0abb"
KEYS = {"v1": os.path.join(SET_DIR, "answer_key.csv"),
        "corrected": os.path.join(HERE, "answer_key_v1.1_corrected.csv")}


def sha(p):
    return hashlib.sha256(open(p, "rb").read()).hexdigest()


def verify_dataset():
    manifest = json.load(open(os.path.join(SET_DIR, "dataset_manifest.json")))
    bad = [rel for rel, h in manifest["sha256"].items() if sha(os.path.join(SET_DIR, rel)) != h]
    return manifest, bad


def write_csv(path, cols, rows):
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore", lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def pct(x):
    return "n/a" if x is None else f"{x * 100:.1f}%"


def run_engine(version, inputs, out):
    p = subprocess.run([sys.executable, "-I", os.path.join(HERE, "run_engine.py"), "--version", version,
                        "--inputs", inputs, "--out", out], capture_output=True, text=True)
    if p.returncode:
        sys.exit("engine run failed:\n" + p.stderr)
    return json.loads(p.stdout.strip().splitlines()[-1])


def evaluate(engine="0.1.0", scoring_mode="original", key="v1", results=None):
    period_aware = scoring_mode == "period-aware"
    official = (engine, scoring_mode, key) == ("0.1.0", "original", "v1")
    RESULTS = results or os.path.join(HERE, "results" if engine == "0.1.0" else "results_v" + engine)
    problems = freeze.verify(engine, quiet=True)
    if problems:
        sys.exit("Frozen rules changed; refusing to evaluate:\n  " + "\n  ".join(problems))
    manifest, bad = verify_dataset()
    if bad:
        sys.exit("Evaluation dataset changed since it was built: " + ", ".join(bad))

    inputs = os.path.join(SET_DIR, "inputs")
    os.makedirs(RESULTS, exist_ok=True)
    info = run_engine(engine, inputs, RESULTS)
    run_id = info["run_id"]
    run_dir = os.path.join(RESULTS, run_id)
    findings = scoring.read_csv(os.path.join(run_dir, "findings.csv"))
    faults = scoring.read_csv(KEYS[key])
    controls = scoring.read_csv(os.path.join(SET_DIR, "controls.csv"))
    master_ids = sorted({r["employee_id"] for r in scoring.read_csv(os.path.join(inputs, "employee_master.csv"))})
    s = scoring.score(findings, faults, controls, master_ids, period_aware=period_aware)
    frozen_record = freeze.record_path(engine)
    frozen_info = json.load(open(frozen_record))

    # ---- CSV outputs
    def prf_rows(d, label):
        return [dict({label: k}, **v) for k, v in d.items()]
    cols = ["true_positives", "findings", "faults", "false_positives", "missed", "precision", "recall"]
    write_csv(os.path.join(run_dir, "metrics_by_dimension.csv"), ["dimension"] + cols, prf_rows(s["by_dimension"], "dimension"))
    write_csv(os.path.join(run_dir, "metrics_by_rule.csv"), ["rule_id"] + cols, prf_rows(s["by_rule"], "rule_id"))
    write_csv(os.path.join(run_dir, "metrics_by_classification.csv"),
              ["classification"] + cols + ["detected_but_wrong_class"], prf_rows(s["by_classification"], "classification"))
    write_csv(os.path.join(run_dir, "finding_outcomes.csv"),
              ["finding_id", "employee_id", "rule_id", "period_start", "period_end", "severity", "dimension", "outcome", "issue_id",
               "classification_ok", "control_kind"], s["outcomes"])
    write_csv(os.path.join(run_dir, "missed_faults.csv"),
              ["issue_id", "employee_id", "dimension", "rule_id", "expected_classification", "scope", "description"],
              s["missed"])
    fp_emps = {}
    for o in s["outcomes"]:
        if o["outcome"] == "FP":
            fp_emps.setdefault(o["employee_id"], []).append(o["rule_id"])
    write_csv(os.path.join(run_dir, "control_results.csv"), ["control_id", "employee_id", "kind", "flagged", "rules", "description"],
              [dict(c, flagged="yes" if c["employee_id"] in fp_emps else "no", rules="; ".join(fp_emps.get(c["employee_id"], [])))
               for c in controls])
    shutil.copy(frozen_record, os.path.join(run_dir, os.path.basename(frozen_record)))
    shutil.copy(os.path.join(SET_DIR, "dataset_manifest.json"), os.path.join(run_dir, "dataset_manifest.json"))
    json.dump({k: v for k, v in s.items() if k not in ("outcomes", "missed")},
              open(os.path.join(run_dir, "metrics.json"), "w"), indent=2)

    # ---- generated summary
    o, cl, ins, outs = s["overall"], s["by_classification"], s["in_scope_faults"], s["out_of_scope_faults"]
    seen = ("DATA STATUS: eval_set_v1 was ALREADY SEEN. It was used for the official v0.1.0 evaluation and the v0.1.1 "
            "defects were found on it, so this is a rerun, not an independent test." if engine != "0.1.0" or not official else
            f"DATA STATUS: the frozen v0.1.0 engine on eval_set_v1 under the original method. The official run is {OFFICIAL_RUN}; "
            "a run with another ID is a reproduction of it.")
    match_txt = ("employee ID + rule ID + pay period" if period_aware else "employee ID + rule ID")
    key_txt = {"v1": "v1 answer key (as built)", "corrected": "v1.1 corrected key (v1 + 3 post-hoc corrections)"}[key]
    L = [f"# Objective 4 evaluation: generated summary",
         f"Run {run_id}. Engine {engine}, rules frozen {frozen_info['frozen_at_utc']}. "
         f"Evaluation set v1: {manifest['employees']} employees, {manifest['faults']} injected faults in the original key "
         f"({manifest['faults_in_scope']} within documented checks, {manifest['faults_out_of_scope']} outside), "
         f"{manifest['controls']} control records.", seen,
         f"Scoring: matched on {match_txt}; key: {key_txt} ({len(faults)} faults).", "",
         f"## Overall (matched on {match_txt})",
         f"- Findings: {o['findings']}; injected faults: {o['faults']}",
         f"- Faults found: {o['true_positives']}; missed: {o['missed']}; false positives: {o['false_positives']}",
         f"- Precision {pct(o['precision'])}; recall {pct(o['recall'])}",
         f"- Recall on faults within documented checks: {pct(ins['recall'])} ({ins['found']}/{ins['faults']})",
         f"- Recall on faults outside documented checks: {pct(outs['recall'])} ({outs['found']}/{outs['faults']})", "",
         "## Rule violations and review alerts (scored separately)",
         "| Class | Findings | Faults | Correct | Precision | Recall | Detected, wrong class |", "|---|---|---|---|---|---|---|"]
    for k, v in cl.items():
        L.append(f"| {k} | {v['findings']} | {v['faults']} | {v['true_positives']} | {pct(v['precision'])} | "
                 f"{pct(v['recall'])} | {v['detected_but_wrong_class']} |")
    la = s["review_alert_precision_lenient"]
    L += ["", f"Review-alert precision if alerts on unusual-but-valid records are accepted by design: "
              f"{pct(la['precision'])} ({la['alerts'] - la['false_alerts_after_leniency']}/{la['alerts']}).", "",
          "## By data quality dimension", "| Dimension | Findings | Faults | Correct | Precision | Recall |", "|---|---|---|---|---|---|"]
    for k, v in s["by_dimension"].items():
        L.append(f"| {k} | {v['findings']} | {v['faults']} | {v['true_positives']} | {pct(v['precision'])} | {pct(v['recall'])} |")
    L += ["", "## Valid records", f"- Clean employees (no fault, not a control): {s['clean_records']['records']}; "
          f"flagged: {s['clean_records']['flagged']} ({pct(s['clean_records']['false_alarm_rate'])})",
          "| Control kind | Records | Flagged | Flag rate |", "|---|---|---|---|"]
    for k, v in s["controls_by_kind"].items():
        L.append(f"| {k} | {v['records']} | {v['flagged']} | {pct(v['flag_rate'])} |")
    L += ["", "## Missed faults"]
    for m in s["missed"]:
        L.append(f"- {m['issue_id']} {m['employee_id'] or '(catalog)'} {m['rule_id']} [{m['scope']}]: {m['description']}")
    L += ["", "## False positives"]
    for o2 in s["outcomes"]:
        if o2["outcome"] != "TP":
            L.append(f"- {o2['finding_id'].split('-F')[-1]} {o2['employee_id'] or '(catalog)'} {o2['rule_id']} "
                     f"[{o2['severity']}] {o2['outcome']} {o2['control_kind']}")
    open(os.path.join(run_dir, "evaluation_summary.md"), "w").write("\n".join(L) + "\n")
    open(os.path.join(run_dir, "RUN_LABEL.md"), "w").write(
        f"# Run label\n\n- Run: {run_id}\n- Engine: {engine} (frozen record: {os.path.basename(frozen_record)})\n"
        f"- {seen}\n- Scoring: matched on {match_txt}\n- Answer key: {key_txt}\n"
        + ("- This is the OFFICIAL result. It must never be edited.\n" if official and run_id == OFFICIAL_RUN else
           "- A reproduction of the official v0.1.0 result; the official run is " + OFFICIAL_RUN + ".\n" if official else
           "- NOT the official result. The official result is the v0.1.0 run kept in evaluation/results/.\n"))
    print("\n".join(L))
    print("\nResults written to", run_dir)
    return run_id


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--engine", default="0.1.0", choices=sorted(freeze.RECORDS))
    ap.add_argument("--scoring", default="original", choices=["original", "period-aware"])
    ap.add_argument("--key", default="v1", choices=sorted(KEYS))
    ap.add_argument("--results", default=None, help="results folder (default: results/ or results_v<engine>/)")
    a = ap.parse_args()
    evaluate(a.engine, a.scoring, a.key, a.results)
