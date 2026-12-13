"""Explanation value objects for recommendations and optimized plans."""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from .domain import UNKNOWN, Recommendation, TraceRecord
from .energy import ConstraintResult, EnergyEstimate, EnergyPlan


@dataclass(frozen=True, slots=True)
class RecommendationExplanation:
    recommendation_id: str
    level: str
    what: str
    why: str
    source_facts: tuple[str, ...] = ()
    rule_ids: tuple[str, ...] = ()
    derived_facts: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    calculation: str = ""

    def __post_init__(self) -> None:
        if self.level not in {"user", "expert", "plan"}:
            raise ValueError("level must be user, expert, or plan")


def explain_recommendation(
    recommendation: Recommendation,
    *,
    source_facts: Iterable[str] = (),
    derived_facts: Iterable[str] = (),
    constraints: ConstraintResult | Iterable[str] | None = None,
    estimate: EnergyEstimate | None = None,
    level: str = "user",
) -> RecommendationExplanation:
    """Create a stable explanation without exposing rule-engine objects."""
    constraint_text = constraints.reasons if isinstance(constraints, ConstraintResult) else tuple(constraints or ())
    if recommendation.saving_kwh is UNKNOWN and (estimate is None or estimate.kwh is UNKNOWN):
        effect = "ожидаемая экономия неизвестна"
    else:
        assert estimate is not None
        value = recommendation.saving_kwh if recommendation.saving_kwh is not UNKNOWN else estimate.kwh
        effect = f"ожидаемая экономия {value:g} кВт·ч"
    why = recommendation.explanation or "мера выведена из исходных фактов"
    if constraint_text:
        why += "; ограничения: " + ", ".join(constraint_text)
    calculation = ""
    if estimate is not None:
        calculation = f"source={estimate.source.value}; period_hours={estimate.period_hours:g}; complete={estimate.complete}"
    if level == "expert":
        why = f"rules={','.join(recommendation.rule_ids) or 'none'}; " + why
    return RecommendationExplanation(
        recommendation.id, level, recommendation.measure.name, f"{why}; {effect}",
        tuple(source_facts), recommendation.rule_ids, tuple(derived_facts), tuple(constraint_text), calculation,
    )


def explain_plan(plan: EnergyPlan, *, level: str = "plan") -> RecommendationExplanation:
    """Summarize plan selection, conflicts and uncertain target status."""
    names = ", ".join(r.measure.name for r in plan.recommendations) or "ни одной меры"
    if plan.saving_kwh is UNKNOWN:
        effect = "совокупная экономия неизвестна"
    else:
        effect = f"совокупная экономия {plan.saving_kwh:g} кВт·ч"
    why = f"выбран план: {names}; {effect}; стоимость комфорта {plan.comfort_cost:g}"
    if plan.reasons:
        why += "; " + ", ".join(plan.reasons)
    return RecommendationExplanation(
        "plan", level, "План энергосбережения", why,
        constraints=plan.reasons,
    )


def explain_trace(trace: Iterable[TraceRecord]) -> tuple[RecommendationExplanation, ...]:
    """Convert inference trace records into expert-level explanations."""
    return tuple(
        RecommendationExplanation(
            record.step_id, "expert", record.conclusion, record.explanation,
            record.matched_fact_ids, (record.rule_id,), record.produced_fact_ids,
        )
        for record in trace
    )


def explain_rejection(recommendation: Recommendation, reason: str) -> RecommendationExplanation:
    """Explain a rejected candidate, keeping unknown distinct from false."""
    return RecommendationExplanation(
        recommendation.id, "plan", recommendation.measure.name,
        f"мера отклонена: {reason}", constraints=(reason,),
    )
