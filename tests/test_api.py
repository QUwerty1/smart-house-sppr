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

    def test_rule_test_and_publish_keep_version(self) -> None:
        before = self.client.get("/api/rulesets").json()["items"][-1]["version"]
        result = self.client.post(
            "/api/rules/test",
            json={"ruleIds": ["R07"], "facts": {"DeviceContext": {"device.mode": "normal", "device.capabilities": "eco"}}},
        )
        self.assertEqual(result.status_code, 200)
        self.assertEqual(result.json()["matches"], ["R07"])
        published = self.client.post("/api/rulesets/publish")
        self.assertEqual(published.status_code, 200)
        self.assertEqual(published.json()["version"], before + 1)
        self.assertEqual(self.client.get("/api/rulesets").json()["items"][-1]["count"], 58)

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
        self.assertEqual(self.client.get(f"/api/consultations/{body['consultationId']}/trace").status_code, 200)


if __name__ == "__main__":
    unittest.main()
