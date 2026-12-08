# Addendum: engine v0.1.1, corrected scoring and rerun (December 2026)

This addendum reports three separate things. The official Objective 4 result is not changed by any of them.

## 1. Official result (engine v0.1.0, frozen, original matching)

Run RUN-20261130T220310Z-fe0abb on `eval_set_v1`, a separate 150-employee synthetic dataset prepared by the student.
55 findings; 45 correct; 10 false positives; 5 missed. Precision 81.8%, recall 90.0%. All 45 faults inside the documented
checks were found (recall 1.0); the 5 outside them were not. The files in `evaluation/results/` and
`evaluation/frozen_rules.json` are unchanged (hashes in `releases/v0.1.0/INTACT_AT_ARCHIVE.sha256`).

## 2. Corrected scoring of the same saved findings (nothing re-run)

See `evaluation/rescored/RUN-20261130T220310Z-fe0abb/rescoring_summary.md`.

| Scoring | Found | Missed | False positives | Precision | Recall |
|---|---|---|---|---|---|
| A. Original matching, v1 key (official) | 45 | 5 | 10 | 81.8% | 90.0% |
| B. Period-aware matching, v1 key | 45 | 5 | 10 | 81.8% | 90.0% |
| C. Period-aware matching, v1.1 corrected key (3 post-hoc key corrections) | 48 | 5 | 7 | 87.3% | 90.6% |

Matching on employee ID + rule ID alone could credit a finding from one pay period to a fault injected in another.
Period-aware matching (employee ID + rule ID + pay period; record identity added for each file type) removes that flaw.
On this run it changes no count (A = B). Scoring C differs only through the three key corrections that were already
documented in the evaluation report as post-hoc.

## 3. Rerun of engine v0.1.1 on the same evaluation set: ALREADY SEEN DATA

Run RUN-20261202T194612Z-f3e323, `evaluation/results_v0.1.1/`. `eval_set_v1` was used for the official evaluation
and the v0.1.1 defects were found on it, so this is a regression check, not an independent test. Scored with
period-aware matching and the corrected key.

- v0.1.1 produces 54 findings. The only difference from v0.1.0 is that the EMP1015 CONSIST-GROSSPAY false positive is gone: that row's gross pay is exactly 0.01 above the formula, which floating-point arithmetic evaluated as 0.010000000000218 and flagged.
- 48 found, 5 missed, 6 false positives; precision 88.9%, recall 90.6%; in-scope recall 100% (48/48); clean employees flagged: 0.
- The new blank-ID check cannot be seen here because `eval_set_v1` contains no payroll row with a blank employee ID. That check is verified by unit tests (`tests/test_v011_fixes.py`), not by evaluation data.

## Limitations and future work

- Five fault types outside the documented checks stay undetected and are listed as future work: implausible hours, abnormal deduction rate, salary outlier, conflicting pay basis, likely duplicate person under two IDs.
- The data has no hire date, so a legitimate new hire is flagged as a missing period.
- The period-change (20%) and minimum-wage comparisons still use floating-point arithmetic; only the rounding tolerance was changed.
- A fresh, independent evaluation set (including blank-ID rows) would be needed to measure v0.1.1 on unseen data. It was not built.
- Review-alert precision is low by design (unusual but valid records are sent to a human).
