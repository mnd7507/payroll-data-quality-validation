# Change summary: engine v0.1.0 to v0.1.1

Made in response to the sponsor review of 2 December 2026. v0.1.0 and its official results are kept unchanged in `releases/v0.1.0/` and `evaluation/results/`.

| # | Required fix | Change | Evidence |
|---|---|---|---|
| 1 | Blank employee IDs in payroll rows | New rule `COMPLETE-PAYROLLID` (error, completeness). One finding per blank-ID row, with file and line. Blank-ID rows no longer produce duplicate or no-master findings. | `tests/test_v011_fixes.py` (7 tests) |
| 2 | Match findings to the answer key by pay period and record identity | Scoring matches employee ID + rule ID + period start/end; identity is employee ID + period (payroll), employee ID (master), rule ID (catalog). Dates normalised. Official scoring path unchanged; stricter scoring is opt-in and reported separately. | `tests/test_scoring_period_aware.py` (11 tests) |
| 3 | One-cent rounding boundary | Gross and net comparisons use `Decimal`; a difference of exactly the tolerance is accepted, anything above is flagged. Tests below, at and above the tolerance for gross, net, salaried rows, a custom tolerance, half-cent rounding, and the EMP1015 float case. | `tests/test_v011_fixes.py` (ToleranceBoundary) |

Reported separately: official v0.1.0 result; rescoring of the same findings (A/B/C); v0.1.1 rerun on already seen data. See `evaluation/ADDENDUM_v0.1.1.md`.

Also: `COMPLETE-PAYROLLID` added to `docs/check_catalog.csv`; version-aware `freeze.py`; `run_engine.py` runs each version in its own process; regression tests rewritten (v0.1.0 still reproduces 55/45/10/5; official files hash-checked); 139 tests pass.

Not changed: period-change and minimum-wage float comparisons; the five out-of-scope fault types; the evaluation set.
