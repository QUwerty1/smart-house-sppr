import unittest
from datetime import datetime

from smart_house_sppr.domain import (
    UNKNOWN,
    Device,
    DeviceCapability,
    DeviceProfile,
    DeviceType,
    EnergyObservation,
    EstimateSource,
    MeasureConflictGroup,
    Recommendation,
    RecommendationStatus,
    SavingMeasure,
    SupportStatus,
    TargetStatus,
    UserPreferences,
)
from smart_house_sppr.energy import (
    check_constraints,
    energy_from_power,
    observation_energy,
    optimize,
)
from smart_house_sppr.explanations import explain_recommendation


class EnergyTests(unittest.TestCase):
    def setUp(self) -> None:
        profile = DeviceProfile("p", DeviceType.LIGHT, "Light")
        self.device = Device(
            "light-1", "home-1", "room-1", "Light", profile,
            (DeviceCapability("remote_control", SupportStatus.SUPPORTED, "api"),),
            available=True,
        )

    def recommendation(self, code: str, saving=UNKNOWN, group=MeasureConflictGroup.NONE, cost=0.0):
        return Recommendation(
            code, self.device.id, SavingMeasure(code, code, conflict_group=group, comfort_cost=cost),
            RecommendationStatus.ELIGIBLE, saving_kwh=saving,
            estimate_source=EstimateSource.EXPERT if saving is not UNKNOWN else EstimateSource.UNKNOWN,
        )

    def test_power_formula_and_unknown(self) -> None:
        result = energy_from_power(150, 2)
        self.assertEqual(result.kwh, 0.3)
        self.assertIs(energy_from_power(UNKNOWN, 2).kwh, UNKNOWN)

    def test_observation_prefers_measured_consumption(self) -> None:
        observation = EnergyObservation(
            "o", "light-1", datetime(2026, 1, 1), datetime(2026, 1, 2),
            consumption_kwh=4.2, average_power_w=1, source=EstimateSource.MEASUREMENT,
        )
        result = observation_energy(observation)
        self.assertEqual(result.kwh, 4.2)
        self.assertEqual(result.source, EstimateSource.MEASUREMENT)

    def test_unknown_capability_is_not_eligible(self) -> None:
        device = Device("d", "home-1", "room-1", "D", DeviceProfile("p2", DeviceType.OTHER, "D"))
        rec = Recommendation("r", "d", SavingMeasure("m", "M", ("eco",)), RecommendationStatus.ELIGIBLE, saving_kwh=1)
        result = check_constraints(rec, device, UserPreferences("u", "home-1"))
        self.assertFalse(result.allowed)
        self.assertFalse(result.confirmed)
        self.assertIn("capability_unknown:eco", result.reasons)

    def test_optimizer_does_not_double_count_modes(self) -> None:
        first = self.recommendation("low", 2, MeasureConflictGroup.LIGHTING_LEVEL)
        second = self.recommendation("off", 3, MeasureConflictGroup.LIGHTING_LEVEL)
        result = optimize((first, second), (self.device,), mode="balanced")
        self.assertEqual(result.plan.saving_kwh, 3)
        self.assertEqual(len(result.plan.recommendations), 1)

    def test_target_is_not_confirmed_when_saving_is_unknown(self) -> None:
        result = optimize(
            (self.recommendation("unknown"),), (self.device,), mode="target",
            baseline_kwh=10, target_kwh=5,
        )
        self.assertEqual(result.plan.target_status, TargetStatus.NOT_CONFIRMED)
        self.assertIs(result.plan.saving_kwh, UNKNOWN)
        self.assertEqual(tuple(item.id for item in result.plan.recommendations), ("unknown",))

    def test_explanation_keeps_unknown_explicit(self) -> None:
        explanation = explain_recommendation(self.recommendation("eco"))
        self.assertIn("неизвестна", explanation.why)
        self.assertIn("eco", explanation.what)


if __name__ == "__main__":
    unittest.main()
