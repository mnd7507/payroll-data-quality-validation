# Objective 4 evaluation: generated summary
Run RUN-20261130T220310Z-fe0abb. Engine 0.1.0, rules frozen 2026-11-30T22:00:03+00:00. Evaluation set v1: 150 employees, 50 injected faults (45 within documented checks, 5 outside), 21 control records.

## Overall (matched on employee ID + rule ID)
- Findings: 55; injected faults: 50
- Faults found: 45; missed: 5; false positives: 10
- Precision 81.8%; recall 90.0%
- Recall on faults within documented checks: 100.0% (45/45)
- Recall on faults outside documented checks: 0.0% (0/5)

## Rule violations and review alerts (scored separately)
| Class | Findings | Faults | Correct | Precision | Recall | Detected, wrong class |
|---|---|---|---|---|---|---|
| rule violation | 33 | 35 | 30 | 90.9% | 85.7% | 0 |
| review alert | 22 | 15 | 15 | 68.2% | 100.0% | 0 |

Review-alert precision if alerts on unusual-but-valid records are accepted by design: 81.8% (18/22).

## By data quality dimension
| Dimension | Findings | Faults | Correct | Precision | Recall |
|---|---|---|---|---|---|
| Accuracy | 7 | 9 | 7 | 100.0% | 77.8% |
| Completeness | 7 | 7 | 7 | 100.0% | 100.0% |
| Comprehensiveness | 7 | 4 | 4 | 57.1% | 100.0% |
| Consistency | 16 | 13 | 11 | 68.8% | 84.6% |
| Effective date applicability | 7 | 5 | 5 | 71.4% | 100.0% |
| Frequency | 5 | 5 | 5 | 100.0% | 100.0% |
| Reference integrity | 6 | 7 | 6 | 100.0% | 85.7% |

## Valid records
- Clean employees (no fault, not a control): 84; flagged: 0 (0.0%)
| Control kind | Records | Flagged | Flag rate |
|---|---|---|---|
| borderline_valid | 8 | 1 | 12.5% |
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
- 0008 EMP1015 CONSIST-GROSSPAY [error] FP borderline_valid
- 0016 EMP1042 PERIOD-MATERIALCHANGE [review] FP unusual_valid
- 0017 EMP1043 PERIOD-MATERIALCHANGE [review] FP unusual_valid
- 0019 EMP1049 COMPREHENSIVE-MISSINGPERIOD [review] FP legitimate_new_hire
- 0021 EMP1055 COMPREHENSIVE-MISSINGPERIOD [review] FP legitimate_new_hire
- 0029 EMP1086 PERIOD-MATERIALCHANGE [review] FP 
- 0033 EMP1090 RULE-AVALON-MINWAGE [error] DUPLICATE 
- 0047 EMP1126 COMPREHENSIVE-MISSINGPERIOD [review] FP legitimate_new_hire
- 0052 EMP1146 RULE-CASCADIA-MINWAGE [error] DUPLICATE 
