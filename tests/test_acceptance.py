import unittest

from smart_house_sppr.domain import (
    UNKNOWN,
    Device,
    DeviceProfile,
    DeviceType,
    Recommendation,
    RecommendationStatus,
    SavingMeasure,
    UserPreferences,
)
from smart_house_sppr.energy import optimize
from smart_house_sppr.expert import run_consultation
from smart_house_sppr.rules import EvaluationLimitError, evaluate, load_rules, validate
from smart_house_sppr.ruleset import RulesetProvider


def rule(rule_id: str, condition: dict, conclusion: dict) -> dict:
    return {
        "id": rule_id,
        "revision": 1,
        "category": "strategy",
        "priority": 1,
        "description": rule_id,
        "conditions": condition,
        "conclusions": [conclusion],
    }


class AcceptanceTests(unittest.TestCase):
    def test_r07_requires_confirmed_eco_support(self) -> None:
        rules = load_rules()
        matched = run_consultation(rules, {"DeviceContext": {"device.mode": "normal", "device.capabilities": "eco"}})
        unknown = run_consultation(rules, {"DeviceContext": {"device.mode": "normal", "device.capabilities": UNKNOWN}})
        unsupported = run_consultation(rules, {"DeviceContext": {"device.mode": "normal", "device.capabilities": "unsupported"}})
        self.assertIn("ac_eco", {item.measure.code for item in matched.recommendations})
        self.assertNotIn("ac_eco", {item.measure.code for item in unknown.recommendations})
        self.assertNotIn("ac_eco", {item.measure.code for item in unsupported.recommendations})

    def test_critical_device_cannot_be_disabled(self) -> None:
        device = Device("heater", "home", "room", "Heater", DeviceProfile("p", DeviceType.ELECTRIC_HEATER, "Heater"), available=True)
        recommendation = Recommendation("r", "heater", SavingMeasure("off", "Off", required_capabilities=("heating",)), RecommendationStatus.ELIGIBLE)
        preferences = UserPreferences("u", "home", protected_capabilities=frozenset({"heating"}))
        result = __import__("smart_house_sppr.energy", fromlist=["check_constraints"]).check_constraints(recommendation, device, preferences)
        self.assertFalse(result.allowed)
        self.assertIn("protected_capability", result.reasons)

    def test_same_measure_from_multiple_rules_is_one_recommendation(self) -> None:
        raw = [
            rule("R90", {"leaf": {"fact_type": "DeviceContext", "field": "device.mode", "operator": "eq", "value": "normal"}}, {"type": "propose_measure", "measure": "ac_eco"}),
            rule("R91", {"leaf": {"fact_type": "DeviceContext", "field": "device.available", "operator": "eq", "value": True}}, {"type": "propose_measure", "measure": "ac_eco"}),
        ]
        result = run_consultation(validate(raw), {"DeviceContext": {"device.mode": "normal", "device.available": True}})
        self.assertEqual(len(result.recommendations), 1)
        self.assertEqual(result.recommendations[0].rule_ids, ("R90", "R91"))

    def test_derived_fact_enables_next_rule(self) -> None:
        raw = [
            rule("R90", {"leaf": {"fact_type": "DeviceContext", "field": "device.mode", "operator": "eq", "value": "normal"}}, {"type": "derive_fact", "fact_type": "Strategy", "values": {"strategy.mode": "balanced"}}),
            rule("R91", {"leaf": {"fact_type": "Strategy", "field": "strategy.mode", "operator": "eq", "value": "balanced"}}, {"type": "propose_measure", "measure": "analysis_plan"}),
        ]
        result = evaluate(validate(raw), {"DeviceContext": {"device.mode": "normal"}})
        self.assertEqual([item.rule_id for item in result], ["R90", "R91"])
        self.assertEqual(result[0].derived_facts, ("Strategy",))

    def test_inference_limit_is_explicit(self) -> None:
        raw = [rule("R90", {"leaf": {"fact_type": "DeviceContext", "field": "device.mode", "operator": "eq", "value": "normal"}}, {"type": "derive_fact", "fact_type": "Strategy", "values": {"strategy.mode": "balanced"}}), rule("R91", {"leaf": {"fact_type": "Strategy", "field": "strategy.mode", "operator": "eq", "value": "balanced"}}, {"type": "propose_measure", "measure": "analysis_plan"})]
        with self.assertRaises(EvaluationLimitError):
            evaluate(validate(raw), {"DeviceContext": {"device.mode": "normal"}}, max_steps=1)

    def test_parallel_evaluations_do_not_share_derived_facts(self) -> None:
        raw = [
            rule("R90", {"leaf": {"fact_type": "DeviceContext", "field": "device.mode", "operator": "eq", "value": "normal"}}, {"type": "derive_fact", "fact_type": "Strategy", "values": {"strategy.mode": "balanced"}}),
            rule("R91", {"leaf": {"fact_type": "Strategy", "field": "strategy.mode", "operator": "eq", "value": "balanced"}}, {"type": "propose_measure", "measure": "analysis_plan"}),
        ]
        parsed = validate(raw)
        first = evaluate(parsed, {"DeviceContext": {"device.mode": "normal"}})
        second = evaluate(parsed, {"DeviceContext": {"device.mode": "away"}})
        self.assertEqual([item.rule_id for item in first], ["R90", "R91"])
        self.assertEqual(second, ())

    def test_failed_publication_preserves_snapshot_and_old_consultation_version(self) -> None:
        provider = RulesetProvider(load_rules())
        old = provider.active()
        with self.assertRaises(ValueError):
            provider.publish([{"id": "R99"}])
        self.assertIs(provider.active(), old)
        self.assertEqual(old.version, 1)

    def test_unknown_saving_is_not_substituted_in_target(self) -> None:
        device = Device("d", "home", "room", "Device", DeviceProfile("p", DeviceType.OTHER, "Device"), available=True)
        recommendation = Recommendation("r", "d", SavingMeasure("m", "M"), RecommendationStatus.ELIGIBLE, saving_kwh=UNKNOWN)
        result = optimize((recommendation,), (device,), mode="target", baseline_kwh=10, target_kwh=5)
        self.assertIs(result.plan.saving_kwh, UNKNOWN)
        self.assertNotEqual(result.plan.target_status.value, "achieved")


if __name__ == "__main__":
    unittest.main()
