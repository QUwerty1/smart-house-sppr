"""Validated, atomically published ruleset snapshots."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from threading import RLock
from typing import Any

from .rules import Rule, RuleValidationError, compile, validate


@dataclass(frozen=True, slots=True)
class RulesetSnapshot:
    version: int
    rules: tuple[Rule, ...]

class RulesetProvider:
    def __init__(self, rules: Iterable[Rule] = ()) -> None:
        self._lock = RLock()
        initial = tuple(rules)
        self._active = RulesetSnapshot(1, initial)
        self._history = [self._active]

    def active(self) -> RulesetSnapshot:
        with self._lock:
            return self._active

    def history(self) -> tuple[RulesetSnapshot, ...]:
        with self._lock:
            return tuple(self._history)

    def publish(self, raw: Any) -> RulesetSnapshot:
        """Validate and compile before the atomic pointer swap."""
        candidate = validate(raw)
        compile(candidate)
        with self._lock:
            snapshot = RulesetSnapshot(self._active.version + 1, candidate)
            self._active = snapshot
            self._history.append(snapshot)
            return snapshot

__all__ = ["RuleValidationError", "RulesetProvider", "RulesetSnapshot"]
