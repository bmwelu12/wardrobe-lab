"""Run the registered analyzers on a photograph's current mask and store the results.

A stored result is reused when analyzer, version, params and mask version all match
(a mask version's file never changes); otherwise the analyzer runs again. The SHA-256
of the working image + mask file is stored with every result as provenance. An analyzer
that requires another (e.g. print structure needs the colour clusters) gets that
analyzer's current result on the same mask; the input result ids are part of the reuse
key and stored in the result's summary as `inputs`, so it re-runs whenever its input
changes (for instance after the owner sets k). Owner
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

import wardrobe_lab.analysis.colour
import wardrobe_lab.analysis.print_structure
import wardrobe_lab.analysis.texture  # noqa: F401  (registers texture.glcm_fft)
from wardrobe_lab.analysis import base
from wardrobe_lab.services import isolation, sessions
from wardrobe_lab.storage.files import FileStore, MaskFileKind
from wardrobe_lab.storage.models import AnalysisResult, ItemCorrection, Photo

_LOCK = threading.Lock()
KEEP = object()  # sentinel: keep the owner's previous overrides


class AnalysisError(ValueError):
    """A request that cannot be run (no usable mask, bad parameters)."""


def _png(arr: NDArray[np.uint8]) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr, "L").save(buf, format="PNG")
    return buf.getvalue()


def input_hash(store: FileStore, photo: Photo, corr: ItemCorrection | None = None) -> str:
    """SHA-256 of the image analysed (the corrected one, if any) and the mask file."""
    mask = photo.current_mask
    assert mask is not None
    h = hashlib.sha256()
    image = store.working_path(photo) if corr is None else store.corrected_path(photo, corr.card_id)
    h.update(image.read_bytes())
    h.update(store.mask_path(photo, mask.version, MaskFileKind.MASK).read_bytes())
    return h.hexdigest()


def _make_current(photo: Photo, result: AnalysisResult) -> None:
    for r in photo.results:
        if r.analyzer == result.analyzer:
            r.is_current = r is result


def analyse_photo(
    session: Session,
    store: FileStore,
    photo: Photo,
    *,
    names: list[str] | None = None,
    overrides: Mapping[str, Mapping[str, Any] | None] | None = None,
) -> list[AnalysisResult]:
    """Analyse the photograph's current mask. `overrides[name]` = None resets to automatic;
    a missing name keeps the owner's previous overrides for that analyzer."""
    mask = photo.current_mask
    if mask is None or mask.status != "ok":
        raise AnalysisError("the photograph has no usable mask yet; isolate it first")
    if mask.confirmed_at is None:
        raise AnalysisError(
            "the garment isolation is not confirmed; review and confirm the mask first"
        )
    out: list[AnalysisResult] = []
    with _LOCK:
        # The session's grey-card correction, if any: measured on the corrected image, with
        # the mask from the uncorrected one (sessions.py).
        corr = sessions.ensure_correction(session, store, photo)
        if corr is None:
            pixels, _ = isolation.load_working(store, photo)
        else:
            pixels, _ = sessions.load_corrected(store, corr)
        corr_id = None if corr is None else corr.id
        mask_arr = isolation.load_mask(store, photo, mask.version)
        ihash = input_hash(store, photo, corr)
        wanted = None if names is None else base.with_dependents(names)
        for analyzer in base.ordered(wanted):
            previous = photo.current_result(analyzer.name)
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
            upstream, missing = _upstream(photo, analyzer, mask.id)
            inputs = {name: u.result_id for name, u in upstream.items()}
            # Reuse needs the same input results too; params_hash stays the parameters' hash.
            cached = next(
                (
                    r
                    for r in photo.results
                    if r.analyzer == analyzer.name
                    and r.version == analyzer.version
                    and r.params_hash == phash
                    and r.mask_id == mask.id
                    and r.correction_id == corr_id
                    and (r.summary or {}).get("inputs", {}) == inputs
                ),
                None,
            )
            if cached is not None:
                _make_current(photo, cached)
                session.commit()
                out.append(cached)
                continue
            if missing:
                measured = base.Measured(
                    status="failed",
                    params=params,
                    duration_ms=0,
                    failure_reason=missing,
                )
            else:
                ctx = base.ItemContext(pixels, mask_arr, upstream)
                try:
                    measured = analyzer.run(ctx, params)
                except ValueError as exc:
                    raise AnalysisError(str(exc)) from exc
            summary = None if measured.values is None else analyzer.summarise(measured.values)
            if analyzer.requires:
                summary = {**(summary or {}), "inputs": inputs}
            result = AnalysisResult(
                item_id=photo.item_id,
                photo_id=photo.id,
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
                summary=summary,
                artefacts=sorted(measured.artefacts),
                duration_ms=measured.duration_ms,
                is_current=False,
                correction_id=corr_id,
            )
            session.add(result)
            photo.results.append(result)
            session.flush()
            for name, arr in measured.artefacts.items():
                store.write_artefact(photo.item_id, result.id, name, _png(arr))
            _make_current(photo, result)
            session.commit()
            out.append(result)
    return out


def _upstream(
    photo: Photo, analyzer: base.Analyzer, mask_id: int
) -> tuple[dict[str, base.Upstream], str | None]:
    """Current results this analyzer requires, or the reason it cannot run."""
    out: dict[str, base.Upstream] = {}
    for dep in analyzer.requires:
        r = photo.current_result(dep)
        if r is None or r.mask_id != mask_id:
            return out, f"needs a {dep} result for this mask first"
        if r.status != "ok" or r.values is None:
            return out, f"needs a {dep} result, which failed: {r.failure_reason}"
        out[dep] = base.Upstream(r.id, r.version, r.values)
    return out, None


def needs_analysis(photo: Photo) -> bool:
    mask = photo.current_mask
    if mask is None or mask.status != "ok" or mask.confirmed_at is None:
        return False
    card = photo.current_card
    want_card = None if card is None else card.id
    for analyzer in base.ordered():
        r = photo.current_result(analyzer.name)
        if r is None or r.mask_id != mask.id:
            return True
        if (None if r.correction is None else r.correction.card_id) != want_card:
            return True
        if analyzer.requires:
            current = {
                dep: d.id
                for dep in analyzer.requires
                if (d := photo.current_result(dep)) is not None
            }
            if (r.summary or {}).get("inputs", {}) != current:
                return True
    return False


def process_pending(
    factory: sessionmaker[Session],
    store: FileStore,
    item_ids: list[int] | None = None,
    *,
    confirm_auto: bool = False,
) -> int:
    """Isolate photographs without a mask, then analyse those whose confirmed mask has
    missing or stale analysis, for every item or these ones. Runs in the background after
    uploads and mask changes. Returns how many photographs were analysed. `confirm_auto`
    (Settings.confirm_auto_isolation, fixtures only) confirms new automatic masks."""
    isolation.isolate_missing(factory, store, item_ids)
    if confirm_auto:
        isolation.confirm_automatic(factory, item_ids)
    with factory() as session:
        stmt = select(Photo.id).order_by(Photo.id)
        if item_ids is not None:
            stmt = stmt.where(Photo.item_id.in_(item_ids))

        def run(photo: Photo) -> bool:
            if not needs_analysis(photo):
                return False
            analyse_photo(session, store, photo)
            return True

        return isolation.for_each_photo(factory, store, session, list(session.scalars(stmt)), run)
