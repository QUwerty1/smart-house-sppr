import json
import unittest
from pathlib import Path

from smart_house_sppr.knowledge import (
    RuleValidationError,
    compile_ruleset,
    validate_ruleset,
)


class KnowledgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.payload = json.loads(
            (Path(__file__).parents[1] / "data" / "initial_rules.json").read_text()
        )

    def test_all_documented_rules_validate_and_compile(self) -> None:
        rules = validate_ruleset(self.payload)
        source = compile_ruleset(self.payload)
        self.assertEqual(len(rules), 58)
        self.assertEqual(source.count("(defrule R"), 58)

    def test_unknown_field_is_rejected(self) -> None:
        bad = {"rules": [{
            "id": "R99", "revision": 1,
            "conditions": {"leaf": {
                "fact_type": "DeviceContext", "field": "device.arbitrary",
                "operator": "eq", "value": "x",
            }},
            "conclusions": [{"type": "propose_measure", "measure": "m"}],
        }]}
        with self.assertRaises(RuleValidationError):
            validate_ruleset(bad)

    def test_duplicate_rule_ids_are_rejected(self) -> None:
        payload = {"rules": [self.payload["rules"][0], self.payload["rules"][0]]}
        with self.assertRaises(RuleValidationError):
            validate_ruleset(payload)


if __name__ == "__main__":
    unittest.main()
