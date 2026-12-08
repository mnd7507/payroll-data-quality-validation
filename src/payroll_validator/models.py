from dataclasses import dataclass, asdict

SEVERITY_ERROR = "error"      # hard rule violation
SEVERITY_REVIEW = "review"    # needs a human decision; not automatically wrong

# check category -> sponsor data quality dimension
DIMENSION = {
    "structure": "Structure",
    "completeness": "Completeness",
    "uniqueness_and_references": "Reference integrity",
    "validity": "Accuracy",
    "consistency": "Consistency",
    "period_comparison": "Consistency",
    "rule_applicability": "Effective date applicability",
    "comprehensiveness": "Comprehensiveness",
    "frequency": "Frequency",
}

FINDING_COLUMNS = ["finding_id", "run_id", "severity", "dimension", "category", "rule_id",
                   "employee_id", "jurisdiction", "period_start", "period_end", "field",
                   "observed_value", "expected_value_or_condition", "explanation",
                   "source_file", "source_row"]


@dataclass
class Finding:
    category: str
    rule_id: str
    severity: str
    explanation: str
    employee_id: str = ""
    jurisdiction: str = ""
    period_start: str = ""
    period_end: str = ""
    field: str = ""
    observed_value: str = ""
    expected_value_or_condition: str = ""
    source_file: str = ""
    source_row: str = ""
    finding_id: str = ""
    run_id: str = ""

    @property
    def dimension(self):
        return DIMENSION[self.category]

    def as_row(self):
        d = asdict(self)
        d["dimension"] = self.dimension
        return {k: ("" if d[k] is None else d[k]) for k in FINDING_COLUMNS}
