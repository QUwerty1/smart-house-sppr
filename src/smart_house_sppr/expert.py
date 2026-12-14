"""Consultation service built on the trusted native CLIPS rule runtime.

CLIPS objects are confined to ``clips_runtime``; this module only handles
value-only evaluation DTOs, recommendations, and explanations.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from uuid import uuid4

from .clips_runtime import run_clips
from .domain import (
    UNKNOWN,
    Device,
    EstimateSource,
    MeasureConflictGroup,
    Recommendation,
    RecommendationStatus,
    SavingMeasure,
    TraceRecord,
)

_MEASURE_NAMES = {
    "ac_eco": "Включить режим ECO", "ac_raise_setpoint": "Повысить температуру охлаждения",
    "lighting_auto_off": "Автоматически выключать освещение", "lighting_dim": "Уменьшить яркость",
    "computer_sleep": "Включить спящий режим", "monitor_auto_off": "Автоматически отключать экран",
    "tv_auto_off": "Автоматически выключать телевизор", "water_heater_schedule": "Оптимизировать расписание нагрева",
}
_CONFLICTS = {"ac_eco": MeasureConflictGroup.TEMPERATURE_SETPOINT, "ac_raise_setpoint": MeasureConflictGroup.TEMPERATURE_SETPOINT}
_CAPABILITIES = {
    "ac_eco": ("eco_mode",), "lighting_auto_off": ("remote_control",),
    "computer_sleep": ("sleep_mode",), "monitor_auto_off": ("screen_off",),
}

@dataclass(frozen=True, slots=True)
class ConsultationResult:
    recommendations: tuple[Recommendation, ...]
    trace: tuple[TraceRecord, ...]
    status: str = "completed"


def measure_for(code: str) -> SavingMeasure:
    return SavingMeasure(code, _MEASURE_NAMES.get(code, code.replace("_", " ").capitalize()),
                         _CAPABILITIES.get(code, ()), _CONFLICTS.get(code, MeasureConflictGroup.NONE))


def run_consultation(
    facts: Mapping[Any, Any], devices: tuple[Device, ...] = (),
    *, rules_source: str | None = None,
) -> ConsultationResult:
    """Run the trusted CLIPS rules and build a value-only consultation result."""
    matches = run_clips(facts, rules_source=rules_source)
    device_ids = [d.id for d in devices] or [str(facts.get("device_id", "device-1"))]
    recommendations: list[Recommendation] = []
    recommendation_indexes: dict[tuple[str, str], int] = {}
    trace: list[TraceRecord] = []
    for result in matches:
        produced: list[str] = []
        for conclusion in result.conclusions:
            payload = conclusion.payload
            if conclusion.type == "propose_measure" and payload.get("measure"):
                code = str(payload["measure"])
                key = (device_ids[0], code)
                existing_index = recommendation_indexes.get(key)
                if existing_index is None:
                    rec_id = f"rec-{uuid4().hex}"
                    recommendations.append(Recommendation(rec_id, device_ids[0], measure_for(code), RecommendationStatus.CANDIDATE,
                        (result.rule_id,), (f"step-{len(trace)+1}",), UNKNOWN, EstimateSource.UNKNOWN,
                        payload.get("explanation", "Мера выведена из подтверждённых условий")))
                    recommendation_indexes[key] = len(recommendations) - 1
                else:
                    current = recommendations[existing_index]
                    recommendations[existing_index] = Recommendation(
                        current.id, current.device_id, current.measure, current.status,
                        current.rule_ids + (result.rule_id,), current.trace_step_ids, current.saving_kwh,
                        current.estimate_source, current.explanation,
                    )
                    rec_id = current.id
                produced.append(rec_id)
            elif conclusion.type in {"derive_fact", "request_information", "report_anomaly", "select_strategy", "reject_measure"}:
                produced.append(f"{conclusion.type}:{result.rule_id}")
        if produced:
            trace.append(TraceRecord(f"step-{len(trace)+1}", result.rule_id, 1, result.matched_facts, tuple(produced),
                ",".join(c.type for c in result.conclusions), "Условия правила выполнены"))
    recommendations = [
        Recommendation(
            item.id, item.device_id, item.measure, item.status, tuple(sorted(item.rule_ids)),
            item.trace_step_ids, item.saving_kwh, item.estimate_source, item.explanation,
            item.rejection_reason,
        )
        for item in recommendations
    ]
    return ConsultationResult(tuple(recommendations), tuple(trace))

__all__ = ["ConsultationResult", "measure_for", "run_consultation"]
