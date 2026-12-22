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

# In-process record of computations under way and of the last failure, per experiment.
_COMPUTING: set[str] = set()
_FAILED: dict[str, str] = {}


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
            _FAILED.pop(exp.id, None)
            return found
        t0 = time.perf_counter()
        _COMPUTING.add(exp.id)
        try:
            values = exp.compute(collected)
        except Exception as exc:
            _FAILED[exp.id] = f"{type(exc).__name__}: {exc}"
            raise
        finally:
            _COMPUTING.discard(exp.id)
        _FAILED.pop(exp.id, None)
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


def latest(session: Session, exp_id: str) -> CollectionSnapshot | None:
    return session.scalar(
        select(CollectionSnapshot)
        .where(CollectionSnapshot.kind == KIND, CollectionSnapshot.method == exp_id)
        .order_by(CollectionSnapshot.id.desc())
    )


def status(session: Session, exp: ExperimentDef) -> dict[str, Any]:
    """Where the experiment's findings stand, without computing them: the one source the
    masthead, the Findings page and the Studio read.

    - not_computed: no snapshot was ever stored;
    - computing: a computation is running in this process;
    - failed: the last computation raised an error;
    - outdated: the latest snapshot was made from other inputs than the collection now has
      (a specimen, record, mask or measurement changed); opening the findings recomputes;
    - incomplete: the findings match the collection, but some specimens are left out for
      missing measurements, or some findings are withheld for too few specimens;
    - complete: the findings match the collection, and every finding could be computed
      from every eligible specimen.
    """
    assert exp.collect is not None
    collected = exp.collect(session, {})
    snap = latest(session, exp.id)
    current = session.scalar(
        select(CollectionSnapshot).where(CollectionSnapshot.fingerprint == collected.fingerprint)
    )
    shown = current or snap
    values: dict[str, Any] = dict(shown.values) if shown is not None else {}
    findings = values.get("findings") or []
    withheld = [str(f["key"]) for f in findings if f.get("status") != "ok"]
    partner = "partner piece"
    missing = [x for x in collected.excluded if not str(x["reason"]).startswith(partner)]
    if exp.id in _COMPUTING:
        state = "computing"
    elif exp.id in _FAILED:
        state = "failed"
    elif snap is None:
        state = "not_computed"
    elif current is None:
        state = "outdated"
    elif missing or withheld:
        state = "incomplete"
    else:
        state = "complete"
    return {
        "experiment": exp.id,
        "state": state,
        "version": exp.version,
        "snapshot_id": None if shown is None else shown.id,
        "snapshot_version": None if shown is None else shown.method_version,
        "computed_at": None if shown is None else shown.created_at,
        "current_fingerprint": collected.fingerprint,
        "total_items": collected.total_items,
        "specimens_measured": len(collected.specimens),
        "missing_measurements": missing,
        "findings": len(findings),
        "withheld": withheld,
        "error": _FAILED.get(exp.id),
    }
