"""Small SQLite persistence boundary for consultation history.

The domain layer remains storage-agnostic.  This adapter stores serialized API
snapshots only; no ORM or rule-engine objects are persisted.
"""
from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any


class ConsultationRepository:
    def __init__(self, path: str | Path) -> None:
        self._connection = sqlite3.connect(str(path), check_same_thread=False)
        self._connection.execute(
            """CREATE TABLE IF NOT EXISTS consultations (
                id TEXT PRIMARY KEY,
                ruleset_version INTEGER NOT NULL,
                snapshot_json TEXT NOT NULL,
                response_json TEXT NOT NULL
            )"""
        )
        self._connection.execute(
            """CREATE TABLE IF NOT EXISTS devices (
                id TEXT PRIMARY KEY,
                home_id TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )"""
        )
        self._connection.commit()

    def save(self, consultation_id: str, ruleset_version: int, snapshot: dict[str, Any], response: dict[str, Any]) -> None:
        self._connection.execute(
            """INSERT OR REPLACE INTO consultations
               (id, ruleset_version, snapshot_json, response_json)
               VALUES (?, ?, ?, ?)""",
            (consultation_id, ruleset_version, json.dumps(snapshot, default=str), json.dumps(response, default=str)),
        )
        self._connection.commit()

    def all(self) -> Iterator[dict[str, Any]]:
        rows = self._connection.execute(
            "SELECT response_json FROM consultations ORDER BY rowid"
        ).fetchall()
        for (raw_response,) in rows:
            yield json.loads(raw_response)

    def save_device(self, device: dict[str, Any]) -> None:
        self._connection.execute(
            """INSERT OR REPLACE INTO devices (id, home_id, payload_json)
               VALUES (?, ?, ?)""",
            (device["id"], device["home_id"], json.dumps(device, default=str)),
        )
        self._connection.commit()

    def devices_for_home(self, home_id: str) -> list[dict[str, Any]]:
        rows = self._connection.execute(
            "SELECT payload_json FROM devices WHERE home_id = ? ORDER BY id", (home_id,)
        ).fetchall()
        return [json.loads(payload) for (payload,) in rows]

    def delete_device(self, device_id: str) -> None:
        self._connection.execute("DELETE FROM devices WHERE id = ?", (device_id,))
        self._connection.commit()

    def delete_devices_for_home(self, home_id: str) -> None:
        self._connection.execute("DELETE FROM devices WHERE home_id = ?", (home_id,))
        self._connection.commit()

    def close(self) -> None:
        self._connection.close()


__all__ = ["ConsultationRepository"]
