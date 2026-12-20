"""Run background isolation for items and store each run as a mask version."""

from __future__ import annotations

import hashlib
import io
import threading
from dataclasses import asdict
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from wardrobe_lab.analysis import segmentation as seg
from wardrobe_lab.storage.files import FileStore, MaskFileKind
from wardrobe_lab.storage.models import Item, ItemMask

# One isolation at a time per process: versions are numbered sequentially and
# GrabCut is CPU-bound anyway.
_LOCK = threading.Lock()


class IsolationError(ValueError):
    """A request that cannot be run (e.g. an unknown base version)."""


def load_working(store: FileStore, item_id: int) -> tuple[NDArray[np.uint8], str]:
    data = store.working_path(item_id).read_bytes()
    pixels = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.uint8)
    return pixels, hashlib.sha256(data).hexdigest()


def load_mask(store: FileStore, item_id: int, version: int) -> seg.Mask:
    img = Image.open(store.mask_path(item_id, version, MaskFileKind.MASK)).convert("L")
    return (np.asarray(img, dtype=np.uint8) > 127).astype(np.uint8)


def _png(arr: NDArray[np.uint8], mode: str) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr, mode).save(buf, format="PNG")
    return buf.getvalue()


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
    item: Item,
    pixels: NDArray[np.uint8],
    input_sha: str,
    result: seg.SegmentationResult,
    *,
    created_by: str,
    corrections: dict[str, Any] | None = None,
    base_version: int | None = None,
) -> ItemMask:
    version = max((m.version for m in item.masks), default=0) + 1
    if result.status == "ok" and result.mask is not None:
        store.write_mask_files(item.id, version, _mask_files(pixels, result.mask))
    mask = ItemMask(
        item_id=item.id,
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
    item.masks.append(mask)
    # A new successful run becomes current. A failed run becomes current only
    # when there is no working mask to fall back on, so a failed correction
    # never throws away a good mask.
    previous = item.current_mask
    if result.status == "ok" or previous is None or previous.status == "failed":
        for m in item.masks:
            m.is_current = m is mask
    session.commit()
    session.refresh(mask)
    return mask


def run_auto(session: Session, store: FileStore, item: Item) -> ItemMask:
    with _LOCK:
        pixels, sha = load_working(store, item.id)
        result = seg.auto_segment(pixels)
        return _store_result(session, store, item, pixels, sha, result, created_by="auto")


def run_correction(
    session: Session,
    store: FileStore,
    item: Item,
    *,
    base_version: int | None,
    rect: seg.Rect | None,
    strokes: list[seg.Stroke],
) -> ItemMask:
    with _LOCK:
        base = None
        if base_version is not None:
            m = next((m for m in item.masks if m.version == base_version), None)
            if m is None:
                raise IsolationError(f"no mask version {base_version}")
            if m.status == "ok":
                base = load_mask(store, item.id, base_version)
        pixels, sha = load_working(store, item.id)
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
            item,
            pixels,
            sha,
            result,
            created_by="owner",
            corrections=corrections,
            base_version=base_version,
        )


def set_current(session: Session, item: Item, version: int) -> ItemMask:
    target = next((m for m in item.masks if m.version == version), None)
    if target is None:
        raise IsolationError(f"no mask version {version}")
    if target.status != "ok":
        raise IsolationError(f"mask version {version} failed and cannot be used")
    for m in item.masks:
        m.is_current = m is target
    session.commit()
    return target


def isolate_missing(
    factory: sessionmaker[Session], store: FileStore, item_ids: list[int] | None = None
) -> int:
    """Run automatic isolation for items that have no mask yet. Returns how many ran."""
    done = 0
    with factory() as session:
        stmt = select(Item).where(~Item.masks.any()).order_by(Item.id)
        if item_ids is not None:
            stmt = stmt.where(Item.id.in_(item_ids))
        for item in session.scalars(stmt).unique().all():
            run_auto(session, store, item)
            done += 1
    return done
