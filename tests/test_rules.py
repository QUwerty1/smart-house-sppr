import unittest
from pathlib import Path

from smart_house_sppr.clips_runtime import run_clips


class RuleTests(unittest.TestCase):

    def test_clips_source_contains_all_documented_rule_ids(self):
        source = (Path(__file__).parents[1] / "data" / "rules.clp").read_text(encoding="utf-8")
        self.assertEqual(source.count("(defrule R"), 58)

    def test_r07_matches_in_native_clips_runtime(self):
        result = run_clips({"DeviceContext": {"device.mode": "normal", "device.capabilities": "eco"}})
        self.assertIn("R07", {item.rule_id for item in result})
        r07 = next(item for item in result if item.rule_id == "R07")
        self.assertEqual(r07.conclusions[0].payload["measure"], "ac_eco")
        self.assertNotIn("R07", {item.rule_id for item in run_clips({"DeviceContext": {"device.mode": "normal", "device.capabilities": "unsupported"}})})

    def test_unknown_value_does_not_match(self):
        result = run_clips({"DeviceContext": {"device.mode": "normal"}})
        self.assertNotIn("R07", {item.rule_id for item in result})

    def test_numeric_condition_and_any_condition_match(self):
        result = run_clips({"RoomContext": {"room.illuminance_lux": 350, "room.presence": "absent"}})
        rule_ids = {item.rule_id for item in result}
        self.assertIn("R02", rule_ids)
        self.assertIn("R24", rule_ids)




if __name__ == "__main__":
    unittest.main()
