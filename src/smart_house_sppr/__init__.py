"""Smart-house energy decision-support prototype."""


def main() -> None:
    """Small CLI entry point for environments without the web extra."""
    from .rules import load_rules
    print(f"smart-house-sppr: {len(load_rules())} rules loaded")
