import unittest
from datetime import datetime

from smart_house_sppr.domain import (
    FACT_DICTIONARY,
    UNKNOWN,
    Consultation,
    ConsultationMode,
    Device,
    DeviceCapability,
    DeviceProfile,
    DeviceType,
    FactType,
    Home,
    Recommendation,
    RecommendationStatus,
    Room,
    SavingMeasure,
    SupportStatus,
    make_fact,
)


class DomainTests(unittest.TestCase):
    def test_unknown_is_not_false_or_zero(self) -> None:
        self.assertIsNot(UNKNOWN, False)
        self.assertIsNot(UNKNOWN, 0)
        with self.assertRaises(TypeError):
            bool(UNKNOWN)

    def test_home_validates_ownership_and_unique_ids(self) -> None:
        room = Room("room-1", "home-1", "Living room")
        profile = DeviceProfile("profile-1", DeviceType.LIGHT, "Light")
        device = Device("light-1", "home-1", "room-1", "Ceiling light", profile)
        home = Home("home-1", "Home", (room,), (device,))
        self.assertEqual(home.devices[0].room_id, "room-1")
        with self.assertRaises(ValueError):
            Home("home-1", "Home", (room, room))

    def test_unknown_capability_does_not_mean_unsupported(self) -> None:
        capability = DeviceCapability("eco", SupportStatus.UNKNOWN)
        self.assertEqual(capability.status, SupportStatus.UNKNOWN)
        self.assertIsNot(capability.status, SupportStatus.UNSUPPORTED)

    def test_measure_and_recommendation_preserve_unknown_saving(self) -> None:
        measure = SavingMeasure("enable_eco", "Enable ECO")
        recommendation = Recommendation(
            "rec-1", "ac-1", measure, RecommendationStatus.ELIGIBLE
        )
        self.assertIs(recommendation.saving_kwh, UNKNOWN)

    def test_fact_dictionary_rejects_untrusted_fields(self) -> None:
        with self.assertRaises(ValueError):
            make_fact(FactType.DEVICE_CONTEXT, {"device.arbitrary_code": "bad"})
        fact = make_fact(FactType.DEVICE_CONTEXT, {"device.id": "ac-1"})
        self.assertEqual(fact.values["device.id"], "ac-1")
        self.assertIn(FactType.INFERENCE_TRACE, FACT_DICTIONARY)

    def test_consultation_requires_valid_period_and_ruleset(self) -> None:
        consultation = Consultation(
            id="consultation-1",
            home_id="home-1",
            ruleset_version=1,
            mode=ConsultationMode.ANALYSIS,
            period_start=datetime(2026, 1, 1).date(),
            period_end=datetime(2026, 2, 1).date(),
        )
        self.assertEqual(consultation.status.value, "pending")
        with self.assertRaises(ValueError):
            Consultation(
                "bad", "home-1", 0, ConsultationMode.ANALYSIS,
                consultation.period_start, consultation.period_end,
            )


if __name__ == "__main__":
    unittest.main()
