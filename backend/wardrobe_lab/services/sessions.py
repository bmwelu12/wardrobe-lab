"""Photo sessions and grey-card correction (ARCHITECTURE.md, "Photo sessions and colour
correction"; REQUIREMENTS §10, P3–P5).

A session groups photographs taken in the same light. The owner groups them (recorded);
capture dates read from the originals suggest groups. In one photograph per session the
owner marks an 18 % grey card; once the card passes its checks, every photograph in the
session gets a corrected working image (`colour.correction`), and colour, print and
texture are measured on it. Isolation keeps using the uncorrected image, so masks never
change because of a card.

Only the capture *date* is stored, never the time or the place.
"""

from __future__ import annotations

import hashlib
import io
from collections import defaultdict
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

import numpy as np
from numpy.typing import NDArray
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from wardrobe_lab.analysis import correction
from wardrobe_lab.analysis.normalise import ImageRejected, encode_png, normalise
from wardrobe_lab.services import isolation
from wardrobe_lab.storage.files import FileStore
from wardrobe_lab.storage.models import (
    AnalysisResult,
    Item,
    ItemCorrection,
    PhotoSession,
    SessionCard,
)

EXIF_IFD = 0x8769
DATE_TIME_ORIGINAL = 36867
DATE_TIME_DIGITIZED = 36868
DATE_TIME = 306


class SessionError(ValueError):
    """A request that cannot be done; the message says why."""


# --- capture dates ----------------------------------------------------------------------


def capture_date(data: bytes) -> date | None:
    """The day a photograph was taken, from its EXIF (DateTimeOriginal, else DateTimeDigitized,
    else DateTime). Only the date is returned; the time is discarded. None if absent or
    unreadable."""
    try:
        exif = Image.open(io.BytesIO(data)).getexif()
    except Exception:  # any unreadable file: no date
        return None
    sub = exif.get_ifd(EXIF_IFD)
    for raw in (sub.get(DATE_TIME_ORIGINAL), sub.get(DATE_TIME_DIGITIZED), exif.get(DATE_TIME)):
        if not raw:
            continue
        try:
            return datetime.strptime(str(raw).strip()[:10], "%Y:%m:%d").date()
        except ValueError:
            continue
    return None


def fill_capture_dates(session: Session, store: FileStore) -> int:
    """Read the capture date of every photograph not read yet (uploaded before M13).
    Returns how many were read."""
    items = session.scalars(select(Item).where(Item.captured_on_checked.is_(False))).all()
    for item in items:
        path = store.original_path(item.id)
        item.captured_on = capture_date(path.read_bytes()) if path is not None else None
        item.captured_on_checked = True
    if items:
        session.commit()
    return len(items)


def suggestions(session: Session, store: FileStore) -> dict[str, Any]:
    """Photographs in no session, grouped by capture date (a suggestion, never applied
    without the owner), and those with no date."""
    fill_capture_dates(session, store)
    free = session.scalars(select(Item).where(Item.session_id.is_(None)).order_by(Item.id)).unique()
    by_day: dict[date, list[int]] = defaultdict(list)
    undated: list[int] = []
    for item in free:
        if item.captured_on is None:
            undated.append(item.id)
        else:
            by_day[item.captured_on].append(item.id)
    return {
        "groups": [
            {"captured_on": d.isoformat(), "item_ids": ids} for d, ids in sorted(by_day.items())
        ],
        "undated": undated,
    }


# --- sessions ---------------------------------------------------------------------------


def _items(session: Session, ids: list[int]) -> list[Item]:
    found = list(session.scalars(select(Item).where(Item.id.in_(ids))).unique())
    missing = sorted(set(ids) - {i.id for i in found})
    if missing:
        raise SessionError(f"no specimen {', '.join(f'No. {i:03d}' for i in missing)}")
    return found


def create(session: Session, name: str, item_ids: list[int], notes: str | None) -> PhotoSession:
    ps = PhotoSession(name=name.strip() or "Untitled session", notes=notes)
    session.add(ps)
    session.flush()
    for item in _items(session, item_ids):
        item.session_id = ps.id
    session.commit()
    session.refresh(ps)
    return ps


def set_items(session: Session, ps: PhotoSession, add: list[int], remove: list[int]) -> list[int]:
    """Move photographs into or out of the session. Returns the ids that changed, which
    need measuring again (their basis changes)."""
    changed: list[int] = []
    for item in _items(session, add):
        if item.session_id != ps.id:
            item.session_id = ps.id
            changed.append(item.id)
    for item in _items(session, remove):
        if item.session_id == ps.id:
            item.session_id = None
            changed.append(item.id)
    session.commit()
    session.refresh(ps)
    return changed


def delete(session: Session, store: FileStore, ps: PhotoSession) -> list[int]:
    """Delete a session that has no card yet. One with a card is kept: corrected results
    depend on it. Returns the ids of its photographs (now in no session)."""
    if ps.cards:
        raise SessionError(
            "this session has a grey card, and results were measured with it; it cannot be "
            "deleted. Move its photographs to another session instead"
        )
    ids = [i.id for i in ps.items]
    for item in ps.items:
        item.session_id = None
    session.delete(ps)
    session.commit()
    store.delete_session(ps.id)
    return ids


# --- cards ------------------------------------------------------------------------------


def load_card(store: FileStore, card: SessionCard) -> NDArray[np.uint8]:
    img = Image.open(store.card_path(card.session_id, card.version)).convert("RGB")
    return np.asarray(img, dtype=np.uint8)


def set_card(
    session: Session,
    store: FileStore,
    ps: PhotoSession,
    rect: correction.Rect,
    *,
    item_id: int | None = None,
    upload: bytes | None = None,
    long_side: int = 1024,
) -> SessionCard:
    """A new card version from an item's photograph or an uploaded card photo. Accepted:
    it becomes the session's current card. Refused: stored with the reason; the previous
    card, if any, stays current."""
    if (item_id is None) == (upload is None):
        raise SessionError("give either a specimen's photograph or an uploaded card photo")
    original: bytes | None = None
    source_format: str | None = None
    if item_id is not None:
        item = session.get(Item, item_id)
        if item is None:
            raise SessionError(f"no specimen No. {item_id:03d}")
        pixels, _ = isolation.load_working(store, item.id)
        source = "item"
    else:
        assert upload is not None
        try:
            norm = normalise(upload, long_side=long_side)
        except ImageRejected as exc:
            raise SessionError(str(exc)) from exc
        pixels, original, source_format, source = norm.pixels, upload, norm.source_format, "upload"
    working = encode_png(pixels)
    version = max((c.version for c in ps.cards), default=0) + 1
    params = dict(correction.DEFAULT_PARAMS)
    try:
        values: dict[str, Any] | None = correction.check_card(pixels, rect, params)
        status, reason = "ok", None
    except correction.CardRefused as exc:
        values, status, reason = None, "refused", str(exc)
    if values is not None:
        values = {k: v for k, v in values.items() if k != "params"}
    card = SessionCard(
        session_id=ps.id,
        version=version,
        source=source,
        source_item_id=item_id,
        rect={"x": rect.x, "y": rect.y, "w": rect.w, "h": rect.h},
        method=correction.NAME,
        method_version=correction.VERSION,
        params=params,
        status=status,
        refusal_reason=reason,
        values=values,
        working_sha256=hashlib.sha256(working).hexdigest(),
        is_current=False,
    )
    session.add(card)
    ps.cards.append(card)
    session.flush()
    store.write_card(
        ps.id, version, working=working, original=original, source_format=source_format
    )
    if status == "ok":
        for c in ps.cards:
            c.is_current = c is card
    session.commit()
    return card


def ensure_correction(session: Session, store: FileStore, item: Item) -> ItemCorrection | None:
    """The item's corrected working image for its session's current card, made if needed.
    None when the photograph has no accepted card (measured as photographed)."""
    card = item.current_card
    if card is None:
        return None
    found = item.correction_for(card.id)
    if found is not None and store.corrected_path(item.id, card.id).exists():
        return found
    pixels, _ = isolation.load_working(store, item.id)
    fixed, clipped = correction.apply(pixels, card.gains)
    data = encode_png(fixed)
    store.write_corrected(item.id, card.id, data)
    digest = hashlib.sha256(data).hexdigest()
    if found is not None:  # the file had gone; same pixels again
        found.sha256, found.clipped_share = digest, clipped
        session.commit()
        return found
    corr = ItemCorrection(item_id=item.id, card_id=card.id, sha256=digest, clipped_share=clipped)
    session.add(corr)
    item.corrections.append(corr)
    session.commit()
    return corr


def load_corrected(store: FileStore, corr: ItemCorrection) -> tuple[NDArray[np.uint8], str]:
    data = store.corrected_path(corr.item_id, corr.card_id).read_bytes()
    pixels = np.asarray(Image.open(io.BytesIO(data)).convert("RGB"), dtype=np.uint8)
    return pixels, hashlib.sha256(data).hexdigest()


def basis(corr: ItemCorrection | None) -> dict[str, Any]:
    """How a result's image was prepared, for labels: corrected (which session and card) or
    as photographed."""
    if corr is None:
        return {"kind": "as_photographed", "label": "as photographed"}
    card = corr.card
    ps = card.photo_session
    where = (
        f"No. {card.source_item_id:03d}"
        if card.source == "item" and card.source_item_id is not None
        else "card photo"
    )
    return {
        "kind": "corrected",
        "label": f"colour-corrected (session {ps.name}, card v{card.version}, {where})",
        "session_id": ps.id,
        "session_name": ps.name,
        "card_id": card.id,
        "card_version": card.version,
        "correction_id": corr.id,
        "gains": card.gains,
        "clipped_share": corr.clipped_share,
    }


MIXED_NOTE = (
    "Mixed bases: {c} of {n} photographs are colour-corrected with a grey card and {p} are "
    "measured as photographed. Colour differences between the two groups include the light "
    "they were taken in."
)


def basis_mix(session: Session, inputs: list[Mapping[str, Any]]) -> dict[str, Any]:
    """Which of a snapshot's specimens were measured on corrected images, from the colour
    result each one used. A collection that mixes the two says so."""
    corrected: list[int] = []
    plain: list[int] = []
    for row in inputs:
        r = session.get(AnalysisResult, int(row["colour"]))
        (corrected if r is not None and r.correction_id is not None else plain).append(
            int(row["item"])
        )
    mixed = bool(corrected) and bool(plain)
    n = len(corrected) + len(plain)
    return {
        "corrected": sorted(corrected),
        "as_photographed": sorted(plain),
        "mixed": mixed,
        "note": MIXED_NOTE.format(c=len(corrected), n=n, p=len(plain)) if mixed else None,
    }
