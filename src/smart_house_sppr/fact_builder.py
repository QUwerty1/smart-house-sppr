"""Conversion of domain snapshots to safe rule facts."""
from __future__ import annotations

from typing import Any

from .domain import Home


class FactBuilder:
    """Build plain immutable-ish mappings; ORM/CLIPS objects never escape here."""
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
