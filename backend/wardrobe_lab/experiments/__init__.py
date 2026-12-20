"""Experiments as plug-ins (ARCHITECTURE.md, "Experiments as plug-ins").

An experiment registers its definition (number, title, question) and two functions:
`collect` reads the collection's current inputs and fingerprints them; `compute` turns
those inputs into findings and is pure. `services/experiments.py` runs and stores them.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session


@dataclass(frozen=True)
class ExperimentDef:
    id: str
    number: str
    title: str
    question: str
    version: str = "0.0.0"
    required_analyzers: tuple[str, ...] = ()
    # collect(session, params) -> an object with .fingerprint, .params and .inputs
    collect: Callable[[Session, Mapping[str, Any]], Any] | None = None
    # compute(collected) -> the stored result: findings, profile, inputs
    compute: Callable[[Any], dict[str, Any]] | None = None


REGISTRY: dict[str, ExperimentDef] = {}


def register(exp: ExperimentDef) -> ExperimentDef:
    REGISTRY[exp.id] = exp
    return exp


from wardrobe_lab.experiments.e001_obsession import E001  # noqa: E402, F401
