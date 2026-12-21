"""Run a registered experiment on the collection as it is now, and store the result.

The result is a collection snapshot (kind "experiment"), keyed by the fingerprint of
its inputs and parameters: asking again while nothing has changed returns the stored
snapshot, so a finding pinned in the Studio always reads the same values.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from wardrobe_lab.experiments import REGISTRY, ExperimentDef
from wardrobe_lab.storage import stored_once
from wardrobe_lab.storage.models import CollectionSnapshot

KIND = "experiment"


def get(exp_id: str) -> ExperimentDef:
    exp = REGISTRY.get(exp_id)
    if exp is None or exp.collect is None or exp.compute is None:
        raise KeyError(exp_id)
    return exp


def current_fingerprint(session: Session, exp: ExperimentDef, params: Mapping[str, Any]) -> str:
    assert exp.collect is not None
    return str(exp.collect(session, params).fingerprint)


def run(session: Session, exp: ExperimentDef, params: Mapping[str, Any]) -> CollectionSnapshot:
    assert exp.collect is not None and exp.compute is not None
    with stored_once.COMPUTE:
        collected = exp.collect(session, params)

        def find() -> CollectionSnapshot | None:
            return session.scalar(
                select(CollectionSnapshot).where(
                    CollectionSnapshot.fingerprint == collected.fingerprint
                )
            )

        found = find()
        if found is not None:
            return found
        t0 = time.perf_counter()
        values = exp.compute(collected)
        snap = CollectionSnapshot(
            kind=KIND,
            method=exp.id,
            method_version=exp.version,
            fingerprint=collected.fingerprint,
            params=collected.params,
            inputs=collected.inputs,
            values=values,
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
        return stored_once.insert_or_existing(session, snap, find)
