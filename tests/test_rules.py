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

    def test_every_documented_rule_has_positive_and_negative_witness(self):
        import json
        rules = json.loads((Path(__file__).parents[1] / "data" / "initial_rules.json").read_text())["rules"]

        def all_leaves(node):
            if "leaf" in node:
                return [node["leaf"]]
            children = node.get("all", node.get("any", []))
            result = []
            for child in children:
                result.extend(all_leaves(child))
            return result

        def witness_value(leaf, negative=False):
            value = leaf["value"]
            if leaf["operator"] == "eq":
                if not negative:
                    return value
                if isinstance(value, bool):
                    return not value
                return "__different__"
            if leaf["operator"] in {"gt", "gte"}:
                return value - 1 if negative else value + 1
            if leaf["operator"] in {"lt", "lte"}:
                return value + 1 if negative else value - 1
            if leaf["operator"] == "neq":
                return value if negative else "__different__"
            raise AssertionError(leaf["operator"])

        for rule in rules:
            leaves = all_leaves(rule["conditions"])
            positive = {}
            negative = {}
            for leaf in leaves:
                positive.setdefault(leaf["fact_type"], {})[leaf["field"]] = witness_value(leaf)
                negative.setdefault(leaf["fact_type"], {})[leaf["field"]] = witness_value(leaf, True)
            self.assertIn(rule["id"], {item.rule_id for item in run_clips(positive)}, rule["id"])
            self.assertNotIn(rule["id"], {item.rule_id for item in run_clips(negative)}, rule["id"])




if __name__ == "__main__":
    unittest.main()
