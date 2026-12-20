"""SQLAlchemy models. Measured, recorded and opinion data live in separate
tables (ARCHITECTURE.md, "Data model"); M2 adds items and their records."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from wardrobe_lab.vocab import ItemType, PrintFamily


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


class Item(Base):
    """A photographed specimen and its stored files. No owner input lives here."""

    __tablename__ = "items"
    # AUTOINCREMENT: ids, and so catalogue numbers, are never reused after a deletion.
    __table_args__ = {"sqlite_autoincrement": True}  # noqa: RUF012

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    sha256: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    original_filename: Mapped[str] = mapped_column(String(255))
    source_format: Mapped[str] = mapped_column(String(16))
    byte_size: Mapped[int] = mapped_column(Integer)
    source_width: Mapped[int] = mapped_column(Integer)
    source_height: Mapped[int] = mapped_column(Integer)
    working_width: Mapped[int] = mapped_column(Integer)
    working_height: Mapped[int] = mapped_column(Integer)
    scale_factor: Mapped[float] = mapped_column(Float)
    exif_orientation: Mapped[int] = mapped_column(Integer)
    had_icc_profile: Mapped[bool]
    had_alpha: Mapped[bool]
    low_resolution: Mapped[bool]
    normalise_version: Mapped[str] = mapped_column(String(16))

    record: Mapped[ItemRecord] = relationship(
        back_populates="item", cascade="all, delete-orphan", uselist=False, lazy="joined"
    )

    @property
    def catalogue_number(self) -> int:
        return self.id


class ItemRecord(Base):
    """What the owner says about a specimen (statement kind: recorded)."""

    __tablename__ = "item_records"
    __table_args__ = (
        CheckConstraint("price IS NULL OR price >= 0", name="price_non_negative"),
        CheckConstraint("times_worn IS NULL OR times_worn >= 0", name="times_worn_non_negative"),
    )

    item_id: Mapped[int] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), primary_key=True
    )
    name: Mapped[str | None] = mapped_column(String(200))
    type: Mapped[ItemType | None] = mapped_column(
        Enum(ItemType, native_enum=False, length=16, values_callable=lambda e: [m.value for m in e])
    )
    category: Mapped[str | None] = mapped_column(String(80))
    print_family: Mapped[PrintFamily | None] = mapped_column(
        Enum(
            PrintFamily,
            native_enum=False,
            length=16,
            values_callable=lambda e: [m.value for m in e],
        )
    )
    brand: Mapped[str | None] = mapped_column(String(120))
    acquired_on: Mapped[date | None] = mapped_column(Date)
    price: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    times_worn: Mapped[int | None] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    item: Mapped[Item] = relationship(back_populates="record")
