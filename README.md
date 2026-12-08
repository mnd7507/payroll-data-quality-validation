# Payroll Data Quality and Validation — Validation Engine

Pre-payroll validation prototype for the eDelta Consulting capstone (NYU MASY GC-4100).
Synthetic data only. Standard library only for the engine and review store (the dashboard UI needs streamlit and pandas); `pytest` is optional (tests are
plain `unittest` classes, so both runners work).

## Run it

    # from this folder (Python 3.10+)
    PYTHONPATH=src python3 -m payroll_validator --demo

Each run creates `runs/<run_id>/` with `findings.csv` (one row per finding) and
`run_manifest.json` (run ID, start/end time, configuration, SHA-256 of every input file,
finding counts). Source CSVs are never modified.

Your own files (payroll files in chronological order):

    PYTHONPATH=src python3 -m payroll_validator --employees employee_master.csv \
        --payroll payroll_p1.csv payroll_p2.csv --rules rule_catalog.csv --config config.example.json

## Review dashboard (Objective 3)

    pip install streamlit pandas
    PYTHONPATH=src python3 -m streamlit run app/streamlit_app.py

Open the address it prints (usually http://localhost:8501). Type your name in the sidebar, click
"Run validation on the demo data" the first time, then use the four tabs: Overview (totals by
severity, jurisdiction, pay period, dimension, review status), Findings and review (filters,
detail, original source record, history, and the form that saves a decision), Record lookup
(any employee, including clean ones), Export and integrity (three CSV downloads and the SHA-256
check that source files are unchanged).

Review decisions go to `review/review.db` (SQLite), never to the payroll CSVs. The history table
is append-only (database triggers block UPDATE and DELETE), so every decision keeps who, when
(UTC), status and note. Resolved and Dismissed require a note: Resolved = corrective action taken outside this tool (source files are never edited here), note names the action and evidence; Dismissed = no action needed, note explains why. Stored severity values are `error` / `review`; the screen and exports label them Rule violation / Needs review. Stop the app (Ctrl+C), start it
again, and the decisions are still there. Set `PAYROLL_REVIEW_DB` / `PAYROLL_RUNS_DIR` to use
other locations.

### Demo script (about 6 minutes)

1. Overview: 15 findings, 9 rule violations, 6 needs review; point at severity, jurisdiction, period charts.
2. Findings tab, filter Severity = Rule violation. Open EMP0002 `COMPLETE-PAYVALUE` (missing data), EMP0001 `UNIQ-DUPROW`
   (duplicate), EMP0005 `VALID-NONNUMERIC` or EMP0004 `VALID-NEGHOURS` (invalid value), EMP0006 `CONSIST-GROSSPAY`
   (calculation mismatch). Show the source record under each.
3. Filter Severity = Needs review. Open EMP0007 `PERIOD-MATERIALCHANGE` (period-change alert) and EMP0009
   `RULE-AVALON-MINWAGE` (ambiguous effective date). Mark one In review; mark EMP0013 Dismissed with a note.
4. Record lookup: EMP0014 shows "no findings under the checks run" (this does not prove the data is correct).
5. Restart: Ctrl+C, run the command again, reopen the findings. Status, name, time and note are still there.
6. Export tab: download the findings CSV, check it has 15 rows and the saved statuses; integrity table shows
   every source file "unchanged" (the current files match the inputs recorded for the run). Download the audit history CSV: it lists run ID, finding ID, previous and new status, reviewer, note and time for every decision.

## Engine versions

| Version | Where | Status |
|---|---|---|
| 0.1.0 | `releases/v0.1.0/` (copy of the frozen engine, "do not edit") | Evaluated in Objective 4. Official result: 55 findings, 45 correct, 10 false positives, 5 missed. Never changed. |
| 0.1.1 | `src/` (live) | Sponsor-review update, December 2026: blank employee IDs in payroll rows (`COMPLETE-PAYROLLID`), exact-decimal rounding tolerance, pay-period-aware scoring. See `CHANGES_v0.1.1.md` and `evaluation/ADDENDUM_v0.1.1.md`. |

The two versions are never imported together: `evaluation/run_engine.py` runs each in its own process.

## Accuracy evaluation (Objective 4)

    python3 evaluation/freeze.py verify 0.1.0          # official rules and thresholds still frozen?
    python3 evaluation/freeze.py verify 0.1.1
    python3 evaluation/run_evaluation.py               # official method: v0.1.0 on eval_set_v1 (reproduces the official numbers)
    python3 evaluation/posthoc_adjustment.py <run_id>  # re-score with 3 documented key corrections
    python3 evaluation/rescore.py <run_id>             # scoring A / B / C of the same saved findings
    python3 evaluation/run_evaluation.py --engine 0.1.1 --scoring period-aware --key corrected
                                                       # v0.1.1 rerun on ALREADY SEEN data (results_v0.1.1/)

`evaluation/EVALUATION_REPORT.md` is the write-up: method, official results, every false positive and miss
explained, limitations. `eval_set_v1/` is a separate 150-employee set (50 injected faults, 21 control records);
the 15 seeded demo cases in `data/synthetic` stay as a regression test. Rules were frozen first
(`frozen_rules.json`); the evaluation refuses to run if they or the dataset change.

## Test it

    python3 -m unittest discover -s tests -t .      # or:  pytest

`tests/test_answer_key.py` is the Objective 2 acceptance test: it runs the engine on
`data/synthetic/` and asserts every seeded issue in `answer_key.csv` is found, nothing else
is flagged, and period and severity match. The other test files cover each check on tiny
fixtures (including cases that must NOT be flagged), configurable thresholds, structure
errors, run IDs, manifests, reproducibility, and that inputs are never modified.

## How it works

1. **Structure first** (`loader.py`): required files and columns, ragged rows, empty files. Any
   structure error stops the run before business checks (`STRUCT-*` findings).
2. **Business checks** (`checks.py`), one function per category. A check only judges rows that
   passed completeness and validity, so one broken field gives one finding, not a cascade.

| Sponsor dimension | Category | Rule IDs |
|---|---|---|
| Completeness | completeness | COMPLETE-JURISDICTION, COMPLETE-MASTERFIELD, COMPLETE-PAYROLLID (v0.1.1), COMPLETE-PAYVALUE, COMPLETE-PERIOD |
| Reference integrity | uniqueness_and_references | UNIQ-DUPROW, UNIQ-DUPMASTER, REF-NOMASTER |
| Accuracy (validity of values) | validity | VALID-NONNUMERIC, VALID-NEGHOURS, VALID-NEGAMOUNT, VALID-DATEORDER, VALID-DATEFORMAT, VALID-ENUM |
| Consistency (gross/net recalculation is calculation accuracy against the documented rules) | consistency, period_comparison | CONSIST-GROSSPAY, CONSIST-NETPAY, CONSIST-TERMINATED-PAID, PERIOD-MATERIALCHANGE |
| Timeliness, scoped as **effective date applicability** (submission timeliness is out of scope: the data has no submission timestamps) | rule_applicability | RULE-<JURISDICTION>-MINWAGE, plus the catalog rule ID for a rule with no effective date |
| Comprehensiveness | comprehensiveness | COMPREHENSIVE-MISSINGPERIOD |
| Frequency | frequency | FREQ-GAP, FREQ-OVERLAP |

Severity: `error` = hard rule violation. `review` = needs a human decision (period-change
alerts, effective-date crossings, gaps, missing periods, rules without dates, and a Terminated employee who is paid, because a final payment can be legitimate). A duplicate group produces **one** finding that lists every affected file line. Every rule ID is documented in `docs/check_catalog.csv`.

## Configurable (config.example.json)

`rounding_tolerance` (default 0.01; compared with exact decimals, so a difference of exactly 0.01 is accepted and 0.011 is flagged), `period_change_threshold` (0.20, a change *above* it is
flagged), `overtime_multiplier` (1.5).

## Design assumptions (state these in the report)

- The employee master is a snapshot as of the **latest** period, so a Terminated employee is
  flagged only for rows in the latest period.
- Only **Active** employees are expected to have a row in every period.
- Minimum wage is checked for hourly employees only; proration across an effective date is not
  supported, so a crossing period at a rate between the old and new wage goes to review.
- Rows with a completeness or validity problem skip arithmetic, period-change, and rule checks.
- Official v0.1.0 scoring matched a finding to the answer key on employee ID + rule ID. Period-aware scoring (v0.1.1 and the reruns) also requires the same pay period; the official result is reported under the original matching and the stricter one separately.
- The answer key lives in `evaluation/`, apart from the engine inputs in `data/synthetic/`; the engine never reads it.
- Verifying the hours or rates themselves would need an independent source such as an approved time record; the engine checks validity and recalculation only.

## Layout

    src/payroll_validator/   config.py loader.py context.py checks.py engine.py models.py __main__.py
                             review_store.py dashboard_data.py
    app/streamlit_app.py     review dashboard (thin UI over the tested modules)
    review/                  review.db (created on first launch)
    tests/                   unit + evidence + answer-key tests
    data/synthetic/          engine inputs: employee master, payroll files, rule catalog, data dictionary
    evaluation/              answer_key.csv (never read by the engine)
    docs/                    check_catalog.csv (every rule ID the engine can emit)
    runs/                    one folder per run


## Blank employee ID in a payroll row
Engine v0.1.0 did not raise a finding for a payroll row whose employee_id is blank (found after the Objective 4
evaluation; documented in evaluation/EVALUATION_REPORT.md, which describes v0.1.0). Engine v0.1.1 reports it as
`COMPLETE-PAYROLLID`. That check is verified by unit tests (`tests/test_v011_fixes.py`) only, because the evaluation
set has no such row. See `CHANGES_v0.1.1.md` and `evaluation/ADDENDUM_v0.1.1.md`.

## Dashboard totals
The Overview tab shows records checked (all rows in the input files), records with issues (distinct source rows cited
by at least one finding) and employees with findings. The run summary CSV includes the same totals.
