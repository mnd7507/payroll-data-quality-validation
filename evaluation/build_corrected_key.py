"""Build the corrected answer key (v1.1) as a separate file. The v1 key inside eval_set_v1 is never edited.

  python3 evaluation/build_corrected_key.py

v1.1 = the 50 original faults + the three post-hoc corrections already documented in posthoc_key_additions.csv
(P001 and P002: the below-minimum-wage fault is in both periods; P003: the period-crossing case really has a 56% drop).
Every row keeps its pay period, which period-aware scoring needs.
"""
import csv
import os

HERE = os.path.dirname(os.path.abspath(__file__))
v1 = list(csv.DictReader(open(os.path.join(HERE, "eval_set_v1", "answer_key.csv"), newline="")))
extra = list(csv.DictReader(open(os.path.join(HERE, "posthoc_key_additions.csv"), newline="")))
for r in extra:                      # P003's description has an unquoted comma in posthoc_key_additions.csv; rejoin it
    if None in r:
        r["description"] += "," + ",".join(r.pop(None))
cols = list(v1[0].keys())
with open(os.path.join(HERE, "answer_key_v1.1_corrected.csv"), "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=cols, lineterminator="\n")
    w.writeheader()
    w.writerows(v1 + extra)
print(f"wrote answer_key_v1.1_corrected.csv: {len(v1)} original + {len(extra)} corrections = {len(v1) + len(extra)} faults")
