# Re-scoring of run RUN-20261202T194612Z-f3e323 (engine 0.1.1)

The findings are the saved ones from the v0.1.1 rerun on already seen data. Only the scoring changes.

| Scoring | Faults | Findings | Found | Missed | False positives | Precision | Recall | Rule-violation precision | Review-alert precision | In-scope recall |
|---|---|---|---|---|---|---|---|---|---|---|
| A: Original matching, v1 key | 50 | 54 | 45 | 5 | 9 | 83.3% | 90.0% | 93.8% | 68.2% | 100.0% |
| B: Period-aware matching, v1 key | 50 | 54 | 45 | 5 | 9 | 83.3% | 90.0% | 93.8% | 68.2% | 100.0% |
| C: Period-aware matching, v1.1 corrected key | 53 | 54 | 48 | 5 | 6 | 88.9% | 90.6% | 100.0% | 72.7% | 100.0% |

## False positives left under each scoring
- **A** (9): EMP1006 PERIOD-MATERIALCHANGE (2026-10-16); EMP1042 PERIOD-MATERIALCHANGE (2026-10-16); EMP1043 PERIOD-MATERIALCHANGE (2026-10-16); EMP1049 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1055 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1086 PERIOD-MATERIALCHANGE (2026-10-16); EMP1090 RULE-AVALON-MINWAGE (2026-10-16); EMP1126 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1146 RULE-CASCADIA-MINWAGE (2026-10-16)
- **B** (9): EMP1006 PERIOD-MATERIALCHANGE (2026-10-16); EMP1042 PERIOD-MATERIALCHANGE (2026-10-16); EMP1043 PERIOD-MATERIALCHANGE (2026-10-16); EMP1049 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1055 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1086 PERIOD-MATERIALCHANGE (2026-10-16); EMP1090 RULE-AVALON-MINWAGE (2026-10-16); EMP1126 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1146 RULE-CASCADIA-MINWAGE (2026-10-16)
- **C** (6): EMP1006 PERIOD-MATERIALCHANGE (2026-10-16); EMP1042 PERIOD-MATERIALCHANGE (2026-10-16); EMP1043 PERIOD-MATERIALCHANGE (2026-10-16); EMP1049 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1055 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1126 COMPREHENSIVE-MISSINGPERIOD (2026-10-01)

## 95% intervals (Wilson)
- A: precision 71.3% to 91.0%; recall 78.6% to 95.7%
- B: precision 71.3% to 91.0%; recall 78.6% to 95.7%
- C: precision 77.8% to 94.8%; recall 79.7% to 95.9%

## Reading this table

A finding can match a fault only in the same pay period. Compare A with B for the effect of the stricter matching alone, and B with C for the effect of the three answer-key corrections.

**Already seen data:** eval_set_v1 was used for the official v0.1.0 evaluation and the v0.1.1 defects were found on it, so this is a rerun, not an independent test.
