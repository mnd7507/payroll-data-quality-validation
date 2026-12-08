# Re-scoring of run RUN-20261130T220310Z-fe0abb (engine 0.1.0)

The findings are the saved ones from the official v0.1.0 run. Only the scoring changes. Nothing was re-run and the official results folder is unchanged.

| Scoring | Faults | Findings | Found | Missed | False positives | Precision | Recall | Rule-violation precision | Review-alert precision | In-scope recall |
|---|---|---|---|---|---|---|---|---|---|---|
| A: Original matching, v1 key (official) | 50 | 55 | 45 | 5 | 10 | 81.8% | 90.0% | 90.9% | 68.2% | 100.0% |
| B: Period-aware matching, v1 key | 50 | 55 | 45 | 5 | 10 | 81.8% | 90.0% | 90.9% | 68.2% | 100.0% |
| C: Period-aware matching, v1.1 corrected key | 53 | 55 | 48 | 5 | 7 | 87.3% | 90.6% | 97.0% | 72.7% | 100.0% |

## False positives left under each scoring
- **A** (10): EMP1006 PERIOD-MATERIALCHANGE (2026-10-16); EMP1015 CONSIST-GROSSPAY (2026-10-01); EMP1042 PERIOD-MATERIALCHANGE (2026-10-16); EMP1043 PERIOD-MATERIALCHANGE (2026-10-16); EMP1049 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1055 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1086 PERIOD-MATERIALCHANGE (2026-10-16); EMP1090 RULE-AVALON-MINWAGE (2026-10-16); EMP1126 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1146 RULE-CASCADIA-MINWAGE (2026-10-16)
- **B** (10): EMP1006 PERIOD-MATERIALCHANGE (2026-10-16); EMP1015 CONSIST-GROSSPAY (2026-10-01); EMP1042 PERIOD-MATERIALCHANGE (2026-10-16); EMP1043 PERIOD-MATERIALCHANGE (2026-10-16); EMP1049 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1055 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1086 PERIOD-MATERIALCHANGE (2026-10-16); EMP1090 RULE-AVALON-MINWAGE (2026-10-16); EMP1126 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1146 RULE-CASCADIA-MINWAGE (2026-10-16)
- **C** (7): EMP1006 PERIOD-MATERIALCHANGE (2026-10-16); EMP1015 CONSIST-GROSSPAY (2026-10-01); EMP1042 PERIOD-MATERIALCHANGE (2026-10-16); EMP1043 PERIOD-MATERIALCHANGE (2026-10-16); EMP1049 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1055 COMPREHENSIVE-MISSINGPERIOD (2026-10-01); EMP1126 COMPREHENSIVE-MISSINGPERIOD (2026-10-01)

## 95% intervals (Wilson)
- A: precision 69.7% to 89.8%; recall 78.6% to 95.7%
- B: precision 69.7% to 89.8%; recall 78.6% to 95.7%
- C: precision 76.0% to 93.7%; recall 79.7% to 95.9%

## Reading this table

A finding can match a fault only in the same pay period. Compare A with B for the effect of the stricter matching alone, and B with C for the effect of the three answer-key corrections.
