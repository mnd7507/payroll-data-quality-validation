"""Every rule ID the engine can emit must be documented in the check catalog."""
import os
import re
import unittest

from tests.helpers import run_case  # noqa: F401  (sets sys.path)
from payroll_validator.check_catalog import CHECKS

SRC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src", "payroll_validator")
PATTERN = re.compile(r'"((?:STRUCT|COMPLETE|UNIQ|REF|VALID|CONSIST|PERIOD|COMPREHENSIVE|FREQ)-[A-Z-]+)"')


class CheckCatalog(unittest.TestCase):
    def test_every_rule_id_in_source_is_documented(self):
        documented = {c[0] for c in CHECKS}
        used = set()
        for fn in ("checks.py", "loader.py"):
            with open(os.path.join(SRC, fn)) as f:
                used |= set(PATTERN.findall(f.read()))
        self.assertTrue(used, "no rule IDs found; pattern broken")
        self.assertEqual(sorted(used - documented), [])

    def test_catalog_has_no_unused_fixed_ids(self):
        used = ""
        for fn in ("checks.py", "loader.py"):
            with open(os.path.join(SRC, fn)) as f:
                used += f.read()
        for rule_id, *_ in CHECKS:
            if "<" not in rule_id:
                self.assertIn(f'"{rule_id}"', used, rule_id)


if __name__ == "__main__":
    unittest.main()
