"""Value-only results produced by the expert-system runtime."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True, slots=True)
class Conclusion:
    type: str
    payload: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class Evaluation:
    rule_id: str
    conclusions: tuple[Conclusion, ...]
    matched_facts: tuple[str, ...] = ()
    matched: bool = True
    derived_facts: tuple[str, ...] = ()


__all__ = ["Conclusion", "Evaluation"]
