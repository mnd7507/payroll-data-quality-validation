"""Run configuration. Every value that changes check behaviour lives here so
a run can be reproduced exactly from its saved manifest."""
from dataclasses import dataclass, field, asdict
import json


@dataclass
class Config:
    # |computed - reported| above this (in currency units) is a mismatch
    rounding_tolerance: float = 0.01
    # absolute fractional change vs. the prior period that triggers an alert
    period_change_threshold: float = 0.20
    overtime_multiplier: float = 1.5
    allowed_statuses: tuple = ("Active", "On Leave", "Terminated")
    allowed_pay_basis: tuple = ("hourly", "salary")
    # statuses expected to have a payroll row in every period
    expected_paid_statuses: tuple = ("Active",)

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_json(cls, path):
        with open(path) as f:
            data = json.load(f)
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        for k in ("allowed_statuses", "allowed_pay_basis", "expected_paid_statuses"):
            if k in known:
                known[k] = tuple(known[k])
        return cls(**known)
