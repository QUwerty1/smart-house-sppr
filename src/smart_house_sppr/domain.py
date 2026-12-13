"""Pure domain types for the energy-saving decision support system.

This module deliberately has no persistence, web-framework, or rule-engine
dependencies.  Values crossing a rule-engine boundary should be built from these
validated, immutable objects rather than from ORM entities.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime
from enum import StrEnum
from math import isfinite
from types import MappingProxyType
from typing import Final


class _Unknown:
    __slots__ = ()

    def __repr__(self) -> str:
        return "UNKNOWN"

    def __str__(self) -> str:
        return "UNKNOWN"

    def __bool__(self) -> bool:
        raise TypeError("UNKNOWN has no truth value; handle it explicitly")


UNKNOWN: Final = _Unknown()
"""Explicit value for information that is not known (not false or zero)."""

type TriState = bool | _Unknown
type Scalar = str | int | float | bool | _Unknown


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a non-empty string")
    return value.strip()


def _number(value: object, name: str, *, non_negative: bool = False) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{name} must be a number")
    result = float(value)
    if not isfinite(result) or (non_negative and result < 0):
        raise ValueError(f"{name} must be finite" + (" and non-negative" if non_negative else ""))
    return result


def _id(value: object, name: str = "id") -> str:
    return _text(value, name)


class DeviceType(StrEnum):
    LIGHT = "light"
    AIR_CONDITIONER = "air_conditioner"
    ELECTRIC_HEATER = "electric_heater"
    COMPUTER = "computer"
    MONITOR = "monitor"
    TELEVISION = "television"
    MEDIA = "media"
    WATER_HEATER = "water_heater"
    WASHING_MACHINE = "washing_machine"
    DISHWASHER = "dishwasher"
    ROBOT_VACUUM = "robot_vacuum"
    REFRIGERATOR = "refrigerator"
    OTHER = "other"


class SupportStatus(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNKNOWN = "unknown"


class RuleCategory(StrEnum):
    LIGHTING = "lighting"
    AIR_CONDITIONING = "air_conditioning"
    HEATING = "heating"
    COMPUTERS = "computers"
    MEDIA = "media"
    WATER_HEATING = "water_heating"
    APPLIANCES = "appliances"
    CONSTRAINT = "constraint"
    STRATEGY = "strategy"


class ConsultationMode(StrEnum):
    ANALYSIS = "analysis"
    BALANCED = "balanced"
    TARGET = "target"


class EstimateSource(StrEnum):
    MEASUREMENT = "measurement"
    AVERAGE_POWER = "average_power"
    EXPERT = "expert"
    UNKNOWN = "unknown"


class ConsultationStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


class RecommendationStatus(StrEnum):
    CANDIDATE = "candidate"
    ELIGIBLE = "eligible"
    REJECTED = "rejected"
    NEEDS_INFORMATION = "needs_information"
    SELECTED = "selected"


class TargetStatus(StrEnum):
    NOT_REQUESTED = "not_requested"
    ACHIEVED = "achieved"
    NOT_CONFIRMED = "not_confirmed"
    UNREACHABLE = "unreachable"


class MeasureConflictGroup(StrEnum):
    LIGHTING_LEVEL = "lighting_level"
    TEMPERATURE_SETPOINT = "temperature_setpoint"
    DEVICE_POWER = "device_power"
    SCHEDULE = "schedule"
    HEATING_COOLING = "heating_cooling"
    NONE = "none"


@dataclass(frozen=True, slots=True)
class DeviceCapability:
    code: str
    status: SupportStatus = SupportStatus.UNKNOWN
    control_method: str | _Unknown = UNKNOWN

    def __post_init__(self) -> None:
        _text(self.code, "capability code")
        if not isinstance(self.status, SupportStatus):
            raise TypeError("status must be SupportStatus")
        if self.control_method is not UNKNOWN:
            _text(self.control_method, "control_method")


@dataclass(frozen=True, slots=True)
class DeviceProfile:
    id: str
    device_type: DeviceType
    name: str
    capabilities: tuple[str, ...] = ()
    modes: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        _id(self.id)
        _text(self.name, "name")
        if not isinstance(self.device_type, DeviceType):
            raise TypeError("device_type must be DeviceType")
        if len(set(self.capabilities)) != len(self.capabilities):
            raise ValueError("capabilities must be unique")
        for value in (*self.capabilities, *self.modes):
            _text(value, "profile value")


@dataclass(frozen=True, slots=True)
class Room:
    id: str
    home_id: str
    name: str
    presence: TriState = UNKNOWN
    temperature_c: float | _Unknown = UNKNOWN
    humidity_percent: float | _Unknown = UNKNOWN
    illuminance_lux: float | _Unknown = UNKNOWN
    windows_open: TriState = UNKNOWN

    def __post_init__(self) -> None:
        _id(self.id)
        _id(self.home_id, "home_id")
        _text(self.name, "name")
        for value, name, maximum in ((self.humidity_percent, "humidity_percent", 100),):
            if value is not UNKNOWN and not 0 <= _number(value, name, non_negative=True) <= maximum:
                raise ValueError(f"{name} must be between 0 and {maximum}")
        for value, name in ((self.temperature_c, "temperature_c"), (self.illuminance_lux, "illuminance_lux")):
            if value is not UNKNOWN:
                _number(value, name, non_negative=name == "illuminance_lux")
        _validate_tri_state(self.presence, "presence")
        _validate_tri_state(self.windows_open, "windows_open")


@dataclass(frozen=True, slots=True)
class Device:
    id: str
    home_id: str
    room_id: str
    name: str
    profile: DeviceProfile
    capabilities: tuple[DeviceCapability, ...] = ()
    mode: str | _Unknown = UNKNOWN
    settings: Mapping[str, Scalar] = field(default_factory=dict)
    available: TriState = UNKNOWN

    def __post_init__(self) -> None:
        _id(self.id)
        _id(self.home_id, "home_id")
        _id(self.room_id, "room_id")
        _text(self.name, "name")
        if not isinstance(self.profile, DeviceProfile):
            raise TypeError("profile must be DeviceProfile")
        if self.mode is not UNKNOWN:
            _text(self.mode, "mode")
        _validate_tri_state(self.available, "available")
        if len({cap.code for cap in self.capabilities}) != len(self.capabilities):
            raise ValueError("device capabilities must have unique codes")
        object.__setattr__(self, "settings", MappingProxyType(dict(self.settings)))

    def capability(self, code: str) -> DeviceCapability:
        for capability in self.capabilities:
            if capability.code == code:
                return capability
        return DeviceCapability(code=code)


@dataclass(frozen=True, slots=True)
class Home:
    id: str
    name: str
    rooms: tuple[Room, ...] = ()
    devices: tuple[Device, ...] = ()

    def __post_init__(self) -> None:
        _id(self.id)
        _text(self.name, "name")
        if len({room.id for room in self.rooms}) != len(self.rooms):
            raise ValueError("room ids must be unique")
        if len({device.id for device in self.devices}) != len(self.devices):
            raise ValueError("device ids must be unique")
        if any(room.home_id != self.id for room in self.rooms):
            raise ValueError("every room must belong to the home")
        if any(device.home_id != self.id for device in self.devices):
            raise ValueError("every device must belong to the home")


@dataclass(frozen=True, slots=True)
class UserPreferences:
    id: str
    home_id: str
    comfort_preference: str = "preserve"
    min_temperature_c: float | _Unknown = UNKNOWN
    max_temperature_c: float | _Unknown = UNKNOWN
    min_illuminance_lux: float | _Unknown = UNKNOWN
    protected_capabilities: frozenset[str] = frozenset()

    def __post_init__(self) -> None:
        _id(self.id)
        _id(self.home_id, "home_id")
        _text(self.comfort_preference, "comfort_preference")
        for value, name in ((self.min_temperature_c, "min_temperature_c"), (self.max_temperature_c, "max_temperature_c"), (self.min_illuminance_lux, "min_illuminance_lux")):
            if value is not UNKNOWN:
                _number(value, name, non_negative=name == "min_illuminance_lux")
        min_temperature = _number(self.min_temperature_c, "min_temperature_c") if self.min_temperature_c is not UNKNOWN else None
        max_temperature = _number(self.max_temperature_c, "max_temperature_c") if self.max_temperature_c is not UNKNOWN else None
        if min_temperature is not None and max_temperature is not None and min_temperature > max_temperature:
            raise ValueError("minimum temperature cannot exceed maximum temperature")
        for capability in self.protected_capabilities:
            _text(capability, "protected capability")


@dataclass(frozen=True, slots=True)
class EnergyObservation:
    id: str
    device_id: str
    start: datetime
    end: datetime
    consumption_kwh: float | _Unknown = UNKNOWN
    average_power_w: float | _Unknown = UNKNOWN
    mode: str | _Unknown = UNKNOWN
    source: EstimateSource = EstimateSource.MEASUREMENT

    def __post_init__(self) -> None:
        _id(self.id)
        _id(self.device_id, "device_id")
        if self.end <= self.start:
            raise ValueError("end must be after start")
        for value, name in ((self.consumption_kwh, "consumption_kwh"), (self.average_power_w, "average_power_w")):
            if value is not UNKNOWN:
                _number(value, name, non_negative=True)
        if self.mode is not UNKNOWN:
            _text(self.mode, "mode")
        if not isinstance(self.source, EstimateSource):
            raise TypeError("source must be EstimateSource")


@dataclass(frozen=True, slots=True)
class SavingMeasure:
    code: str
    name: str
    required_capabilities: tuple[str, ...] = ()
    conflict_group: MeasureConflictGroup = MeasureConflictGroup.NONE
    comfort_cost: float = 0.0
    remote_control_required: bool = False

    def __post_init__(self) -> None:
        _text(self.code, "measure code")
        _text(self.name, "name")
        for capability in self.required_capabilities:
            _text(capability, "required capability")
        if not isinstance(self.conflict_group, MeasureConflictGroup):
            raise TypeError("conflict_group must be MeasureConflictGroup")
        _number(self.comfort_cost, "comfort_cost", non_negative=True)
        if not isinstance(self.remote_control_required, bool):
            raise TypeError("remote_control_required must be bool")


@dataclass(frozen=True, slots=True)
class Recommendation:
    id: str
    device_id: str
    measure: SavingMeasure
    status: RecommendationStatus
    rule_ids: tuple[str, ...] = ()
    trace_step_ids: tuple[str, ...] = ()
    saving_kwh: float | _Unknown = UNKNOWN
    estimate_source: EstimateSource = EstimateSource.UNKNOWN
    explanation: str = ""
    rejection_reason: str | _Unknown = UNKNOWN

    def __post_init__(self) -> None:
        _id(self.id)
        _id(self.device_id, "device_id")
        if not isinstance(self.status, RecommendationStatus):
            raise TypeError("status must be RecommendationStatus")
        if self.saving_kwh is not UNKNOWN:
            _number(self.saving_kwh, "saving_kwh", non_negative=True)
        if not isinstance(self.estimate_source, EstimateSource):
            raise TypeError("estimate_source must be EstimateSource")
        _text(self.explanation, "explanation") if self.explanation else None
        if self.status is RecommendationStatus.REJECTED and self.rejection_reason is UNKNOWN:
            raise ValueError("rejected recommendation requires rejection_reason")


@dataclass(frozen=True, slots=True)
class TraceRecord:
    step_id: str
    rule_id: str
    rule_revision: int
    matched_fact_ids: tuple[str, ...]
    produced_fact_ids: tuple[str, ...]
    conclusion: str
    explanation: str

    def __post_init__(self) -> None:
        for value, name in ((self.step_id, "step_id"), (self.rule_id, "rule_id"), (self.conclusion, "conclusion"), (self.explanation, "explanation")):
            _text(value, name)
        if not isinstance(self.rule_revision, int) or self.rule_revision < 1:
            raise ValueError("rule_revision must be a positive integer")
        if not self.matched_fact_ids or not self.produced_fact_ids:
            raise ValueError("trace must contain matched and produced fact ids")


@dataclass(frozen=True, slots=True)
class Consultation:
    id: str
    home_id: str
    ruleset_version: int
    mode: ConsultationMode
    period_start: date
    period_end: date
    status: ConsultationStatus = ConsultationStatus.PENDING
    baseline_kwh: float | _Unknown = UNKNOWN
    target_kwh: float | _Unknown = UNKNOWN
    target_status: TargetStatus = TargetStatus.NOT_REQUESTED
    recommendations: tuple[Recommendation, ...] = ()
    trace: tuple[TraceRecord, ...] = ()

    def __post_init__(self) -> None:
        _id(self.id)
        _id(self.home_id, "home_id")
        if not isinstance(self.ruleset_version, int) or self.ruleset_version < 1:
            raise ValueError("ruleset_version must be a positive integer")
        if not isinstance(self.mode, ConsultationMode) or not isinstance(self.status, ConsultationStatus):
            raise TypeError("invalid consultation enum")
        if self.period_end <= self.period_start:
            raise ValueError("period_end must be after period_start")
        for value, name in ((self.baseline_kwh, "baseline_kwh"), (self.target_kwh, "target_kwh")):
            if value is not UNKNOWN:
                _number(value, name, non_negative=True)
        if not isinstance(self.target_status, TargetStatus):
            raise TypeError("target_status must be TargetStatus")
        if self.target_kwh is UNKNOWN and self.target_status not in (TargetStatus.NOT_REQUESTED, TargetStatus.NOT_CONFIRMED):
            raise ValueError("target status requires a target")


def _validate_tri_state(value: TriState, name: str) -> None:
    if value is not UNKNOWN and not isinstance(value, bool):
        raise ValueError(f"{name} must be bool or UNKNOWN")


class FactType(StrEnum):
    DEVICE_CONTEXT = "DeviceContext"
    ROOM_CONTEXT = "RoomContext"
    HOME_CONTEXT = "HomeContext"
    PREFERENCE = "Preference"
    ENERGY_OBSERVATION = "EnergyObservation"
    CANDIDATE_MEASURE = "CandidateMeasure"
    REJECTED_MEASURE = "RejectedMeasure"
    ELIGIBLE_MEASURE = "EligibleMeasure"
    STRATEGY = "Strategy"
    INFERENCE_TRACE = "InferenceTrace"


@dataclass(frozen=True, slots=True)
class FactDefinition:
    fields: frozenset[str]


FACT_DICTIONARY: Final[Mapping[FactType, FactDefinition]] = MappingProxyType({
    FactType.DEVICE_CONTEXT: FactDefinition(frozenset({"device.id", "device.home_id", "device.room_id", "device.type", "device.mode", "device.available", "device.capabilities", "device.settings"})),
    FactType.ROOM_CONTEXT: FactDefinition(frozenset({"room.id", "room.home_id", "room.presence", "room.temperature_c", "room.humidity_percent", "room.illuminance_lux", "room.windows_open"})),
    FactType.HOME_CONTEXT: FactDefinition(frozenset({"home.id", "home.present", "period.start", "period.end"})),
    FactType.PREFERENCE: FactDefinition(frozenset({"preference.home_id", "preference.comfort", "preference.min_temperature_c", "preference.max_temperature_c", "preference.min_illuminance_lux"})),
    FactType.ENERGY_OBSERVATION: FactDefinition(frozenset({"observation.id", "observation.device_id", "observation.start", "observation.end", "observation.consumption_kwh", "observation.average_power_w", "observation.mode", "observation.source"})),
    FactType.CANDIDATE_MEASURE: FactDefinition(frozenset({"measure.code", "measure.device_id", "measure.rule_id"})),
    FactType.REJECTED_MEASURE: FactDefinition(frozenset({"measure.code", "measure.device_id", "measure.reason", "measure.rule_id"})),
    FactType.ELIGIBLE_MEASURE: FactDefinition(frozenset({"measure.code", "measure.device_id", "measure.rule_id"})),
    FactType.STRATEGY: FactDefinition(frozenset({"strategy.mode", "strategy.target_kwh", "strategy.comfort"})),
    FactType.INFERENCE_TRACE: FactDefinition(frozenset({"trace.step_id", "trace.rule_id", "trace.rule_revision", "trace.matched_fact_ids", "trace.produced_fact_ids", "trace.conclusion"})),
})


@dataclass(frozen=True, slots=True)
class Fact:
    type: FactType
    values: Mapping[str, Scalar]

    def __post_init__(self) -> None:
        if not isinstance(self.type, FactType):
            raise TypeError("type must be FactType")
        allowed = FACT_DICTIONARY[self.type].fields
        unknown = set(self.values) - allowed
        if unknown:
            raise ValueError(f"unknown fields for {self.type.value}: {sorted(unknown)}")
        if not self.values:
            raise ValueError("fact must contain at least one value")
        object.__setattr__(self, "values", MappingProxyType(dict(self.values)))


def make_fact(fact_type: FactType, values: Mapping[str, Scalar]) -> Fact:
    """Validate and create a fact using only the closed fact dictionary."""
    return Fact(fact_type, values)


__all__ = [
    "FACT_DICTIONARY",
    "UNKNOWN",
    "Consultation",
    "ConsultationMode",
    "ConsultationStatus",
    "Device",
    "DeviceCapability",
    "DeviceProfile",
    "DeviceType",
    "EnergyObservation",
    "EstimateSource",
    "Fact",
    "FactDefinition",
    "FactType",
    "Home",
    "MeasureConflictGroup",
    "Recommendation",
    "RecommendationStatus",
    "Room",
    "RuleCategory",
    "SavingMeasure",
    "SupportStatus",
    "TargetStatus",
    "TraceRecord",
    "TriState",
    "UserPreferences",
    "make_fact",
]
