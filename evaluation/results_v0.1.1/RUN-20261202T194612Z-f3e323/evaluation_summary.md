# Objective 4 evaluation: generated summary
Run RUN-20261202T194612Z-f3e323. Engine 0.1.1, rules frozen 2026-12-02T19:46:00+00:00. Evaluation set v1: 150 employees, 50 injected faults in the original key (45 within documented checks, 5 outside), 21 control records.
DATA STATUS: eval_set_v1 was ALREADY SEEN. It was used for the official v0.1.0 evaluation and the v0.1.1 defects were found on it, so this is a rerun, not an independent test.
Scoring: matched on employee ID + rule ID + pay period; key: v1.1 corrected key (v1 + 3 post-hoc corrections) (53 faults).

## Overall (matched on employee ID + rule ID + pay period)
- Findings: 54; injected faults: 53
- Faults found: 48; missed: 5; false positives: 6
- Precision 88.9%; recall 90.6%
- Recall on faults within documented checks: 100.0% (48/48)
- Recall on faults outside documented checks: 0.0% (0/5)

## Rule violations and review alerts (scored separately)
| Class | Findings | Faults | Correct | Precision | Recall | Detected, wrong class |
|---|---|---|---|---|---|---|
| rule violation | 32 | 37 | 32 | 100.0% | 86.5% | 0 |
| review alert | 22 | 16 | 16 | 72.7% | 100.0% | 0 |

Review-alert precision if alerts on unusual-but-valid records are accepted by design: 86.4% (19/22).

## By data quality dimension
| Dimension | Findings | Faults | Correct | Precision | Recall |
|---|---|---|---|---|---|
| Accuracy | 7 | 9 | 7 | 100.0% | 77.8% |
| Completeness | 7 | 7 | 7 | 100.0% | 100.0% |
| Comprehensiveness | 7 | 4 | 4 | 57.1% | 100.0% |
| Consistency | 15 | 14 | 12 | 80.0% | 85.7% |
| Effective date applicability | 7 | 7 | 7 | 100.0% | 100.0% |
| Frequency | 5 | 5 | 5 | 100.0% | 100.0% |
| Reference integrity | 6 | 7 | 6 | 100.0% | 85.7% |

## Valid records
- Clean employees (no fault, not a control): 84; flagged: 0 (0.0%)
| Control kind | Records | Flagged | Flag rate |
|---|---|---|---|
| borderline_valid | 8 | 0 | 0.0% |
| legitimate_new_hire | 3 | 3 | 100.0% |
| legitimate_on_leave | 3 | 0 | 0.0% |
| legitimate_terminated | 4 | 0 | 0.0% |
| unusual_valid | 3 | 3 | 100.0% |

## Missed faults
- X046 EMP1070 OUT-OF-SCOPE-IMPLAUSIBLE-HOURS [out_of_scope]: Implausibly high hours, internally consistent in both periods (no hours-plausibility check).
- X047 EMP1124 OUT-OF-SCOPE-DEDUCTION-RATE [out_of_scope]: Deductions are 80% of gross; net is consistent with them (no deduction-rate check).
- X048 EMP1075 OUT-OF-SCOPE-SALARY-OUTLIER [out_of_scope]: Salary about 5x peers, unchanged between periods.
- X049 EMP1046 OUT-OF-SCOPE-CONFLICTING-PAY-BASIS [out_of_scope]: Hourly employee row also carries a salary amount (no pay-basis conflict check).
- X050 EMP1150 OUT-OF-SCOPE-LIKELY-DUPLICATE-PERSON [out_of_scope]: Same person under two IDs (identical jurisdiction and pay); no cross-ID matching.

## False positives
- 0004 EMP1006 PERIOD-MATERIALCHANGE [review] FP unusual_valid
- 0015 EMP1042 PERIOD-MATERIALCHANGE [review] FP unusual_valid
- 0016 EMP1043 PERIOD-MATERIALCHANGE [review] FP unusual_valid
- 0018 EMP1049 COMPREHENSIVE-MISSINGPERIOD [review] FP legitimate_new_hire
- 0020 EMP1055 COMPREHENSIVE-MISSINGPERIOD [review] FP legitimate_new_hire
- 0046 EMP1126 COMPREHENSIVE-MISSINGPERIOD [review] FP legitimate_new_hire
