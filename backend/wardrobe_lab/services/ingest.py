"""Ingest an uploaded photograph: hash, deduplicate, normalise, store."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from wardrobe_lab.analysis.normalise import (
    ImageRejected,
    encode_png,
    encode_thumbnail,
    normalise,
)
from wardrobe_lab.services.sessions import capture_date
from wardrobe_lab.storage.files import FileStore, new_photo_folder
from wardrobe_lab.storage.models import PHOTO_KINDS, Item, ItemRecord, Photo


@dataclass(frozen=True)
class Created:
    item: Item
    photo: Photo


@dataclass(frozen=True)
class Duplicate:
    filename: str
    existing: Item


@dataclass(frozen=True)
class Rejected:
    filename: str
    reason: str


IngestOutcome = Created | Duplicate | Rejected


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_filename(name: str | None) -> str:
    """Keep only the final path component of a client-supplied name."""
    base = (name or "upload").replace("\\", "/").rsplit("/", 1)[-1].strip()
    return base[:255] or "upload"


def ingest(
    session: Session,
    store: FileStore,
    filename: str | None,
    data: bytes,
    *,
    long_side: int,
    add_to: Item | None = None,
    kind: str = "front",
) -> IngestOutcome:
    """Store an uploaded photograph: as a new specimen, or (M14) as another photograph of
    `add_to` (a back or a detail). A file already in the collection, as any photograph of
    any specimen, is a duplicate."""
    name = safe_filename(filename)
    if not data:
        return Rejected(name, "file is empty")
    if kind not in PHOTO_KINDS:
        return Rejected(name, f"unknown photograph kind {kind!r}")
    digest = sha256_hex(data)
    existing = session.scalar(select(Photo).where(Photo.sha256 == digest))
    if existing is not None:
        return Duplicate(name, existing.item)

    try:
        norm = normalise(data, long_side=long_side)
    except ImageRejected as exc:
        return Rejected(name, str(exc))

    photo = Photo(
        kind=kind,
        is_primary=add_to is None,
        folder="",
        sha256=digest,
        original_filename=name,
        source_format=norm.source_format,
        byte_size=len(data),
        source_width=norm.source_width,
        source_height=norm.source_height,
        working_width=norm.width,
        working_height=norm.height,
        scale_factor=norm.scale_factor,
        exif_orientation=norm.exif_orientation,
        had_icc_profile=norm.had_icc_profile,
        had_alpha=norm.had_alpha,
        low_resolution=norm.low_resolution,
        normalise_version=norm.version,
        captured_on=capture_date(data),
        captured_on_checked=True,
    )
    if add_to is None:
        item = Item(record=ItemRecord(), photos=[photo])
        session.add(item)
    else:
        item = add_to
        item.photos.append(photo)
    written = False
    try:
        session.flush()  # assigns the ids
        if add_to is not None:
            photo.folder = new_photo_folder(photo.id)
            session.flush()
        written = True
        store.write_photo(
            photo,
            original=data,
            source_format=norm.source_format,
            working=encode_png(norm.pixels),
            thumb=encode_thumbnail(norm.pixels),
        )
        session.commit()
    except IntegrityError:
        # The same file arrived concurrently; the other upload won.
        session.rollback()
        winner = session.scalar(select(Photo).where(Photo.sha256 == digest))
        assert winner is not None
        return Duplicate(name, winner.item)
    except BaseException:
        session.rollback()
        if written:
            if add_to is None:
                store.delete_item(item.id)
            else:
                store.delete_photo(photo, [])
        raise
    return Created(item, photo)
