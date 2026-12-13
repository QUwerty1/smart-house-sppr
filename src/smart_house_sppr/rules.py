"""Closed JSON rule DSL, safe CLIPS rendering, and a pure Python evaluator.

The module intentionally has no dependency on clipspy.  The rendered CLIPS is
only a data/rule representation; an application may optionally pass it to a
separately configured CLIPS environment after validation.
"""
from __future__ import annotations

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from .domain import FACT_DICTIONARY, UNKNOWN, FactType

OPERATORS = frozenset({"eq", "neq", "gt", "gte", "lt", "lte", "in"})
CONCLUSION_TYPES = frozenset({
    "derive_fact", "propose_measure", "reject_measure", "request_information",
    "report_anomaly", "select_strategy",
})
FACT_TYPES = frozenset(item.value for item in FactType)
CATEGORIES = frozenset({"lighting", "air_conditioning", "heating", "computers", "media", "water_heating", "appliances", "constraint", "strategy"})
# This is deliberately a closed catalogue.  It is also the catalogue consumed
# by the future optimizer, rather than an arbitrary user-provided identifier.
MEASURES = frozenset({
    "lighting_auto_off", "lighting_daylight_sensor", "lighting_dim", "lighting_night_mode",
    "lighting_presence_schedule", "lighting_reduce_fixtures", "ac_eco", "ac_raise_setpoint",
    "ac_away_mode", "ac_close_window", "ac_adjust_schedule", "ac_night_mode", "ac_diagnostics",
    "heating_lower_setpoint", "heating_minimum_temperature", "heating_close_window",
    "heating_resolve_conflict", "heating_thermostat", "computer_sleep", "monitor_auto_off",
    "computer_power_saving", "computer_shutdown", "monitor_dim", "tv_auto_off", "tv_adaptive_brightness",
    "tv_energy_mode", "media_standby_off", "water_heater_schedule", "water_heater_adaptive_eco",
    "water_heater_delay_start", "water_heater_maintenance", "water_heater_normal_mode",
    "washing_eco", "washing_combine_loads", "dishwasher_eco", "vacuum_adjust_schedule",
    "refrigerator_diagnostics", "protect_critical_function", "exclude_unsupported_measure",
    "ask_capability", "manual_measure", "alternative_measure", "exclude_comfort_violation",
    "analysis_plan", "comfort_plan", "maximum_saving_plan", "target_plan", "maximum_reachable_plan",
    "lighting_motion_sensor", "ac_filter_maintenance", "heating_schedule", "computer_screen_off",
    "media_power_strip", "water_heater_temperature", "appliance_delay_start", "refrigerator_seal_check",
})

_FIELD_TYPES = {value: definition.fields for value, definition in ((k.value, v) for k, v in FACT_DICTIONARY.items())}
_SAFE_NAME = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*$")


class RuleValidationError(ValueError):
    """Raised when JSON is not a member of the closed rule language."""


class EvaluationLimitError(RuntimeError):
    """Raised when inference exceeds its explicit execution bound."""


@dataclass(frozen=True, slots=True)
class Condition:
    fact_type: str
    field: str
    operator: str
    value: Any


@dataclass(frozen=True, slots=True)
class Conclusion:
    type: str
    payload: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class Rule:
    id: str
    revision: int
    category: str
    priority: int
    description: str
    conditions: Mapping[str, Any]
    conclusions: tuple[Conclusion, ...]


@dataclass(frozen=True, slots=True)
class Evaluation:
    rule_id: str
    conclusions: tuple[Conclusion, ...]
    matched: bool = True
    derived_facts: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class CompiledRules:
    source: str
    rules: tuple[Rule, ...]


def _fail(message: str) -> None:
    raise RuleValidationError(message)


def _check_scalar(value: Any, where: str) -> None:
    if value is None or isinstance(value, (dict, list)):
        _fail(f"{where} must be a scalar")
    if isinstance(value, str) and len(value) > 256:
        _fail(f"{where} is too long")


def _validate_condition(node: Any, where: str = "conditions") -> None:
    if not isinstance(node, dict) or len(node) != 1:
        _fail(f"{where} must contain exactly one of all, any, or leaf")
    key, value = next(iter(node.items()))
    if key in {"all", "any"}:
        if not isinstance(value, list) or not value or len(value) > 20:
            _fail(f"{where}.{key} must be a non-empty list of at most 20 conditions")
        for index, child in enumerate(value):
            _validate_condition(child, f"{where}.{key}[{index}]")
        return
    if key != "leaf" or not isinstance(value, dict) or set(value) != {"fact_type", "field", "operator", "value"}:
        _fail(f"{where} contains an unsupported condition")
    fact_type, field, operator = value["fact_type"], value["field"], value["operator"]
    if fact_type not in FACT_TYPES:
        _fail(f"unknown fact type: {fact_type!r}")
    if field not in _FIELD_TYPES[fact_type]:
        _fail(f"field {field!r} is not allowed for {fact_type}")
    if operator not in OPERATORS:
        _fail(f"unknown operator: {operator!r}")
    if operator == "in":
        if not isinstance(value["value"], list) or not value["value"] or len(value["value"]) > 20:
            _fail("in requires a non-empty list of at most 20 scalar values")
        for item in value["value"]:
            _check_scalar(item, f"{where}.leaf.value item")
    else:
        _check_scalar(value["value"], f"{where}.leaf.value")


def _validate_conclusion(raw: Any, where: str) -> Conclusion:
    if not isinstance(raw, dict) or "type" not in raw:
        _fail(f"{where} must be an object with type")
    kind = raw["type"]
    if kind not in CONCLUSION_TYPES:
        _fail(f"unsupported conclusion type: {kind!r}")
    payload = {key: value for key, value in raw.items() if key != "type"}
    if any(not isinstance(key, str) or not _SAFE_NAME.match(key.replace(".", "_")) for key in payload):
        _fail(f"{where} has an invalid field name")
    if kind in {"propose_measure", "reject_measure"} and payload.get("measure") not in MEASURES:
            _fail(f"unknown measure: {payload.get('measure')!r}")
    if kind == "derive_fact":
        if payload.get("fact_type") not in FACT_TYPES or not isinstance(payload.get("values"), dict):
            _fail(f"{where} requires a trusted fact_type and values")
        for field in payload["values"]:
            if field not in _FIELD_TYPES[payload["fact_type"]]:
                _fail(f"unknown derived fact field: {field!r}")
    for value in payload.values():
        _check_scalar(value, where) if not isinstance(value, dict) else None
    return Conclusion(kind, payload)


def validate(data: Any) -> tuple[Rule, ...]:
    """Validate and parse a JSON object/list. Raises RuleValidationError."""
    raw_rules = data.get("rules") if isinstance(data, dict) and set(data) <= {"version", "rules"} else data
    if not isinstance(raw_rules, list) or not raw_rules or len(raw_rules) > 200:
        _fail("rules must be a non-empty list of at most 200 items")
    result: list[Rule] = []
    seen: set[str] = set()
    for index, raw in enumerate(cast(list[Any], raw_rules)):
        where = f"rules[{index}]"
        if not isinstance(raw, dict):
            _fail(f"{where} must be an object")
        required = {"id", "revision", "category", "priority", "description", "conditions", "conclusions"}
        if set(raw) != required:
            _fail(f"{where} fields must be exactly {sorted(required)}")
        rule_id = raw["id"]
        if not isinstance(rule_id, str) or not re.fullmatch(r"R[0-9]{2,3}", rule_id) or rule_id in seen:
            _fail(f"invalid or duplicate rule id: {rule_id!r}")
        seen.add(rule_id)
        if not isinstance(raw["revision"], int) or raw["revision"] < 1:
            _fail(f"{where}.revision must be a positive integer")
        if raw["category"] not in CATEGORIES or not isinstance(raw["priority"], int):
            _fail(f"{where} has invalid category or priority")
        if not isinstance(raw["description"], str) or not raw["description"].strip():
            _fail(f"{where}.description must be non-empty")
        _validate_condition(raw["conditions"], f"{where}.conditions")
        conclusions = raw["conclusions"]
        if not isinstance(conclusions, list) or not conclusions or len(conclusions) > 5:
            _fail(f"{where}.conclusions must contain 1 to 5 items")
        result.append(Rule(rule_id, raw["revision"], raw["category"], raw["priority"], raw["description"], raw["conditions"], tuple(_validate_conclusion(item, f"{where}.conclusions[{i}]") for i, item in enumerate(conclusions))))
    return tuple(sorted(result, key=lambda rule: (-rule.priority, rule.id)))


def load_rules(path: str | Path | None = None) -> tuple[Rule, ...]:
    """Load and validate the bundled rules, or a supplied JSON file."""
    source = Path(path) if path is not None else Path(__file__).resolve().parents[2] / "data" / "initial_rules.json"
    with source.open(encoding="utf-8") as stream:
        return validate(json.load(stream))


def _quote(value: Any) -> str:
    if value is UNKNOWN:
        return '"UNKNOWN"'
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    _fail("non-scalar value cannot be compiled")
    return ""  # pragma: no cover


def _clips_condition(node: Mapping[str, Any], counter: list[int] | None = None) -> str:
    counter = counter if counter is not None else [0]
    if "leaf" in node:
        leaf = node["leaf"]
        variable = f"?value{counter[0]}"
        counter[0] += 1
        op = {"eq": "eq", "neq": "neq", "gt": ">", "gte": ">=", "lt": "<", "lte": "<=", "in": "eq"}[leaf["operator"]]
        # A generic trusted template keeps user field names in data, not syntax.
        test = f"({op} {variable} {_quote(leaf['value'])})"
        return f"(rule-fact (fact-type {_quote(leaf['fact_type'])}) (field {_quote(leaf['field'])}) (value {variable})) (test {test})"
    source_key = "all" if "all" in node else "any"
    clips_key = "and" if source_key == "all" else "or"
    if source_key == "all":
        return f"({clips_key} " + " ".join(_clips_condition(item, counter) for item in node[source_key]) + ")"
    # Each OR branch is a complete CE group.  Without the explicit `and`,
    # CLIPS can evaluate a branch's test before its variable is bound.
    branches = [f"(and {_clips_condition(item, counter)})" for item in node[source_key]]
    return f"({clips_key} " + " ".join(branches) + ")"


def compile(rules: Rule | Iterable[Rule]) -> CompiledRules:
    """Render validated rules using only trusted templates and RHS actions."""
    items = (rules,) if isinstance(rules, Rule) else tuple(rules)
    # Revalidate object shape by identity of the dataclass is sufficient; callers
    # cannot inject CLIPS source because no source field exists in Rule.
    lines = ["(deftemplate rule-fact (slot fact-type) (slot field) (slot value))", "(deftemplate inference-trace (slot rule-id) (slot conclusion))"]
    for rule in items:
        lhs = _clips_condition(rule.conditions)
        rhs: list[str] = []
        for conclusion in rule.conclusions:
            kind = conclusion.type
            if kind == "derive_fact":
                rhs.append(f"(assert (inference-trace (rule-id {_quote(rule.id)}) (conclusion {_quote(kind)})))")
            else:
                value = conclusion.payload.get("measure", conclusion.payload.get("strategy", kind))
                rhs.append(f"(assert (inference-trace (rule-id {_quote(rule.id)}) (conclusion {_quote(str(value))})))")
        lines.append(f"(defrule {rule.id} {lhs} => {' '.join(rhs)})")
    return CompiledRules("\n".join(lines), tuple(items))


def _value(facts: Mapping[Any, Any], fact_type: str, field: str) -> Any:
    direct = facts.get(field, UNKNOWN)
    if direct is not UNKNOWN:
        return direct
    typed = facts.get(fact_type, UNKNOWN)
    if isinstance(typed, Mapping):
        return typed.get(field, UNKNOWN)
    return UNKNOWN


def _compare(actual: Any, operator: str, expected: Any) -> bool:
    if actual is UNKNOWN or expected is UNKNOWN:
        return False
    try:
        if operator == "eq": return actual == expected
        if operator == "neq": return actual != expected
        if operator == "gt": return actual > expected
        if operator == "gte": return actual >= expected
        if operator == "lt": return actual < expected
        if operator == "lte": return actual <= expected
        if operator == "in": return actual in expected if isinstance(expected, (list, tuple, set, frozenset)) else actual == expected
    except (TypeError, ValueError):
        return False
    return False


def _evaluate_condition(node: Mapping[str, Any], facts: Mapping[Any, Any]) -> bool:
    if "leaf" in node:
        leaf = node["leaf"]
        return _compare(_value(facts, leaf["fact_type"], leaf["field"]), leaf["operator"], leaf["value"])
    children = node.get("all") if "all" in node else node.get("any")
    values = [_evaluate_condition(item, facts) for item in cast(list[Mapping[str, Any]], children)]
    return all(values) if "all" in node else any(values)


def evaluate(
    rules: Iterable[Rule], facts: Mapping[Any, Any], *, max_steps: int = 100
) -> tuple[Evaluation, ...]:
    """Run bounded forward chaining over a private fact snapshot.

    A rule fires at most once per evaluation.  This makes cycles finite while
    still allowing a derived fact to enable a later rule.  The caller receives
    only value objects; the input mapping is never mutated.
    """
    if not isinstance(facts, Mapping):
        raise TypeError("facts must be a mapping of fields or fact types")
    if not isinstance(max_steps, int) or max_steps < 1:
        raise ValueError("max_steps must be a positive integer")
    working: dict[Any, Any] = dict(facts)
    fired: set[str] = set()
    results: list[Evaluation] = []
    steps = 0
    items = tuple(rules)
    while True:
        progress = False
        for rule in items:
            if rule.id in fired or not _evaluate_condition(rule.conditions, working):
                continue
            steps += 1
            if steps > max_steps:
                raise EvaluationLimitError(f"inference step limit exceeded: {max_steps}")
            fired.add(rule.id)
            derived: list[str] = []
            for conclusion in rule.conclusions:
                if conclusion.type != "derive_fact":
                    continue
                fact_type = conclusion.payload["fact_type"]
                values = conclusion.payload["values"]
                current = working.get(fact_type, {})
                if not isinstance(current, Mapping):
                    current = {}
                working[fact_type] = {**current, **values}
                derived.append(fact_type)
            results.append(Evaluation(rule.id, rule.conclusions, derived_facts=tuple(derived)))
            progress = True
        if not progress:
            return tuple(results)


__all__ = ["CONCLUSION_TYPES", "MEASURES", "OPERATORS", "CompiledRules", "Conclusion", "Condition", "Evaluation", "EvaluationLimitError", "Rule", "RuleValidationError", "compile", "evaluate", "load_rules", "validate"]
