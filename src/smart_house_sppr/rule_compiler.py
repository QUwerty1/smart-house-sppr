"""Compatibility facade for the DSL-to-CLIPS compiler."""
from .rules import CompiledRules, RuleValidationError, compile, load_rules, validate

__all__ = ["CompiledRules", "RuleValidationError", "compile", "load_rules", "validate"]
