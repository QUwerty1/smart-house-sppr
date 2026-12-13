import unittest

from smart_house_sppr.clips_runtime import run_clips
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


class AcceptanceTests(unittest.TestCase):
    def test_r07_requires_confirmed_eco_support(self) -> None:
        matched = run_consultation({"DeviceContext": {"device.mode": "normal", "device.capabilities": "eco"}})
        unknown = run_consultation({"DeviceContext": {"device.mode": "normal"}})
        unsupported = run_consultation({"DeviceContext": {"device.mode": "normal", "device.capabilities": "unsupported"}})
        self.assertIn("ac_eco", {item.measure.code for item in matched.recommendations})
        self.assertNotIn("ac_eco", {item.measure.code for item in unknown.recommendations})
        self.assertNotIn("ac_eco", {item.measure.code for item in unsupported.recommendations})

    def test_native_runtime_isolated_between_consultations(self) -> None:
        first = run_clips({"DeviceContext": {"device.mode": "normal", "device.capabilities": "eco"}})
        second = run_clips({"DeviceContext": {"Device.mode": "away"}})
        self.assertIn("R07", {item.rule_id for item in first})
        self.assertNotIn("R07", {item.rule_id for item in second})

    def test_critical_device_cannot_be_disabled(self) -> None:
        device = Device("heater", "home", "room", "Heater", DeviceProfile("p", DeviceType.ELECTRIC_HEATER, "Heater"), available=True)
        recommendation = Recommendation("r", "heater", SavingMeasure("off", "Off", required_capabilities=("heating",)), RecommendationStatus.ELIGIBLE)
        preferences = UserPreferences("u", "home", protected_capabilities=frozenset({"heating"}))
        result = __import__("smart_house_sppr.energy", fromlist=["check_constraints"]).check_constraints(recommendation, device, preferences)
        self.assertFalse(result.allowed)
        self.assertIn("protected_capability", result.reasons)

    def test_unknown_saving_is_not_substituted_in_target(self) -> None:
        device = Device("d", "home", "room", "Device", DeviceProfile("p", DeviceType.OTHER, "Device"), available=True)
        recommendation = Recommendation("r", "d", SavingMeasure("m", "M"), RecommendationStatus.ELIGIBLE, saving_kwh=UNKNOWN)
        result = optimize((recommendation,), (device,), mode="target", baseline_kwh=10, target_kwh=5)
        self.assertIs(result.plan.saving_kwh, UNKNOWN)
        self.assertNotEqual(result.plan.target_status.value, "achieved")


if __name__ == "__main__":
    unittest.main()
