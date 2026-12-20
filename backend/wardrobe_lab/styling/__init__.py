"""Styling rules and outfit recommendations (statement kind: opinion)."""

from __future__ import annotations

from importlib import resources


def default_yaml() -> str:
    """The default rule set shipped with the Lab."""
    return resources.files(__package__).joinpath("styling_rules.yaml").read_text("utf-8")
