"""Optional CLIPS runtime adapter with one isolated environment per call."""
from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from .domain import UNKNOWN
from .rules import Evaluation, Rule, compile


class ClipsUnavailableError(RuntimeError):
    """Raised when the optional clipspy dependency is not installed."""


def _constructs(source: str) -> list[str]:
    constructs: list[str] = []
    current: list[str] = []
    depth = 0
    for line in source.splitlines():
        current.append(line)
        depth += line.count("(") - line.count(")")
        if depth == 0 and current:
            constructs.append("\n".join(current))
            current = []
    if current:
        constructs.append("\n".join(current))
    return constructs


def _quote(value: Any) -> str:
    if value is UNKNOWN:
        return '"UNKNOWN"'
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (int, float)):
        return str(value)
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    raise TypeError("CLIPS facts only accept scalar values")


def _assert_facts(environment: Any, facts: Mapping[Any, Any]) -> None:
    for fact_type, values in facts.items():
        if not isinstance(fact_type, str) or not isinstance(values, Mapping):
            continue
        for field, value in values.items():
            if isinstance(value, (dict, list, tuple, set, frozenset)):
                continue
            environment.assert_string(
                f"(rule-fact (fact-type {_quote(fact_type)}) (field {_quote(str(field))}) (value {_quote(value)}))"
            )


def run_clips(rules: tuple[Rule, ...] | list[Rule], facts: Mapping[Any, Any]) -> tuple[Evaluation, ...]:
    """Compile and execute rules in a fresh CLIPS environment.

    No CLIPS objects escape this function.  The adapter returns the same
    value-only evaluation contract used by the Python evaluator.
    """
    try:
        import clips
    except ImportError as exc:  # pragma: no cover - depends on optional extra
        raise ClipsUnavailableError("Install the 'clips' extra to use the CLIPS runtime") from exc

    environment = clips.Environment()
    compiled = compile(rules)
    for construct in _constructs(compiled.source):
        environment.build(construct)
    _assert_facts(environment, facts)
    environment.run()
    by_id = {rule.id: rule for rule in rules}
    result: list[Evaluation] = []
    seen: set[str] = set()
    for fact in environment.facts():
        if fact.template.name != "inference-trace":
            continue
        rule_id = str(fact["rule-id"])
        if rule_id in seen or rule_id not in by_id:
            continue
        seen.add(rule_id)
        result.append(Evaluation(rule_id, by_id[rule_id].conclusions))
    return tuple(result)


__all__ = ["ClipsUnavailableError", "run_clips"]
