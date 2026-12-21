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
from wardrobe_lab.storage.files import FileStore
from wardrobe_lab.storage.models import Item, ItemRecord


@dataclass(frozen=True)
class Created:
    item: Item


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
    session: Session, store: FileStore, filename: str | None, data: bytes, *, long_side: int
) -> IngestOutcome:
    name = safe_filename(filename)
    if not data:
        return Rejected(name, "file is empty")
    digest = sha256_hex(data)
    existing = session.scalar(select(Item).where(Item.sha256 == digest))
    if existing is not None:
        return Duplicate(name, existing)

    try:
        norm = normalise(data, long_side=long_side)
    except ImageRejected as exc:
        return Rejected(name, str(exc))

    item = Item(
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
        record=ItemRecord(),
    )
    session.add(item)
    try:
        session.flush()  # assigns the id
        store.write_item(
            item.id,
            original=data,
            source_format=norm.source_format,
            working=encode_png(norm.pixels),
            thumb=encode_thumbnail(norm.pixels),
        )
        session.commit()
    except IntegrityError:
        # The same file arrived concurrently; the other upload won.
        session.rollback()
        winner = session.scalar(select(Item).where(Item.sha256 == digest))
        assert winner is not None
        return Duplicate(name, winner)
    except BaseException:
        session.rollback()
        if item.id is not None:
            store.delete_item(item.id)
        raise
    return Created(item)
