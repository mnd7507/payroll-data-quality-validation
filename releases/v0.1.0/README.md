# Engine v0.1.0 (frozen original)

This folder is an exact copy of the validation engine as it was frozen on 30 November 2026 and used for the
official Objective 4 evaluation (run RUN-20261130T220310Z-fe0abb). Do not edit anything in it.

* `evaluation/frozen_rules.json` holds the SHA-256 of the eight files that decide what the engine flags. Those files
  are here at the same relative paths, so `python3 evaluation/freeze.py verify 0.1.0` checks this archive.
* The live engine in `src/payroll_validator/` is version 0.1.1 (see `CHANGES_v0.1.1.md`).
* Reproduce the official run with `python3 evaluation/run_evaluation.py` (defaults to this archived engine).
