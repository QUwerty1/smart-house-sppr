"""Energy estimates, plan constraints, and small bounded plan optimizer.

The module is deliberately independent from persistence, HTTP, and the rule
engine.  ``UNKNOWN`` is kept throughout the calculation; it is never treated
as zero.
"""
from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from itertools import product
from typing import cast

from .domain import (
    UNKNOWN,
    Device,
    EnergyObservation,
    EstimateSource,
    MeasureConflictGroup,
    Recommendation,
    RecommendationStatus,
    TargetStatus,
    UserPreferences,
)


@dataclass(frozen=True, slots=True)
class EnergyEstimate:
    kwh: float | object
    source: EstimateSource
    period_hours: float
    complete: bool = True


def energy_from_power(power_w: float | object, hours: float) -> EnergyEstimate:
    """Return ``P * t / 1000`` while preserving unknown power."""
    if hours <= 0:
        raise ValueError("hours must be positive")
    if power_w is UNKNOWN:
        return EnergyEstimate(UNKNOWN, EstimateSource.UNKNOWN, float(hours), False)
    if isinstance(power_w, bool) or not isinstance(power_w, (int, float)) or power_w < 0:
        raise ValueError("power_w must be a non-negative number or UNKNOWN")
    return EnergyEstimate(float(power_w) * float(hours) / 1000, EstimateSource.AVERAGE_POWER, float(hours))


def observation_energy(observation: EnergyObservation) -> EnergyEstimate:
    """Prefer measured consumption, otherwise derive it from average power."""
    hours = (observation.end - observation.start).total_seconds() / 3600
    if observation.consumption_kwh is not UNKNOWN:
        return EnergyEstimate(observation.consumption_kwh, observation.source, hours)
    estimate = energy_from_power(observation.average_power_w, hours)
    return EnergyEstimate(estimate.kwh, estimate.source, hours, estimate.complete)


def saving_before_after(before: EnergyEstimate, after: EnergyEstimate) -> EnergyEstimate:
    """Calculate ``before - after``; incomplete inputs remain unknown."""
    if before.kwh is UNKNOWN or after.kwh is UNKNOWN:
        return EnergyEstimate(UNKNOWN, EstimateSource.UNKNOWN, before.period_hours, False)
    if before.period_hours != after.period_hours:
        raise ValueError("before and after must cover the same period")
    value = cast(float, before.kwh) - cast(float, after.kwh)
    return EnergyEstimate(max(0.0, value), before.source, before.period_hours,
                          before.complete and after.complete)


def estimate_recommendation(
    recommendation: Recommendation,
    observations: Iterable[EnergyObservation],
) -> EnergyEstimate:
    """Estimate a recommendation from matching before/after observations.

    A recommendation may already contain an expert/measured estimate.  Such an
    estimate is authoritative; observations are only used when it is unknown.
    """
    if recommendation.saving_kwh is not UNKNOWN:
        return EnergyEstimate(recommendation.saving_kwh, recommendation.estimate_source, 0.0)
    relevant = [o for o in observations if o.device_id == recommendation.device_id]
    before = next((o for o in relevant if o.mode is not UNKNOWN and o.mode != recommendation.measure.code), None)
    after = next((o for o in relevant if o.mode == recommendation.measure.code), None)
    if before is None or after is None:
        return EnergyEstimate(UNKNOWN, EstimateSource.UNKNOWN, 0.0, False)
    return saving_before_after(observation_energy(before), observation_energy(after))


@dataclass(frozen=True, slots=True)
class ConstraintResult:
    allowed: bool
    confirmed: bool
    reasons: tuple[str, ...] = ()


def check_constraints(
    recommendation: Recommendation,
    device: Device,
    preferences: UserPreferences | None = None,
) -> ConstraintResult:
    """Check device, capability, safety and control constraints.

    Unknown facts make a candidate unconfirmed rather than silently eligible.
    """
    reasons: list[str] = []
    unknown = False
    if device.available is False:
        reasons.append("device_unavailable")
    elif device.available is UNKNOWN:
        unknown = True; reasons.append("device_availability_unknown")
    for code in recommendation.measure.required_capabilities:
        capability = device.capability(code)
        if capability.status.value == "unsupported":
            reasons.append(f"capability_unsupported:{code}")
        elif capability.status.value == "unknown":
            unknown = True; reasons.append(f"capability_unknown:{code}")
    if recommendation.measure.remote_control_required:
        remote = device.capability("remote_control")
        if remote.status.value == "unsupported":
            reasons.append("remote_control_unsupported")
        elif remote.status.value == "unknown":
            unknown = True; reasons.append("remote_control_unknown")
    if preferences is not None and preferences.protected_capabilities.intersection(
        recommendation.measure.required_capabilities
    ):
        reasons.append("protected_capability")
    if reasons and any(reason.endswith("unsupported") or reason in ("device_unavailable", "protected_capability") for reason in reasons):
        return ConstraintResult(False, False, tuple(reasons))
    return ConstraintResult(not unknown, not unknown, tuple(reasons))


@dataclass(frozen=True, slots=True)
class EnergyPlan:
    recommendations: tuple[Recommendation, ...]
    saving_kwh: float | object
    comfort_cost: float
    target_status: TargetStatus
    reasons: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class OptimizationResult:
    plan: EnergyPlan
    alternatives: tuple[EnergyPlan, ...] = ()
    rejected: tuple[tuple[str, str], ...] = ()


def _valid_candidates(recommendations: Iterable[Recommendation], devices: dict[str, Device], preferences: UserPreferences | None):
    for rec in recommendations:
        if rec.status in (RecommendationStatus.REJECTED, RecommendationStatus.NEEDS_INFORMATION):
            continue
        device = devices.get(rec.device_id)
        if device is None:
            continue
        result = check_constraints(rec, device, preferences)
        if result.allowed:
            yield rec, result


def optimize(
    recommendations: Iterable[Recommendation],
    devices: Iterable[Device],
    *,
    mode: str = "analysis",
    baseline_kwh: float | object = UNKNOWN,
    target_kwh: float | object = UNKNOWN,
    preferences: UserPreferences | None = None,
    max_candidates: int = 20,
) -> OptimizationResult:
    """Build a bounded plan, selecting at most one measure per conflict group.

    ``analysis`` returns all valid alternatives (best first); ``balanced``
    favours savings and then comfort; ``target`` favours the least comfort cost
    among plans reaching the target.  Unknown savings make target reachability
    ``NOT_CONFIRMED`` rather than ``UNREACHABLE``.
    """
    if mode not in {"analysis", "balanced", "target"}:
        raise ValueError("mode must be analysis, balanced, or target")
    device_map = {d.id: d for d in devices}
    candidates = list(_valid_candidates(recommendations, device_map, preferences))[:max_candidates]
    by_device: dict[str, list[Recommendation]] = {}
    for rec, _ in candidates:
        by_device.setdefault(rec.device_id, []).append(rec)
    choices = [([None] + values) for values in by_device.values()]
    plans: list[EnergyPlan] = []
    rejected: list[tuple[str, str]] = []
    for selected in product(*choices) if choices else [()]:
        picked = tuple(r for r in selected if r is not None)
        groups = [
            (r.device_id, r.measure.conflict_group)
            for r in picked
            if r.measure.conflict_group is not MeasureConflictGroup.NONE
        ]
        if len(groups) != len(set(groups)):
            for r in picked: rejected.append((r.id, "conflict_group"))
            continue
        estimates = [r.saving_kwh for r in picked]
        saving: float | object = UNKNOWN if any(v is UNKNOWN for v in estimates) else sum(
            cast(float, v) for v in estimates
        )
        cost = sum(r.measure.comfort_cost for r in picked)
        status = TargetStatus.NOT_REQUESTED
        reason: list[str] = []
        if target_kwh is not UNKNOWN:
            if baseline_kwh is UNKNOWN or saving is UNKNOWN:
                status = TargetStatus.NOT_CONFIRMED; reason.append("target_depends_on_unknown_savings")
            else:
                required = max(0.0, cast(float, baseline_kwh) - cast(float, target_kwh))
                saving_value = cast(float, saving)
                status = TargetStatus.ACHIEVED if saving_value >= required else TargetStatus.UNREACHABLE
        plans.append(EnergyPlan(picked, saving, cost, status, tuple(reason)))
    def key(plan: EnergyPlan):
        value = -1.0 if plan.saving_kwh is UNKNOWN else cast(float, plan.saving_kwh)
        if mode == "target" and plan.target_status is TargetStatus.ACHIEVED:
            return (0, plan.comfort_cost, -value)
        return (1 if plan.target_status is TargetStatus.UNREACHABLE else 0, -value, plan.comfort_cost)
    plans.sort(key=key)
    chosen = plans[0] if plans else EnergyPlan((), UNKNOWN, 0.0, TargetStatus.NOT_CONFIRMED if target_kwh is not UNKNOWN else TargetStatus.NOT_REQUESTED)
    # An empty plan must not hide the only available candidate when every
    # candidate has unknown savings. Keep the result explicitly unknown.
    if not chosen.recommendations:
        unknown_plans = [plan for plan in plans if plan.recommendations and plan.saving_kwh is UNKNOWN]
        if unknown_plans:
            chosen = unknown_plans[0]
    if mode == "target" and chosen.target_status is TargetStatus.UNREACHABLE and any(p.target_status is TargetStatus.NOT_CONFIRMED for p in plans):
        chosen = EnergyPlan(chosen.recommendations, chosen.saving_kwh, chosen.comfort_cost, TargetStatus.NOT_CONFIRMED, ("some_candidate_savings_unknown",))
    return OptimizationResult(chosen, tuple(plans if mode == "analysis" else plans[1:]), tuple(rejected))
