"""Analyzer contract and registry (ARCHITECTURE.md, "Analyzer contract").

Analyzers are pure: they get pixels and a mask, return a `Measured`, and never touch
files or the database. The pipeline service loads inputs and stores outputs.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal, Protocol

import numpy as np
from numpy.typing import NDArray


@dataclass(frozen=True)
class Upstream:
    """The current result of an analyzer this one `requires`, on the same mask."""

    result_id: int
    version: str
    values: Mapping[str, Any]


@dataclass(frozen=True)
class ItemContext:
    pixels: NDArray[np.uint8]  # working image, sRGB, H×W×3
    mask: NDArray[np.uint8]  # current mask, 1 = item
    upstream: Mapping[str, Upstream] = field(default_factory=dict)


@dataclass
class Measured:
    status: Literal["ok", "failed"]
    params: dict[str, Any]
    duration_ms: int
    values: dict[str, Any] | None = None
    failure_reason: str | None = None
    # Intermediate images kept for figures and the Studio (e.g. a label map); stored as PNG.
    artefacts: dict[str, NDArray[np.uint8]] = field(default_factory=dict)


class Analyzer(Protocol):
    name: str
    version: str
    requires: tuple[str, ...]
    default_params: Mapping[str, Any]
    summary: str
    limitations: tuple[str, ...]

    def run(self, ctx: ItemContext, params: Mapping[str, Any]) -> Measured: ...

    def summarise(self, values: Mapping[str, Any]) -> dict[str, Any]:
        """A small extract of `values` for lists (stored separately)."""
        ...


REGISTRY: dict[str, Analyzer] = {}


def register(analyzer: Analyzer) -> Analyzer:
    if analyzer.name in REGISTRY:
        raise ValueError(f"analyzer {analyzer.name} registered twice")
    REGISTRY[analyzer.name] = analyzer
    return analyzer


def resolve_params(analyzer: Analyzer, overrides: Mapping[str, Any] | None) -> dict[str, Any]:
    unknown = set(overrides or {}) - set(analyzer.default_params)
    if unknown:
        raise ValueError(f"unknown parameters for {analyzer.name}: {sorted(unknown)}")
    return {**analyzer.default_params, **(overrides or {})}


def params_hash(params: Mapping[str, Any]) -> str:
    return hashlib.sha256(json.dumps(params, sort_keys=True).encode()).hexdigest()


def with_dependents(names: list[str]) -> list[str]:
    """`names` plus every analyzer that requires one of them, directly or not."""
    out = set(names)
    grew = True
    while grew:
        grew = False
        for a in REGISTRY.values():
            if a.name not in out and out.intersection(a.requires):
                out.add(a.name)
                grew = True
    return sorted(out)


def ordered(names: list[str] | None = None) -> list[Analyzer]:
    """Registered analyzers in dependency order."""
    wanted = list(REGISTRY) if names is None else names
    out: list[Analyzer] = []

    def visit(name: str, stack: tuple[str, ...]) -> None:
        if name in stack:
            raise ValueError(f"dependency cycle: {' → '.join((*stack, name))}")
        a = REGISTRY[name]
        if a in out:
            return
        for dep in a.requires:
            visit(dep, (*stack, name))
        out.append(a)

    for n in sorted(wanted):
        visit(n, ())
    return out
