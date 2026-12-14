import tempfile
import unittest

from fastapi.testclient import TestClient

from smart_house_sppr.api import create_app


class ApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.client = TestClient(create_app())

    def test_demo_home_is_seeded(self) -> None:
        homes = self.client.get("/api/homes").json()["items"]
        self.assertEqual(homes[0]["id"], "demo-home")
        self.assertTrue(homes[0]["devices"])

    def test_persisted_consultation_is_loaded(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".sqlite") as database:
            first = TestClient(create_app(database.name))
            response = first.post("/api/consultations", json={
                "home_id": "demo-home", "mode": "analysis",
                "period": {"start": "2026-01-01", "end": "2026-01-02"}, "facts": {},
            })
            consultation_id = response.json()["consultationId"]
            second = TestClient(create_app(database.name))
            self.assertEqual(second.get(f"/api/consultations/{consultation_id}").status_code, 200)

    def test_devices_are_persisted_in_sqlite(self) -> None:
        with tempfile.NamedTemporaryFile(suffix=".sqlite") as database:
            first = TestClient(create_app(database.name))
            first.post("/api/homes", json={"id": "stored-home"})
            first.post("/api/homes/stored-home/devices", json={"id": "stored-device", "name": "Lamp", "settings": {"device.settings": "bright"}})
            second = TestClient(create_app(database.name))
            devices = second.get("/api/homes/stored-home/devices")
            # Homes are logical containers; device rows are durable.
            self.assertEqual(devices.status_code, 200)
            self.assertEqual(devices.json()[0]["id"], "stored-device")

    def test_profile_and_device_lifecycle(self) -> None:
        profile = self.client.post("/api/profiles", json={"name": "Кондиционер", "device_type": "air_conditioning"})
        self.assertEqual(profile.status_code, 200)
        home = self.client.post("/api/homes", json={"id": "home-api", "name": "Тестовый дом"})
        self.assertEqual(home.status_code, 200)
        device = self.client.post(
            "/api/homes/home-api/devices",
            json={"id": "ac-api", "profile_id": profile.json()["id"], "critical": True},
        )
        self.assertEqual(device.status_code, 200)
        blocked = self.client.delete("/api/devices/ac-api")
        self.assertEqual(blocked.status_code, 409)
        self.assertEqual(self.client.patch("/api/devices/ac-api", json={"name": "AC"}).json()["name"], "AC")

    def test_rule_schema_and_validation_are_available(self) -> None:
        schema = self.client.get("/api/knowledge/schema")
        self.assertEqual(schema.status_code, 200)
        self.assertIn("DeviceContext", schema.json()["factTypes"])
        rules = self.client.get("/api/rules")
        self.assertEqual(rules.status_code, 200)
        self.assertEqual(len(rules.json()["items"]), 58)
        self.assertEqual(self.client.post("/api/rulesets/publish").status_code, 200)

    def test_consultation_uses_selected_home_context(self) -> None:
        self.client.post("/api/homes", json={"id": "home-context"})
        self.client.post("/api/homes/home-context/devices", json={
            "id": "ac-context", "mode": "normal", "capabilities": ["eco"],
        })
        response = self.client.post("/api/consultations", json={
            "home_id": "home-context", "mode": "analysis",
            "period": {"start": "2026-01-01", "end": "2026-01-02"},
        })
        self.assertEqual(response.status_code, 200)
        self.assertIn("ac_eco", {item["measureCode"] for item in response.json()["recommendations"]})

    def test_unknown_fact_field_is_rejected(self) -> None:
        response = self.client.post("/api/consultations", json={
            "home_id": "demo-home", "period": {"start": "2026-01-01", "end": "2026-01-02"},
            "facts": {"DeviceContext": {"device.arbitrary": "bad"}},
        })
        self.assertEqual(response.status_code, 422)

    def test_consultation_stores_active_ruleset_version(self) -> None:
        self.client.post("/api/homes", json={"id": "home-consult"})
        response = self.client.post(
            "/api/consultations",
            json={
                "home_id": "home-consult",
                "mode": "analysis",
                "period": {"start": "2026-01-01", "end": "2026-01-02"},
                "facts": {"DeviceContext": {"device.mode": "normal", "device.capabilities": "eco"}},
            },
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["rulesetVersion"], 1)
        self.assertIn("ac_eco", {item["measureCode"] for item in body["recommendations"]})
        self.assertTrue(any(item["ruleId"] == "R01" for item in body["ruleDiagnostics"]))
        self.assertEqual(self.client.get(f"/api/consultations/{body['consultationId']}/trace").status_code, 200)


if __name__ == "__main__":
    unittest.main()
