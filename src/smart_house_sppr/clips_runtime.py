"""Native CLIPS runtime for the trusted, static knowledge base."""
from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from .domain import UNKNOWN
from .inference import Conclusion, Evaluation


class ClipsUnavailableError(RuntimeError):
    """Raised when the required clipspy dependency is unavailable."""


class ClipsInferenceLimitError(RuntimeError):
    """Raised when CLIPS reaches the inference activation limit."""


_RULES_PATH = Path(__file__).resolve().parents[2] / "data" / "rules.clp"


def _assert_facts(environment: Any, facts: Mapping[Any, Any]) -> None:
    template = environment.find_template("rule-fact")
    for fact_type, values in facts.items():
        if not isinstance(fact_type, str) or not isinstance(values, Mapping):
            continue
        for field, value in values.items():
            if not isinstance(field, str) or value is UNKNOWN:
                continue
            if isinstance(value, (dict, list, tuple, set, frozenset)):
                continue
            template.assert_fact(**{
                "fact-type": fact_type,
                "field": field,
                "value": value,
            })


def _conclusion(fact: Any) -> Conclusion:
    kind = str(fact["conclusion-type"])
    payload: dict[str, Any] = {}
    for slot in ("measure", "field", "code", "strategy"):
        value = str(fact[slot])
        if value:
            payload[slot] = value
    return Conclusion(kind, payload)


def run_clips(
    facts: Mapping[Any, Any], *, max_steps: int = 1000
) -> tuple[Evaluation, ...]:
    """Run the trusted CLIPS rules in a new environment and return value DTOs."""
    try:
        import clips
    except ImportError as exc:  # pragma: no cover - depends on optional extra
        raise ClipsUnavailableError("Install the 'clips' extra to run the expert system") from exc
    if not _RULES_PATH.is_file():
        raise FileNotFoundError(f"CLIPS rules file not found: {_RULES_PATH}")
    if not isinstance(facts, Mapping):
        raise TypeError("facts must be a mapping of fact types to mappings")
    if not isinstance(max_steps, int) or max_steps < 1:
        raise ValueError("max_steps must be a positive integer")

    environment = clips.Environment()
    environment.load(str(_RULES_PATH))
    environment.reset()
    _assert_facts(environment, facts)
    fired = environment.run(max_steps)
    if fired >= max_steps and any(environment.activations()):
        raise ClipsInferenceLimitError(f"inference step limit exceeded: {max_steps}")

    results: list[Evaluation] = []
    for fact in environment.facts():
        if fact.template.name != "inference-trace":
            continue
        rule_id = str(fact["rule-id"])
        conclusion = _conclusion(fact)
        matched = tuple(
            item for item in str(fact["matched-facts"]).split("; ") if item
        )
        results.append(Evaluation(
            rule_id,
            (conclusion,),
            matched_facts=matched,
        ))
    return tuple(results)


__all__ = ["ClipsInferenceLimitError", "ClipsUnavailableError", "run_clips"]
