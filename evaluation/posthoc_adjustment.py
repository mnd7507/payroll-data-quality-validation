"""Post-hoc review of the Objective 4 result (clearly separate from the official, frozen-key result).

After the official run, three findings counted as false positives were traced to gaps in the v1
answer key, not to engine mistakes (see posthoc_key_additions.csv). This script re-scores with those
three faults added to the key. The official numbers stay as reported; these are shown beside them.

  python3 evaluation/posthoc_adjustment.py <run_id>
"""
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))
from payroll_validator import scoring  # noqa: E402


def wilson(k, n, z=1.96):
    if not n:
        return None
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return round((c - m) / d, 3), round((c + m) / d, 3)


def main(run_id):
    run = os.path.join(HERE, "results", run_id)
    findings = scoring.read_csv(os.path.join(run, "findings.csv"))
    faults = scoring.read_csv(os.path.join(HERE, "eval_set_v1", "answer_key.csv"))
    extra = scoring.read_csv(os.path.join(HERE, "posthoc_key_additions.csv"))
    controls = scoring.read_csv(os.path.join(HERE, "eval_set_v1", "controls.csv"))
    master = sorted({r["employee_id"] for r in scoring.read_csv(os.path.join(HERE, "eval_set_v1", "inputs", "employee_master.csv"))})
    off = scoring.score(findings, faults, controls, master)
    adj = scoring.score(findings, faults + extra, controls, master)
    for name, s in (("OFFICIAL (v1 key)", off), ("POST-HOC (v1 key + 3 corrections)", adj)):
        o, c = s["overall"], s["by_classification"]
        print(f"\n{name}")
        print(f"  findings {o['findings']}, faults {o['faults']}, found {o['true_positives']}, "
              f"false positives {o['false_positives']}, missed {o['missed']}")
        print(f"  precision {o['precision']:.3f}  recall {o['recall']:.3f}  in-scope recall {s['in_scope_faults']['recall']:.3f}")
        for k, v in c.items():
            print(f"  {k}: findings {v['findings']}, faults {v['faults']}, correct {v['true_positives']}, "
                  f"precision {v['precision']:.3f}, recall {v['recall']:.3f}")
        print("  95% interval (Wilson) precision", wilson(o["true_positives"], o["findings"]),
              "recall", wilson(o["true_positives"], o["faults"]))
        print("  false positives left:", [(x['employee_id'], x['rule_id'], x['control_kind'] or '-')
                                         for x in s["outcomes"] if x["outcome"] != "TP"])


if __name__ == "__main__":
    main(sys.argv[1])
