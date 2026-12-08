# Data Dictionary — Synthetic Payroll Dataset

Payroll Data Quality and Validation (eDelta Consulting capstone, Minh Dang)
All data is 100% fictional. Jurisdictions, rates, and rule references are synthetic.

## 1. employee_master.csv
105 fictional employees across 3 fictional jurisdictions.

| Field | Type | Required | Description |
|---|---|---|---|
| employee_id | string | Yes | Unique employee identifier (e.g. `EMP0001`). Row key. |
| jurisdiction | string | Yes | Avalon, Brightholm, or Cascadia (fictional). |
| employment_status | string | Yes | Active, On Leave, or Terminated. Only Active employees are expected to have a payroll row in every period. A Terminated employee must not be paid after termination (E011). |
| pay_basis | string | Yes | `hourly` or `salary`; decides which payroll fields are required. |
| currency | string | Yes | Currency code; all USD here. |

## 2. payroll_<period_start>_to_<period_end>.csv (one file per period)
Row key: `employee_id` + `period_start` + `period_end`.

| Field | Type | Required | Description |
|---|---|---|---|
| employee_id | string | Yes | Must match employee_master.csv. |
| period_start | date | Yes | First day of the pay period. |
| period_end | date | Yes | Last day; on/after period_start. |
| regular_hours | number | If hourly | Regular hours worked. |
| overtime_hours | number | If hourly | Overtime hours worked. |
| hourly_rate | number | If hourly | Rate per hour. |
| salary_per_period | number | If salary | Fixed salary for the period. |
| gross_pay | number | Yes | hourly: `regular_hours*rate + overtime_hours*rate*1.5`; salary: `salary_per_period`. |
| deductions | number | Yes | Synthetic flat rate (22% hourly / 25% salary). |
| net_pay | number | Yes | `gross_pay - deductions`. |

Periods: `2026-10-01` to `2026-10-15` and `2026-10-16` to `2026-10-31`. Consecutive periods must connect with no gap and no overlap (frequency check).

## 3. rule_catalog.csv
| Field | Type | Required | Description |
|---|---|---|---|
| rule_id | string | Yes | Unique rule identifier. |
| jurisdiction | string | Yes | Jurisdiction the rule applies to. |
| category | string | Yes | e.g. `minimum_wage`, `payroll_surcharge`. |
| effective_from | date | Yes (one row deliberately blank) | Blank means the rule cannot be safely applied (E052). |
| threshold_value | number | Yes | Numeric threshold. |
| unit | string | Yes | Unit of the threshold. |
| source_reference | string | Yes | Fictional citation. |

Avalon minimum wage has two versions ($15.00 from 2025-01-01, $16.00 from 2026-11-01).

## 4. answer_key.csv
One row per seeded issue, used to score the engine (precision/recall by employee_id + period + rule).

### Data quality dimensions and the checks that cover them
| Dimension | Check category | Seeded issues |
|---|---|---|
| Completeness | completeness | E001, E002 |
| Reference integrity | uniqueness_and_references | E014, E003 |
| Accuracy | validity | E004, E005, E006 |
| Consistency | consistency, period_comparison | E027, E011, E041 |
| Timeliness (scoped as effective date applicability; submission timeliness is out of scope, no submission timestamps) | rule_applicability | E007, E052 |
| Comprehensiveness | comprehensiveness | E008 |
| Frequency | frequency | E009, E010 |

E014: one finding per duplicate group, identifying every affected row. E008: Active employee with no payroll row in period 2. E009: gap between periods. E010: overlap between periods.

E011: Terminated employee (EMP0013) still has a period 2 payroll row. Review alert, not an automatic error: a final payment can be legitimate.

## 5. Clean control records
All employees and payroll rows that do not appear in answer_key.csv are clean and must produce zero findings. One control is deliberate:
- EMP0014 is On Leave with a period 1 row and no period 2 row. It must NOT be flagged by the comprehensiveness check, which applies only to Active employees.
