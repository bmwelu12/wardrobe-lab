"""Run background isolation for photographs and store each run as a mask version."""

from __future__ import annotations

import hashlib
import io
import threading
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from wardrobe_lab.analysis import interactive
from wardrobe_lab.analysis import segmentation as seg
from wardrobe_lab.storage.files import FileStore, MaskFileKind, PhotoKey
from wardrobe_lab.storage.models import Item, ItemMask, Photo, utcnow

# One isolation at a time per process: versions are numbered sequentially and
# GrabCut is CPU-bound anyway.
_LOCK = threading.Lock()


class IsolationError(ValueError):
    """A request that cannot be run (e.g. an unknown base version)."""


def load_working(store: FileStore, photo: PhotoKey) -> tuple[NDArray[np.uint8], str]:
    data = store.working_path(photo).read_bytes()
    pixels = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.uint8)
    return pixels, hashlib.sha256(data).hexdigest()


def load_mask(store: FileStore, photo: PhotoKey, version: int) -> seg.Mask:
    img = Image.open(store.mask_path(photo, version, MaskFileKind.MASK)).convert("L")
    return (np.asarray(img, dtype=np.uint8) > 127).astype(np.uint8)


def _png(arr: NDArray[np.uint8], mode: str) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr, mode).save(buf, format="PNG")
    return buf.getvalue()


def mask_png(mask: seg.Mask) -> bytes:
    """A mask as an 8-bit PNG: 255 = garment, 0 = background."""
    return _png((mask > 0).astype(np.uint8) * 255, "L")


def _mask_files(pixels: NDArray[np.uint8], mask: seg.Mask) -> dict[MaskFileKind, bytes]:
    rgba = seg.cutout(pixels, mask)
    h, w = mask.shape
    scale = min(1.0, 480 / max(h, w))
    thumb = rgba
    if scale < 1.0:
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        thumb = np.asarray(cv2.resize(rgba, size, interpolation=cv2.INTER_AREA), dtype=np.uint8)
    return {
        MaskFileKind.MASK: _png((mask * 255).astype(np.uint8), "L"),
        MaskFileKind.CUTOUT: _png(rgba, "RGBA"),
        MaskFileKind.CUTOUT_THUMB: _png(thumb, "RGBA"),
    }


def quality_json(q: seg.Quality | None) -> dict[str, Any] | None:
    if q is None:
        return None
    out = asdict(q)
    out["warnings"] = q.warnings()
    return out


def _store_result(
    session: Session,
    store: FileStore,
    photo: Photo,
    pixels: NDArray[np.uint8],
    input_sha: str,
    result: seg.SegmentationResult,
    *,
    created_by: str,
    corrections: dict[str, Any] | None = None,
    base_version: int | None = None,
) -> ItemMask:
    version = max((m.version for m in photo.masks), default=0) + 1
    if result.status == "ok" and result.mask is not None:
        store.write_mask_files(photo, version, _mask_files(pixels, result.mask))
    mask = ItemMask(
        item_id=photo.item_id,
        photo_id=photo.id,
        version=version,
        method=seg.NAME,
        method_version=seg.VERSION,
        params=result.params,
        corrections=corrections,
        base_version=base_version,
        status=result.status,
        failure_reason=result.failure_reason,
        quality=quality_json(result.quality),
        input_sha256=input_sha,
        duration_ms=result.duration_ms,
        created_by=created_by,
        is_current=False,
    )
    session.add(mask)
    photo.masks.append(mask)
    # A new successful run becomes current. A failed run becomes current only
    # when there is no working mask to fall back on, so a failed correction
    # never throws away a good mask.
    previous = photo.current_mask
    if result.status == "ok" or previous is None or previous.status == "failed":
        for m in photo.masks:
            m.is_current = m is mask
    session.commit()
    session.refresh(mask)
    return mask


def run_auto(session: Session, store: FileStore, photo: Photo) -> ItemMask:
    with _LOCK:
        pixels, sha = load_working(store, photo)
        result = seg.auto_segment(pixels)
        return _store_result(session, store, photo, pixels, sha, result, created_by="auto")


def run_correction(
    session: Session,
    store: FileStore,
    photo: Photo,
    *,
    base_version: int | None,
    rect: seg.Rect | None,
    strokes: list[seg.Stroke],
) -> ItemMask:
    with _LOCK:
        base = None
        if base_version is not None:
            m = next((m for m in photo.masks if m.version == base_version), None)
            if m is None:
                raise IsolationError(f"no mask version {base_version}")
            if m.status == "ok":
                base = load_mask(store, photo, base_version)
        pixels, sha = load_working(store, photo)
        result = seg.refine_segment(pixels, base, rect, strokes)
        corrections = {
            "rect": None if rect is None else asdict(rect),
            "strokes": [
                {"mode": s.mode, "width": s.width, "points": [list(p) for p in s.points]}
                for s in strokes
            ],
        }
        return _store_result(
            session,
            store,
            photo,
            pixels,
            sha,
            result,
            created_by="owner",
            corrections=corrections,
            base_version=base_version,
        )


def set_current(session: Session, photo: Photo, version: int) -> ItemMask:
    target = next((m for m in photo.masks if m.version == version), None)
    if target is None:
        raise IsolationError(f"no mask version {version}")
    if target.status != "ok":
        raise IsolationError(f"mask version {version} failed and cannot be used")
    for m in photo.masks:
        m.is_current = m is target
    session.commit()
    return target


@dataclass(frozen=True)
class _Key:
    item_id: int
    folder: str


def for_each_photo(
    factory: sessionmaker[Session],
    store: FileStore,
    session: Session,
    photo_ids: list[int],
    work: Callable[[Photo], bool],
) -> int:
    """Run background work photograph by photograph. The owner may delete a photograph, or its
    specimen, while this runs (replacing a photograph, deleting a piece just uploaded): that
    photograph is skipped, anything written for it meanwhile is removed, and the others still
    run. Any other failure is raised. Returns how many photographs `work` reported as done."""
    done = 0
    for pid in photo_ids:
        photo = session.get(Photo, pid)
        if photo is None:
            continue
        key = _Key(photo.item_id, photo.folder)
        try:
            if work(photo):
                done += 1
        except Exception:
            session.rollback()
            with factory() as check:
                if check.get(Photo, pid) is not None:
                    raise
                if check.get(Item, key.item_id) is None:
                    store.delete_item(key.item_id)
                else:
                    store.delete_photo(key, [])
    return done


def isolate_missing(
    factory: sessionmaker[Session], store: FileStore, item_ids: list[int] | None = None
) -> int:
    """Run automatic isolation for photographs (of these items) that have no mask yet.
    Returns how many ran."""
    with factory() as session:
        stmt = select(Photo.id).where(~Photo.masks.any()).order_by(Photo.id)
        if item_ids is not None:
            stmt = stmt.where(Photo.item_id.in_(item_ids))

        def run(photo: Photo) -> bool:
            run_auto(session, store, photo)
            return True

        return for_each_photo(factory, store, session, list(session.scalars(stmt)), run)


# --- owner isolation (segmentation.interactive) ------------------------------------------


def _base_for_edit(store: FileStore, photo: Photo, base_version: int | None) -> seg.Mask | None:
    if base_version is None:
        return None
    m = next((m for m in photo.masks if m.version == base_version), None)
    if m is None:
        raise IsolationError(f"no mask version {base_version}")
    return load_mask(store, photo, base_version) if m.status == "ok" else None


def preview_edit(
    store: FileStore, photo: Photo, base_version: int | None, ops: list[dict[str, Any]]
) -> tuple[interactive.EditResult, list[dict[str, Any]]]:
    """The mask the operations give, without storing anything (the editor's preview)."""
    pixels, _ = load_working(store, photo)
    h, w = pixels.shape[:2]
    try:
        clean = interactive.validate(ops, w, h)
    except interactive.EditRefused as exc:
        raise IsolationError(str(exc)) from exc
    base = _base_for_edit(store, photo, base_version)
    return interactive.edit(pixels, base, clean), clean


def run_edit(
    session: Session,
    store: FileStore,
    photo: Photo,
    *,
    base_version: int | None,
    ops: list[dict[str, Any]],
) -> ItemMask:
    """Store the owner's edit as a new mask version. It becomes current (unconfirmed)."""
    with _LOCK:
        pixels, sha = load_working(store, photo)
        h, w = pixels.shape[:2]
        try:
            clean = interactive.validate(ops, w, h)
        except interactive.EditRefused as exc:
            raise IsolationError(str(exc)) from exc
        base = _base_for_edit(store, photo, base_version)
        res = interactive.edit(pixels, base, clean)
        version = max((m.version for m in photo.masks), default=0) + 1
        if res.status == "ok" and res.mask is not None:
            store.write_mask_files(photo, version, _mask_files(pixels, res.mask))
        mask = ItemMask(
            item_id=photo.item_id,
            photo_id=photo.id,
            version=version,
            method=interactive.NAME,
            method_version=interactive.VERSION,
            params=res.params,
            corrections={"ops": clean},
            base_version=base_version,
            status=res.status,
            failure_reason=res.failure_reason,
            quality={"coverage": res.stats["coverage"], "warnings": [], **res.stats},
            input_sha256=sha,
            duration_ms=res.duration_ms,
            created_by="owner",
            is_current=False,
        )
        session.add(mask)
        photo.masks.append(mask)
        if res.status == "ok":
            for m in photo.masks:
                m.is_current = m is mask
        session.commit()
        session.refresh(mask)
        return mask


def confirm(session: Session, photo: Photo, version: int) -> ItemMask:
    """The owner confirms that this mask holds the garment and nothing else. It becomes
    the current mask; collection results may now use the measurements made on it."""
    target = next((m for m in photo.masks if m.version == version), None)
    if target is None:
        raise IsolationError(f"no mask version {version}")
    if target.status != "ok":
        raise IsolationError(f"mask version {version} failed and cannot be confirmed")
    for m in photo.masks:
        m.is_current = m is target
    if target.confirmed_at is None:
        target.confirmed_at = utcnow()
    session.commit()
    return target


def unconfirm(session: Session, photo: Photo, version: int) -> ItemMask:
    target = next((m for m in photo.masks if m.version == version), None)
    if target is None:
        raise IsolationError(f"no mask version {version}")
    target.confirmed_at = None
    session.commit()
    return target


def confirm_automatic(factory: sessionmaker[Session], item_ids: list[int] | None = None) -> None:
    """Confirm every current, unconfirmed automatic mask (Settings.confirm_auto_isolation:
    synthetic fixtures and tests only)."""
    with factory() as session:
        stmt = select(ItemMask).where(
            ItemMask.is_current.is_(True),
            ItemMask.status == "ok",
            ItemMask.created_by == "auto",
            ItemMask.confirmed_at.is_(None),
        )
        if item_ids is not None:
            stmt = stmt.where(ItemMask.item_id.in_(item_ids))
        for m in session.scalars(stmt).all():
            m.confirmed_at = utcnow()
        session.commit()


REVIEW_NOTES = {
    "awaiting_isolation": "No usable mask yet: select the garment.",
    "needs_review": "Automatic mask, not reviewed: it may hold background, skin or other "
    "garments. Check it, correct it if needed and confirm it before it is measured.",
    "manually_corrected": "Corrected by hand, not yet confirmed: confirm it to measure it.",
    "confirmed": "Confirmed; measurements are queued or running.",
    "reanalysis_required": "Confirmed, but the stored measurements were made on another "
    "mask, image or method version, so they are left out of collection results. A new "
    "mask or image is measured again automatically; a newer method version needs "
    "`make remeasure`, which keeps the old results beside the new ones.",
    "analysis_complete": "Confirmed and measured: counts in collection results.",
}


def review_state(photo: Photo) -> str:
    """Where a photograph's garment isolation stands for measurement (see REVIEW_NOTES)."""
    from wardrobe_lab.analysis import base  # local: analyzers register on import

    mask = photo.current_mask
    if mask is None or mask.status != "ok":
        return "awaiting_isolation"
    if mask.confirmed_at is None:
        return "manually_corrected" if mask.created_by == "owner" else "needs_review"
    from wardrobe_lab.services import pipeline  # local: pipeline imports this module

    if not pipeline.needs_analysis(photo):
        from wardrobe_lab.services.similarity import outdated

        current = [photo.current_result(a.name) for a in base.ordered()]
        if any(r is not None and outdated(r) for r in current):
            return "reanalysis_required"  # an older method version: make remeasure
        return "analysis_complete"
    from wardrobe_lab.services.similarity import outdated

    names = [a.name for a in base.ordered()]
    on_this_mask = [r for r in photo.results if r.mask_id == mask.id and r.analyzer in names]
    earlier = [r for r in photo.results if r.analyzer in names]
    if earlier and not on_this_mask:
        return "reanalysis_required"  # measured on an earlier mask only
    card = photo.current_card
    want_card = None if card is None else card.id
    live = [r for r in photo.results if r.is_current and r.analyzer in names]
    if any(
        r.mask_id != mask.id
        or outdated(r)
        or (None if r.correction is None else r.correction.card_id) != want_card
        for r in live
    ):
        return "reanalysis_required"  # a current result is from another mask, method or image
    return "confirmed"  # measuring: some analyzers have not run on this mask yet
