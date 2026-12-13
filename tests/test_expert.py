import unittest

from smart_house_sppr.expert import run_consultation


class ExpertTests(unittest.TestCase):
    def test_r07_proposes_eco_only_when_conditions_match(self):
        result = run_consultation({"DeviceContext": {"device.mode": "normal", "device.capabilities": "eco"}})
        self.assertIn("ac_eco", {r.measure.code for r in result.recommendations})
        r07_trace = next(t for t in result.trace if t.rule_id == "R07")
        self.assertIn("DeviceContext.device.mode eq 'normal'", r07_trace.matched_fact_ids)
        self.assertIn("DeviceContext.device.capabilities eq 'eco'", r07_trace.matched_fact_ids)

    def test_unknown_does_not_propose_r07(self):
        result = run_consultation({"DeviceContext": {"device.mode": "normal"}})
        self.assertNotIn("ac_eco", {r.measure.code for r in result.recommendations})


if __name__ == "__main__":
    unittest.main()
