"""Re-score the saved findings of an existing run with the stricter, period-aware matching.

  python3 evaluation/rescore.py RUN-20261130T220310Z-fe0abb                 (the original v0.1.0 run, in results/)
  python3 evaluation/rescore.py <run_id> results_v0.1.1                      (a v0.1.1 rerun)

Nothing is re-run and nothing in the original results folder is changed. The three scorings of the SAME
findings are written side by side to evaluation/rescored/<run_id>/:
  A  original matching (employee ID + rule ID), v1 key            = the official result
  B  period-aware matching (+ pay period), v1 key                  = effect of the stricter matching alone
  C  period-aware matching, v1.1 corrected key                     = stricter matching plus the three key corrections
"""
import csv
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
from payroll_validator import scoring  # noqa: E402

SET = os.path.join(HERE, "eval_set_v1")
V1 = os.path.join(SET, "answer_key.csv")
V11 = os.path.join(HERE, "answer_key_v1.1_corrected.csv")


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - m) / d, (c + m) / d


def pct(x):
    return "n/a" if x is None else f"{x * 100:.1f}%"


def main(run_id, folder="results"):
    run = os.path.join(HERE, folder, run_id)
    engine = "0.1.0" if folder == "results" else folder.split("_v")[-1]
    findings = scoring.read_csv(os.path.join(run, "findings.csv"))
    controls = scoring.read_csv(os.path.join(SET, "controls.csv"))
    master = sorted({r["employee_id"] for r in scoring.read_csv(os.path.join(SET, "inputs", "employee_master.csv"))})
    variants = [("A", "Original matching, v1 key" + (" (official)" if engine == "0.1.0" else ""), False, V1),
                ("B", "Period-aware matching, v1 key", True, V1),
                ("C", "Period-aware matching, v1.1 corrected key", True, V11)]
    out = os.path.join(HERE, "rescored", run_id)
    os.makedirs(out, exist_ok=True)
    L = [f"# Re-scoring of run {run_id} (engine {engine})", "",
         ("The findings are the saved ones from the official v0.1.0 run. Only the scoring changes. Nothing was re-run and the "
          "official results folder is unchanged." if engine == "0.1.0" else
          f"The findings are the saved ones from the v{engine} rerun on already seen data. Only the scoring changes."), "",
         "| Scoring | Faults | Findings | Found | Missed | False positives | Precision | Recall | Rule-violation precision | Review-alert precision | In-scope recall |",
         "|---|---|---|---|---|---|---|---|---|---|---|"]
    detail = []
    for tag, label, pa, key in variants:
        faults = scoring.read_csv(key)
        s = scoring.score(findings, faults, controls, master, period_aware=pa)
        o, c = s["overall"], s["by_classification"]
        lo, hi = wilson(o["true_positives"], o["findings"]), wilson(o["true_positives"], o["faults"])
        L.append(f"| {tag}: {label} | {o['faults']} | {o['findings']} | {o['true_positives']} | {o['missed']} | "
                 f"{o['false_positives']} | {pct(o['precision'])} | {pct(o['recall'])} | "
                 f"{pct(c['rule violation']['precision'])} | {pct(c['review alert']['precision'])} | "
                 f"{pct(s['in_scope_faults']['recall'])} |")
        fps = [(x["employee_id"] or "(catalog)", x["rule_id"], x["period_start"] or "-") for x in s["outcomes"] if x["outcome"] != "TP"]
        detail.append((tag, label, fps, lo, hi, [(m["issue_id"], m["employee_id"] or "(catalog)", m["rule_id"]) for m in s["missed"]]))
        with open(os.path.join(out, f"finding_outcomes_{tag}.csv"), "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=["finding_id", "employee_id", "rule_id", "period_start", "period_end", "severity",
                                              "dimension", "outcome", "issue_id", "classification_ok", "control_kind"],
                               extrasaction="ignore", lineterminator="\n")
            w.writeheader()
            w.writerows(s["outcomes"])
    L += ["", "## False positives left under each scoring"]
    for tag, label, fps, lo, hi, missed in detail:
        L.append(f"- **{tag}** ({len(fps)}): " + "; ".join(f"{e} {r} ({p})" for e, r, p in fps))
    L += ["", "## 95% intervals (Wilson)"]
    for tag, label, fps, lo, hi, missed in detail:
        L.append(f"- {tag}: precision {pct(lo[0])} to {pct(lo[1])}; recall {pct(hi[0])} to {pct(hi[1])}")
    L += ["", "## Reading this table", "",
          "A finding can match a fault only in the same pay period. Compare A with B for the effect of the stricter matching "
          "alone, and B with C for the effect of the three answer-key corrections."]
    if engine != "0.1.0":
        L += ["", "**Already seen data:** eval_set_v1 was used for the official v0.1.0 evaluation and the v0.1.1 defects were found "
              "on it, so this is a rerun, not an independent test."]
    open(os.path.join(out, "rescoring_summary.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L))
    print("\nwritten to", out)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "results")
