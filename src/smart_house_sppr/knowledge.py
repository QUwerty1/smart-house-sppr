"""Validated JSON rule DSL and a restricted JSON-to-CLIPS compiler."""
from __future__ import annotations

import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

from .domain import FACT_DICTIONARY, FactType

_ALLOWED_OPERATORS = {"eq", "neq", "lt", "lte", "gt", "gte"}
_ALLOWED_CONCLUSIONS = {
    "propose_measure": "measure",
    "reject_measure": "measure",
    "request_information": "field",
    "report_anomaly": "code",
    "select_strategy": "strategy",
}
_ID_RE = re.compile(r"^R[0-9]{2,}$")


class RuleValidationError(ValueError):
    """Raised when a rule is outside the supported closed DSL."""


def _clips_string(value: str) -> str:
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _clips_value(value: Any) -> str:
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return str(value)
    if isinstance(value, str):
        return _clips_string(value)
    raise RuleValidationError("DSL values must be strings, numbers or booleans")


def _validate_leaf(leaf: Mapping[str, Any]) -> None:
    try:
        fact_type = FactType(str(leaf["fact_type"]))
        field = str(leaf["field"])
        operator = str(leaf["operator"])
        value = leaf["value"]
    except (KeyError, TypeError, ValueError) as exc:
        raise RuleValidationError("invalid condition leaf") from exc
    if field not in FACT_DICTIONARY[fact_type].fields:
        raise RuleValidationError(f"unsupported field: {field}")
    if operator not in _ALLOWED_OPERATORS:
        raise RuleValidationError(f"unsupported operator: {operator}")
    _clips_value(value)


def _validate_conditions(node: Mapping[str, Any]) -> None:
    if "leaf" in node:
        if len(node) != 1 or not isinstance(node["leaf"], Mapping):
            raise RuleValidationError("invalid leaf condition")
        _validate_leaf(node["leaf"])
        return
    keys = [key for key in ("all", "any") if key in node]
    if len(keys) != 1 or not isinstance(node[keys[0]], Sequence) or not node[keys[0]]:
        raise RuleValidationError("condition must contain one non-empty leaf/all/any node")
    for child in node[keys[0]]:
        if not isinstance(child, Mapping):
            raise RuleValidationError("condition children must be objects")
        _validate_conditions(child)


def validate_rule(rule: Mapping[str, Any]) -> dict[str, Any]:
    if not isinstance(rule, Mapping) or not _ID_RE.fullmatch(str(rule.get("id", ""))):
        raise RuleValidationError("rule id must match R<number>")
    if not isinstance(rule.get("revision"), int) or rule["revision"] < 1:
        raise RuleValidationError("revision must be a positive integer")
    if not isinstance(rule.get("conditions"), Mapping):
        raise RuleValidationError("conditions are required")
    _validate_conditions(rule["conditions"])
    conclusions = rule.get("conclusions")
    if not isinstance(conclusions, Sequence) or not conclusions:
        raise RuleValidationError("at least one conclusion is required")
    for conclusion in conclusions:
        if not isinstance(conclusion, Mapping):
            raise RuleValidationError("conclusion must be an object")
        kind = conclusion.get("type")
        if not isinstance(kind, str):
            raise RuleValidationError("conclusion type must be a string")
        required = _ALLOWED_CONCLUSIONS.get(kind)
        if required is None or not isinstance(conclusion.get(required), str) or not conclusion[required]:
            raise RuleValidationError(f"invalid conclusion: {kind}")
    return dict(rule)


def validate_ruleset(payload: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    rules = payload.get("rules") if isinstance(payload, Mapping) else None
    if not isinstance(rules, Sequence) or not rules:
        raise RuleValidationError("ruleset must contain a non-empty rules array")
    validated = tuple(validate_rule(rule) for rule in rules)
    ids = [rule["id"] for rule in validated]
    if len(ids) != len(set(ids)):
        raise RuleValidationError("rule ids must be unique")
    return validated


def _leaf_pattern(leaf: Mapping[str, Any]) -> str:
    fact_type = _clips_string(str(leaf["fact_type"]))
    field = _clips_string(str(leaf["field"]))
    value = _clips_value(leaf["value"])
    operator = leaf["operator"]
    if operator == "eq":
        return f"(rule-fact (fact-type {fact_type}) (field {field}) (value {value}))"
    if operator == "neq":
        return f"(rule-fact (fact-type {fact_type}) (field {field}) (value ?v&~{value}))"
    test = {"lt": "<", "lte": "<=", "gt": ">", "gte": ">="}[operator]
    return f"(rule-fact (fact-type {fact_type}) (field {field}) (value ?v&:(numberp ?v)&:({test} ?v {value})))"


def _condition_expression(node: Mapping[str, Any]) -> str:
    if "leaf" in node:
        return _leaf_pattern(node["leaf"])
    key = "all" if "all" in node else "any"
    expressions = [_condition_expression(child) for child in node[key]]
    if key == "all":
        return "\n    ".join(expressions)
    return "(or\n        " + "\n        ".join(expressions) + ")"


def _conclusion_assertion(rule_id: str, conclusion: Mapping[str, Any]) -> str:
    kind = str(conclusion["type"])
    slot = _ALLOWED_CONCLUSIONS[kind]
    return (
        f'(assert (inference-trace (rule-id {_clips_string(rule_id)}) '
        f'(conclusion-type {_clips_string(kind)}) ({slot} {_clips_string(str(conclusion[slot]))}) '
        f'(matched-facts "generated-by-{rule_id}")))'
    )


def compile_rule(rule: Mapping[str, Any]) -> str:
    validated = validate_rule(rule)
    condition = _condition_expression(validated["conditions"])
    rhs = "\n        ".join(
        _conclusion_assertion(validated["id"], conclusion)
        for conclusion in validated["conclusions"]
    )
    return (
        f"(defrule {validated['id']}\n    "
        + condition
        + f"\n  =>\n        {rhs})"
    )


def compile_ruleset(payload: Mapping[str, Any]) -> str:
    rules = validate_ruleset(payload)
    header = (
        '(deftemplate rule-fact (slot fact-type) (slot field) (slot value))\n'
        '(deftemplate inference-trace (slot rule-id) (slot conclusion-type) '
        '(slot measure) (slot field) (slot code) (slot strategy) (slot matched-facts))\n'
    )
    return header + "\n".join(compile_rule(rule) for rule in rules)


def explain_rule_conditions(rule: Mapping[str, Any], facts: Mapping[str, Any]) -> tuple[dict[str, Any], ...]:
    """Return unmet/unknown leaves for a rule without executing CLIPS code."""
    validate_rule(rule)
    explanations: list[dict[str, Any]] = []

    def compare(operator: str, actual: Any, expected: Any) -> bool | None:
        if actual is None:
            return None
        if operator == "eq": return actual == expected
        if operator == "neq": return actual != expected
        if not isinstance(actual, (int, float)) or isinstance(actual, bool):
            return False
        if operator == "lt": return actual < expected
        if operator == "lte": return actual <= expected
        if operator == "gt": return actual > expected
        if operator == "gte": return actual >= expected
        return False

    def walk(node: Mapping[str, Any]) -> bool | None:
        if "leaf" in node:
            leaf = node["leaf"]
            actual = facts.get(leaf["fact_type"], {}).get(leaf["field"])
            result = compare(leaf["operator"], actual, leaf["value"])
            if result is not True:
                explanations.append({
                    "factType": leaf["fact_type"], "field": leaf["field"],
                    "operator": leaf["operator"], "expected": leaf["value"],
                    "actual": actual, "status": "unknown" if result is None else "unmet",
                })
            return result
        key = "all" if "all" in node else "any"
        results = [walk(child) for child in node[key]]
        if key == "all":
            return bool(all(item is True for item in results))
        return True if any(item is True for item in results) else (None if any(item is None for item in results) else False)

    walk(rule["conditions"])
    return tuple(explanations)


def load_ruleset(raw: str) -> tuple[dict[str, Any], ...]:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise RuleValidationError("invalid JSON ruleset") from exc
    return validate_ruleset(payload)


__all__ = [
    "RuleValidationError",
    "compile_rule",
    "compile_ruleset",
    "load_ruleset",
    "validate_rule",
    "validate_ruleset",
]
