# Objective 4: Accuracy Evaluation of the Validation Engine

Payroll Data Quality and Validation (NYU MASY GC-4100, Minh Dang, sponsor eDelta Consulting).
All data is synthetic. Official run: `RUN-20261130T220310Z-fe0abb` (engine 0.1.0).

## 1. Method

**Frozen rules.** Before any evaluation, the rules and thresholds were frozen (`frozen_rules.json`, 30 Nov 2026,
22:00 UTC): rounding tolerance 0.01, period-change threshold 20%, overtime multiplier 1.5, and a SHA-256 of
the eight files that decide what the engine flags. `run_evaluation.py` refuses to run if any of them changed,
so nothing was tuned to improve a score.

**Separate evaluation set.** The 15 seeded demo cases stay as a regression test. The evaluation uses a new set
(`eval_set_v1`, seed 20261130): 150 employees (IDs EMP1001 to EMP1150), two pay periods, a 5-row rule catalog.
- **50 injected faults** across all seven dimensions (completeness 7, reference integrity 7, accuracy 9,
  consistency 13, effective date applicability 5, comprehensiveness 4, frequency 5). 45 are inside the
  documented checks. 5 are deliberately outside them (implausible hours, wrong deduction rate, salary outlier,
  conflicting pay fields, same person under two IDs).
- **21 control records.** Valid records built to tempt false alarms: legitimate new hires (3), employees on leave
  (3), terminated employees with valid pay history (4), borderline values (8: one-cent rounding, 19% change,
  rate exactly at the minimum wage, overtime) and unusual-but-valid changes (3: a raise, a bonus, reduced hours).
- 84 further employees are plain clean records.
- The answer key was written at injection time. The engine never sees it. Dataset files are fingerprinted
  (`dataset_manifest.json`) and a test fails if they change.

**Scoring.** A finding matches a fault on employee ID plus rule ID (rule ID alone for rule-catalog rows).
Rule violations (severity error) and review alerts are scored separately; a finding is correct in its class only
when the fault's expected classification agrees. A second finding for an already-matched fault counts as a
false positive.

## 2. Results (official, v1 answer key)

| Measure | Result |
|---|---|
| Findings / injected faults | 55 / 50 |
| Faults found / missed / false positives | 45 / 5 / 10 |
| **Precision** | **81.8%** (95% interval about 70% to 90%) |
| **Recall** | **90.0%** (about 79% to 96%) |
| Recall, faults inside documented checks | 100% (45 of 45) |
| Recall, faults outside documented checks | 0% (0 of 5) |
| Found but given the wrong class | 0 |
| Clean employees flagged | 0 of 84 |

| Class | Findings | Faults | Correct | Precision | Recall |
|---|---|---|---|---|---|
| Rule violations | 33 | 35 | 30 | 90.9% | 85.7% (100% of the 30 inside documented checks) |
| Review alerts | 22 | 15 | 15 | 68.2% | 100% |

If alerts on unusual-but-valid records are accepted as correct by design, review-alert precision is 81.8% (18 of 22).

| Dimension | Findings | Faults | Correct | Precision | Recall |
|---|---|---|---|---|---|
| Completeness | 7 | 7 | 7 | 100% | 100% |
| Reference integrity | 6 | 7 | 6 | 100% | 85.7% |
| Accuracy | 7 | 9 | 7 | 100% | 77.8% |
| Consistency | 16 | 13 | 11 | 68.8% | 84.6% |
| Effective date applicability | 7 | 5 | 5 | 71.4% | 100% |
| Comprehensiveness | 7 | 4 | 4 | 57.1% | 100% |
| Frequency | 5 | 5 | 5 | 100% | 100% |

All misses fall in the five out-of-scope faults, in the Accuracy, Consistency and Reference integrity rows.

## 3. Where the engine is unreliable

**Missed faults (5, all outside the documented checks).** The engine has no check for implausible hours (X046),
an abnormal deduction rate (X047), a salary far above peers (X048), an hourly row that also carries a salary
amount (X049), or the same person under two IDs (X050). Each of these data problems passes every documented
check, so a clean result from the engine does not mean the data is correct.

**Gap found after the evaluation: blank employee ID in a payroll row.** A probe run after the official evaluation
(not part of the 50 injected faults, so not in any number above) showed that a payroll row with a blank employee ID
produces no finding. A blank ID in the employee master is caught (COMPLETE-MASTERFIELD), and two blank-ID payroll rows
are reported only as duplicates, not as missing IDs. The brief lists missing employee IDs under completeness, so
this is a real gap. It is recorded as a limitation and not fixed, because the rules are frozen; fixing it means a
new engine version (0.1.1), a new freeze and a separate re-run.

*Update, December 2026: this was done. Engine v0.1.1 adds the check; see ADDENDUM_v0.1.1.md. The text of this report describes the official v0.1.0 evaluation and is otherwise unchanged.*

**False positives (10).**

| Cause | Count | What happened | Reading |
|---|---|---|---|
| Unusual but valid change | 3 | EMP1006, EMP1042, EMP1043: a legitimate raise, bonus and reduced hours raised PERIOD-MATERIALCHANGE | By design: the alert says a person decides. It costs reviewer time. |
| New hires | 3 | EMP1049, EMP1055, EMP1126: Active, paid in period 2 only, raised COMPREHENSIVE-MISSINGPERIOD | Limitation: the data has no hire date, so the engine cannot tell a new hire from a missing row. 3 of 3 new hires were flagged. |
| One-cent rounding | 1 | EMP1015: gross exactly 0.01 above the formula was flagged although the tolerance is 0.01 | Engine weakness: the comparison uses floating point (the difference computes as 0.010000000000218, which is greater than 0.01). An identical one-cent difference on net pay (EMP1061) was accepted. Boundary behaviour is inconsistent. |
| Key gaps (my errors) | 3 | EMP1090 and EMP1146 have below-minimum-wage rates in both periods, and the engine correctly reported both; the v1 key listed only period 1. EMP1086 (the effective-date crossing case) really does have a 56% drop in gross because of how I built the row, so the period-change alert is correct. | Not engine errors. Reported separately below. |

**Post-hoc correction.** The three key gaps were found after the official run, so they are not folded into the
official numbers. With them added to the key (`posthoc_key_additions.csv`, `posthoc_adjustment.py`): 53 faults,
48 found, 7 false positives, precision 87.3%, recall 90.6%, rule-violation precision 97.0%, review-alert
precision 72.7%, recall on faults inside the documented checks still 100%.

## 4. What these results do and do not show

- **In-scope recall of 100% is expected, not proof of quality.** I designed those faults from the documented
  checks. The more informative results are the false alarms on valid records, the one-cent boundary, and the
  0% recall on problems the checks do not cover.
- **Small, synthetic sample.** 50 faults and 150 employees from one random seed, one run. The intervals above show
  how wide the uncertainty is. Rates will not carry over to real payroll data.
- **Dimension scores rest on few cases** (4 to 13 faults each).
- **Matching on employee ID plus rule** treats two faults for the same employee and rule as one, which is how
  the two minimum-wage cases were miscounted in the v1 key.
- **Process note.** The first build of the dataset had a defect found by the dataset's own check (some clean
  rows differed from the exact formula by one cent through half-cent rounding). It was fixed and rebuilt before
  the engine ever ran on it. The final set is the only one the engine saw.

## 5. Suggested improvements (not applied, because the rules are frozen)

1. (Done in v0.1.1) Compare amounts in whole cents (or Decimal) so a difference of exactly the tolerance is accepted.
2. Add a hire date to the employee master so new hires are not reported as missing a period.
3. Add checks the evaluation showed are missing: hours plausibility, deduction rate, conflicting pay fields,
   salary outliers, and likely duplicate people.
4. (Done in v0.1.1) Flag payroll rows with a blank employee ID (completeness check on the payroll files, not only the master).
5. Decide with the sponsor whether alerts on valid-but-unusual changes are acceptable noise.

## 6. Reproduce

    python3 evaluation/freeze.py verify
    python3 evaluation/run_evaluation.py              # writes evaluation/results/<run_id>/
    python3 evaluation/posthoc_adjustment.py RUN-20261130T220310Z-fe0abb

Outputs in the run folder: `evaluation_summary.md`, `metrics_by_dimension.csv`, `metrics_by_rule.csv`,
`metrics_by_classification.csv`, `finding_outcomes.csv`, `missed_faults.csv`, `control_results.csv`.
