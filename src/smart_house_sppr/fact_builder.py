"""Conversion of domain snapshots to safe rule facts."""
from __future__ import annotations

from typing import Any

from .domain import Home


class FactBuilder:
    """Build plain mappings; storage and CLIPS objects never escape here."""
    def from_snapshot(self, home_item: dict[str, Any]) -> dict[str, Any]:
        """Convert the in-memory API snapshot into the closed rule vocabulary."""
        facts: dict[str, Any] = {}
        for room in home_item.get("rooms", []):
            context = room.get("facts", {})
            if context:
                facts.setdefault("RoomContext", {}).update(context)
        for device in home_item.get("devices", []):
            context = device.get("facts", {})
            if context:
                facts.setdefault("DeviceContext", {}).update(context)
            device_facts = facts.setdefault("DeviceContext", {})
            if device.get("mode") is not None and "device.mode" not in device_facts:
                device_facts["device.mode"] = device["mode"]
            if device.get("capabilities") is not None and "device.capabilities" not in device_facts:
                capabilities = device["capabilities"]
                if isinstance(capabilities, list):
                    capabilities = capabilities[0] if len(capabilities) == 1 else ",".join(capabilities)
                device_facts["device.capabilities"] = capabilities
            if device.get("settings"):
                settings = device["settings"]
                if isinstance(settings, dict) and "device.settings" in settings:
                    device_facts.setdefault("device.settings", settings["device.settings"])
            if device.get("available") is not None and "device.available" not in device_facts:
                device_facts["device.available"] = device["available"]
        preferences = home_item.get("preferences", {})
        if preferences.get("comfort"):
            facts.setdefault("Preference", {})["preference.comfort"] = preferences["comfort"]
        return facts

    def from_home(self, home: Home) -> dict[str, Any]:
        facts: dict[str, Any] = {"home": {"id": home.id, "name": home.name}}
        for room in home.rooms:
            facts[room.id] = {"room.id": room.id, "room.presence": room.presence, "room.temperature_c": room.temperature_c,
                              "room.illuminance_lux": room.illuminance_lux, "room.windows_open": room.windows_open}
        for device in home.devices:
            facts[device.id] = {"device.id": device.id, "device.mode": device.mode, "device.available": device.available,
                                **device.settings, **{f"capability.{c.code}": c.status.value for c in device.capabilities}}
        return facts

__all__ = ["FactBuilder"]
