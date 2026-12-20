"""Run the registered analyzers on an item's current mask and store the results.

A stored result is reused when analyzer, version, params and mask version all match
(a mask version's file never changes); otherwise the analyzer runs again. The SHA-256
of the working image + mask file is stored with every result as provenance. Owner
overrides (e.g. a chosen k) are carried to re-analysis after a mask change, until the
owner resets them.
"""

from __future__ import annotations

import hashlib
import io
import threading
from collections.abc import Mapping
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

import wardrobe_lab.analysis.colour  # noqa: F401  (registers colour.kmeans_lab)
from wardrobe_lab.analysis import base
from wardrobe_lab.services import isolation
from wardrobe_lab.storage.files import FileStore, MaskFileKind
from wardrobe_lab.storage.models import AnalysisResult, Item

_LOCK = threading.Lock()
KEEP = object()  # sentinel: keep the owner's previous overrides


class AnalysisError(ValueError):
    """A request that cannot be run (no usable mask, bad parameters)."""


def _png(arr: NDArray[np.uint8]) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr, "L").save(buf, format="PNG")
    return buf.getvalue()


def input_hash(store: FileStore, item: Item) -> str:
    mask = item.current_mask
    assert mask is not None
    h = hashlib.sha256()
    h.update(store.working_path(item.id).read_bytes())
    h.update(store.mask_path(item.id, mask.version, MaskFileKind.MASK).read_bytes())
    return h.hexdigest()


def _make_current(item: Item, result: AnalysisResult) -> None:
    for r in item.results:
        if r.analyzer == result.analyzer:
            r.is_current = r is result


def analyse_item(
    session: Session,
    store: FileStore,
    item: Item,
    *,
    names: list[str] | None = None,
    overrides: Mapping[str, Mapping[str, Any] | None] | None = None,
) -> list[AnalysisResult]:
    """Analyse the item's current mask. `overrides[name]` = None resets to automatic;
    a missing name keeps the owner's previous overrides for that analyzer."""
    mask = item.current_mask
    if mask is None or mask.status != "ok":
        raise AnalysisError("the item has no usable mask yet; isolate it first")
    out: list[AnalysisResult] = []
    with _LOCK:
        pixels, _ = isolation.load_working(store, item.id)
        mask_arr = isolation.load_mask(store, item.id, mask.version)
        ihash = input_hash(store, item)
        ctx = base.ItemContext(pixels, mask_arr)
        for analyzer in base.ordered(names):
            previous = item.current_result(analyzer.name)
            given = (overrides or {}).get(analyzer.name, KEEP)
            if given is KEEP:
                owner = dict(previous.overrides or {}) if previous is not None else {}
            else:
                owner = dict(given or {})  # type: ignore[call-overload]
            try:
                params = base.resolve_params(analyzer, owner)
            except ValueError as exc:
                raise AnalysisError(str(exc)) from exc
            phash = base.params_hash(params)
            cached = next(
                (
                    r
                    for r in item.results
                    if r.analyzer == analyzer.name
                    and r.version == analyzer.version
                    and r.params_hash == phash
                    and r.mask_id == mask.id
                ),
                None,
            )
            if cached is not None:
                _make_current(item, cached)
                session.commit()
                out.append(cached)
                continue
            try:
                measured = analyzer.run(ctx, params)
            except ValueError as exc:
                raise AnalysisError(str(exc)) from exc
            result = AnalysisResult(
                item_id=item.id,
                mask_id=mask.id,
                analyzer=analyzer.name,
                version=analyzer.version,
                params=measured.params,
                params_hash=phash,
                overrides=owner or None,
                input_hash=ihash,
                status=measured.status,
                failure_reason=measured.failure_reason,
                values=measured.values,
                summary=None if measured.values is None else analyzer.summarise(measured.values),
                artefacts=sorted(measured.artefacts),
                duration_ms=measured.duration_ms,
                is_current=False,
            )
            session.add(result)
            item.results.append(result)
            session.flush()
            for name, arr in measured.artefacts.items():
                store.write_artefact(item.id, result.id, name, _png(arr))
            _make_current(item, result)
            session.commit()
            out.append(result)
    return out


def needs_analysis(item: Item) -> bool:
    mask = item.current_mask
    if mask is None or mask.status != "ok":
        return False
    for name in base.REGISTRY:
        r = item.current_result(name)
        if r is None or r.mask_id != mask.id:
            return True
    return False


def process_pending(
    factory: sessionmaker[Session], store: FileStore, item_ids: list[int] | None = None
) -> int:
    """Isolate items without a mask, then analyse items whose analysis is missing or
    stale. Runs in the background after uploads and mask changes. Returns items analysed."""
    isolation.isolate_missing(factory, store, item_ids)
    done = 0
    with factory() as session:
        stmt = select(Item).order_by(Item.id)
        if item_ids is not None:
            stmt = stmt.where(Item.id.in_(item_ids))
        for item in session.scalars(stmt).unique().all():
            if needs_analysis(item):
                analyse_item(session, store, item)
                done += 1
    return done
