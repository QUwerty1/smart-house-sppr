import unittest

from smart_house_sppr.clips_runtime import run_clips
from smart_house_sppr.domain import UNKNOWN
from smart_house_sppr.rules import (
    RuleValidationError,
    compile,
    evaluate,
    load_rules,
    validate,
)
from smart_house_sppr.ruleset import RulesetProvider


class RuleTests(unittest.TestCase):
    def test_full_catalogue_compiles(self):
        rules = load_rules()
        self.assertGreaterEqual(len(rules), 40)
        rendered = compile(rules).source
        self.assertIn("defrule R07", rendered)
        self.assertIn("(and ", rendered)
        self.assertIn("(or ", rendered)

    def test_rules_load_in_real_clipspy_environment(self):
        result = run_clips(load_rules(), {"DeviceContext": {"device.mode": "normal", "device.capabilities": "eco"}})
        self.assertIn("R07", {item.rule_id for item in result})
        self.assertNotIn("R07", {item.rule_id for item in run_clips(load_rules(), {"DeviceContext": {"device.mode": "normal", "device.capabilities": "unsupported"}})})

    def test_unknown_never_matches(self):
        rule = next(r for r in load_rules() if r.id == "R07")
        self.assertEqual(evaluate((rule,), {"DeviceContext": {"device.eco_supported": UNKNOWN}}), ())

    def test_in_operator_is_validated_and_evaluated(self):
        raw = [{"id": "R99", "revision": 1, "category": "lighting", "priority": 1,
                "description": "test", "conditions": {"leaf": {"fact_type": "DeviceContext", "field": "device.mode", "operator": "in", "value": ["eco", "normal"]}},
                "conclusions": [{"type": "propose_measure", "measure": "ac_eco"}]}]
        rule = validate(raw)[0]
        self.assertEqual(len(evaluate((rule,), {"DeviceContext": {"device.mode": "eco"}})), 1)

    def test_publication_is_atomic(self):
        provider = RulesetProvider(load_rules())
        version = provider.active().version
        with self.assertRaises(RuleValidationError):
            provider.publish([{"id": "R99", "revision": 1}])
        self.assertEqual(provider.active().version, version)


if __name__ == "__main__":
    unittest.main()
