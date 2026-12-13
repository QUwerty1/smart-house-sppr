import unittest

from smart_house_sppr.expert import run_consultation
from smart_house_sppr.rules import load_rules


class ExpertTests(unittest.TestCase):
    def test_r07_proposes_eco_only_when_conditions_match(self):
        result = run_consultation(load_rules(), {"DeviceContext": {"device.mode": "normal", "device.capabilities": "eco"}})
        self.assertIn("ac_eco", {r.measure.code for r in result.recommendations})
        self.assertTrue(any(t.rule_id == "R07" for t in result.trace))

    def test_unknown_does_not_propose_r07(self):
        result = run_consultation(load_rules(), {"DeviceContext": {"device.mode": "normal"}})
        self.assertNotIn("ac_eco", {r.measure.code for r in result.recommendations})


if __name__ == "__main__":
    unittest.main()
