"""Experiments as plug-ins (ARCHITECTURE.md, "Experiments as plug-ins").

M5 needs only each experiment's definition (number, title, question) for Studio title
cards; metrics and findings arrive with M8.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ExperimentDef:
    id: str
    number: str
    title: str
    question: str


REGISTRY: dict[str, ExperimentDef] = {}


def register(exp: ExperimentDef) -> ExperimentDef:
    REGISTRY[exp.id] = exp
    return exp


from wardrobe_lab.experiments.e001_obsession import E001  # noqa: E402, F401
