"""Documentation of every rule ID the engine can emit (the 'check catalog').

Kept separate from data/synthetic/rule_catalog.csv, which holds the synthetic
*jurisdiction* rules (minimum wage, surcharge). tests/test_check_catalog.py
fails if the engine emits a rule ID that is not documented here.
"""
import csv

# rule_id, category, severity, description
CHECKS = [
    ("STRUCT-FILEMISSING", "structure", "error", "An input file is missing; the run stops."),
    ("STRUCT-MISSINGCOLUMN", "structure", "error", "A required column is missing; the run stops."),
    ("STRUCT-EMPTYFILE", "structure", "error", "A file has a header but no data rows."),
    ("STRUCT-RAGGEDROW", "structure", "error", "A row has more or fewer values than the header."),
    ("COMPLETE-JURISDICTION", "completeness", "error", "Employee master row has no jurisdiction."),
    ("COMPLETE-MASTERFIELD", "completeness", "error", "Another required employee master field is blank."),
    ("COMPLETE-PAYROLLID", "completeness", "error", "Payroll row has no employee_id (added in v0.1.1)."),
    ("COMPLETE-PERIOD", "completeness", "error", "Payroll row has no period_start or period_end."),
    ("COMPLETE-PAYVALUE", "completeness", "error", "A pay field required for the employee's pay basis is blank."),
    ("UNIQ-DUPROW", "uniqueness_and_references", "error",
     "Same employee-period key appears more than once. One finding per duplicate group, listing every affected row."),
    ("UNIQ-DUPMASTER", "uniqueness_and_references", "error", "employee_id appears more than once in the master."),
    ("REF-NOMASTER", "uniqueness_and_references", "error", "Payroll row has no matching employee master record."),
    ("VALID-NONNUMERIC", "validity", "error", "A numeric field holds a non-numeric value."),
    ("VALID-NEGHOURS", "validity", "error", "Regular or overtime hours are negative."),
    ("VALID-NEGAMOUNT", "validity", "error", "A rate, salary or pay amount is negative."),
    ("VALID-DATEORDER", "validity", "error", "period_end is earlier than period_start."),
    ("VALID-DATEFORMAT", "validity", "error", "A period date is not a valid YYYY-MM-DD date."),
    ("VALID-ENUM", "validity", "error", "employment_status or pay_basis is not an allowed value."),
    ("CONSIST-GROSSPAY", "consistency", "error",
     "Gross pay differs from the documented formula by more than the rounding tolerance (calculation accuracy)."),
    ("CONSIST-NETPAY", "consistency", "error", "Net pay differs from gross minus deductions beyond tolerance."),
    ("CONSIST-TERMINATED-PAID", "consistency", "review",
     "Terminated employee has a payroll row in the latest period. A final payment can be legitimate."),
    ("PERIOD-MATERIALCHANGE", "period_comparison", "review",
     "Gross pay changed by more than the configured threshold versus the prior period."),
    ("RULE-<JURISDICTION>-MINWAGE", "rule_applicability", "error / review",
     "Hourly rate is below the minimum wage in force (error), or the period crosses a rule's effective "
     "date and the rate is valid only before it (review). Effective date applicability, not submission timeliness."),
    ("<catalog rule_id>", "rule_applicability", "review",
     "A rule in rule_catalog.csv has a blank or invalid effective date, so it cannot safely be applied."),
    ("COMPREHENSIVE-MISSINGPERIOD", "comprehensiveness", "review", "An Active employee has no payroll row in a period."),
    ("FREQ-GAP", "frequency", "review", "Days between consecutive periods are not covered by any period."),
    ("FREQ-OVERLAP", "frequency", "error", "A period starts before the prior period ended."),
]


def write_csv(path):
    with open(path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["rule_id", "category", "severity", "description"])
        w.writerows(CHECKS)


if __name__ == "__main__":
    import sys
    write_csv(sys.argv[1])
