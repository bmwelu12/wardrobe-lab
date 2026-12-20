"""The three kinds of statement the Lab makes (README, "Three kinds of statement").

Every value the API returns to the interface is tagged with exactly one kind,
so measured findings can never be confused with records or styling opinions.
"""

from __future__ import annotations

from enum import StrEnum


class StatementKind(StrEnum):
    MEASURED = "measured"
    """Computed from pixels by a versioned, deterministic analyzer."""

    RECORDED = "recorded"
    """Entered by the owner (print family, purchase date, times worn)."""

    OPINION = "opinion"
    """Produced by the configurable styling rules."""


DESCRIPTIONS: dict[StatementKind, str] = {
    StatementKind.MEASURED: "Computed from the photograph by a versioned, deterministic method.",
    StatementKind.RECORDED: "Entered by the owner.",
    StatementKind.OPINION: "Produced by the styling rules; a subjective recommendation.",
}
