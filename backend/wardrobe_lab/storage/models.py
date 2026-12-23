"""SQLAlchemy models. Measured, recorded and opinion data live in separate
tables (ARCHITECTURE.md, "Data model"); M2 adds items and their records."""

from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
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
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, deferred, mapped_column, relationship

from wardrobe_lab.vocab import ItemType, PrintFamily


def utcnow() -> datetime:
    return datetime.now(UTC)


class Base(DeclarativeBase):
    pass


PHOTO_KINDS = ("front", "back", "detail")


class Item(Base):
    """A specimen: one piece in the wardrobe, photographed one or more times (M14).
    No owner input lives here; the photographs and their files are `Photo` rows."""

    __tablename__ = "items"
    # AUTOINCREMENT: ids, and so catalogue numbers, are never reused after a deletion.
    __table_args__ = {"sqlite_autoincrement": True}  # noqa: RUF012

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    record: Mapped[ItemRecord] = relationship(
        back_populates="item", cascade="all, delete-orphan", uselist=False, lazy="joined"
    )
    photos: Mapped[list[Photo]] = relationship(
        back_populates="item",
        cascade="all, delete-orphan",
        order_by="Photo.id",
        lazy="selectin",
    )
    colour_roles: Mapped[list[ColourRole]] = relationship(
        cascade="all, delete-orphan", order_by="ColourRole.id"
    )

    @property
    def primary_photo(self) -> Photo:
        """The photograph that stands for the item in lists (every item has one)."""
        return next((p for p in self.photos if p.is_primary), self.photos[0])

    def photo(self, photo_id: int | None) -> Photo | None:
        """One of this item's photographs; None means the primary one."""
        if photo_id is None:
            return self.primary_photo
        return next((p for p in self.photos if p.id == photo_id), None)

    @property
    def catalogue_number(self) -> int:
        return self.id


class Photo(Base):
    """One photograph of a specimen and its stored files (M14): front, back or a detail.

    Isolation, correction and every analyzer run per photograph. Files live in
    `items/<item_id>/<folder>`; the first photograph of an item (and every Phase 1
    photograph, migrated with the item's id as its own) uses the item folder itself.
    """

    __tablename__ = "photos"
    __table_args__ = (
        CheckConstraint("kind IN ('front', 'back', 'detail')", name="photo_kind"),
        {"sqlite_autoincrement": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(8), default="front")
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False)
    folder: Mapped[str] = mapped_column(String(64), default="")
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
    # M13: the day the photograph was taken, read from the original's EXIF (date only, never
    # the time or place); `captured_on_checked` once the original has been read.
    captured_on: Mapped[date | None] = mapped_column(Date)
    captured_on_checked: Mapped[bool] = mapped_column(Boolean, default=False)
    # M13: the photo session (same light, same day) the photograph belongs to.
    session_id: Mapped[int | None] = mapped_column(
        ForeignKey("photo_sessions.id", ondelete="SET NULL"), index=True
    )

    item: Mapped[Item] = relationship(back_populates="photos")
    masks: Mapped[list[ItemMask]] = relationship(
        back_populates="photo",
        cascade="all, delete-orphan",
        order_by="ItemMask.version",
        lazy="selectin",
    )
    results: Mapped[list[AnalysisResult]] = relationship(
        back_populates="photo",
        cascade="all, delete-orphan",
        order_by="AnalysisResult.id",
        lazy="selectin",
    )
    photo_session: Mapped[PhotoSession | None] = relationship(
        back_populates="photos", lazy="joined"
    )
    corrections: Mapped[list[ItemCorrection]] = relationship(
        back_populates="photo", cascade="all, delete-orphan", lazy="selectin"
    )

    @property
    def current_card(self) -> SessionCard | None:
        """The accepted grey card of this photograph's session, if there is one."""
        s = self.photo_session
        return None if s is None else s.current_card

    def correction_for(self, card_id: int) -> ItemCorrection | None:
        return next((c for c in self.corrections if c.card_id == card_id), None)

    @property
    def current_mask(self) -> ItemMask | None:
        return next((m for m in self.masks if m.is_current), None)

    def current_result(self, analyzer: str) -> AnalysisResult | None:
        return next((r for r in self.results if r.analyzer == analyzer and r.is_current), None)

    @property
    def label(self) -> str:
        return f"No. {self.item_id:03d} · {self.kind} (photo {self.id})"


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


class ItemMask(Base):
    """One version of a photograph's background isolation (statement kind: measured).

    Every run, automatic or corrected, becomes a new version; failures are
    stored too, with their reason. Exactly one version per photograph is current.
    """

    __tablename__ = "masks"
    __table_args__ = (
        CheckConstraint("status IN ('ok', 'failed')", name="mask_status"),
        CheckConstraint("created_by IN ('auto', 'owner')", name="mask_created_by"),
        UniqueConstraint("photo_id", "version", name="uq_mask_photo_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    method: Mapped[str] = mapped_column(String(64))
    method_version: Mapped[str] = mapped_column(String(16))
    params: Mapped[dict[str, object]] = mapped_column(JSON)
    corrections: Mapped[dict[str, object] | None] = mapped_column(JSON)
    base_version: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(8))
    failure_reason: Mapped[str | None] = mapped_column(String(300))
    quality: Mapped[dict[str, object] | None] = mapped_column(JSON)
    input_sha256: Mapped[str] = mapped_column(String(64))
    duration_ms: Mapped[int] = mapped_column(Integer)
    created_by: Mapped[str] = mapped_column(String(8))
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # When the owner confirmed that this mask holds the garment and nothing else (recorded).
    # Collection results (similarity, findings, outfits) use only confirmed masks.
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    photo: Mapped[Photo] = relationship(back_populates="masks")


class AnalysisResult(Base):
    """One run of one analyzer on one mask version of a photograph (statement kind: measured).

    `values` holds the full output and is loaded only when asked for; `summary` is a
    small extract for lists (e.g. palette hexes and shares). A result is reused only when
    analyzer, version, params and mask version all match.
    """

    __tablename__ = "analysis_results"
    __table_args__ = (CheckConstraint("status IN ('ok', 'failed')", name="result_status"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), index=True)
    mask_id: Mapped[int] = mapped_column(ForeignKey("masks.id", ondelete="CASCADE"), index=True)
    analyzer: Mapped[str] = mapped_column(String(64))
    version: Mapped[str] = mapped_column(String(16))
    params: Mapped[dict[str, object]] = mapped_column(JSON)
    params_hash: Mapped[str] = mapped_column(String(64))
    # Parameters the owner set (e.g. k), carried to re-analysis after a mask change.
    overrides: Mapped[dict[str, object] | None] = mapped_column(JSON)
    input_hash: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(8))
    failure_reason: Mapped[str | None] = mapped_column(String(300))
    values: Mapped[dict[str, object] | None] = deferred(mapped_column(JSON))
    summary: Mapped[dict[str, object] | None] = mapped_column(JSON)
    artefacts: Mapped[list[str]] = mapped_column(JSON, default=list)
    duration_ms: Mapped[int] = mapped_column(Integer)
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    # M13: the colour-corrected image the analyzer ran on; None = as photographed.
    correction_id: Mapped[int | None] = mapped_column(
        ForeignKey("item_corrections.id", ondelete="CASCADE"), index=True
    )

    photo: Mapped[Photo] = relationship(back_populates="results")
    mask: Mapped[ItemMask] = relationship()
    correction: Mapped[ItemCorrection | None] = relationship(lazy="joined")


class PhotoSession(Base):
    """Photographs taken together, in the same light (M13). Recorded: the owner groups
    them, helped by capture dates."""

    __tablename__ = "photo_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    photos: Mapped[list[Photo]] = relationship(back_populates="photo_session", order_by="Photo.id")
    cards: Mapped[list[SessionCard]] = relationship(
        back_populates="photo_session",
        cascade="all, delete-orphan",
        order_by="SessionCard.version",
        lazy="selectin",
    )

    @property
    def current_card(self) -> SessionCard | None:
        return next((c for c in self.cards if c.is_current and c.status == "ok"), None)


class SessionCard(Base):
    """One attempt at the session's grey card: the photograph, the rectangle, the checks and,
    if accepted, the gains (measured, `colour.correction`). Every attempt is a new version;
    refused ones are kept with their reason. At most one version per session is current."""

    __tablename__ = "session_cards"
    __table_args__ = (
        CheckConstraint("status IN ('ok', 'refused')", name="session_card_status"),
        CheckConstraint("source IN ('item', 'upload')", name="session_card_source"),
        UniqueConstraint("session_id", "version", name="uq_session_card_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    session_id: Mapped[int] = mapped_column(
        ForeignKey("photo_sessions.id", ondelete="CASCADE"), index=True
    )
    version: Mapped[int] = mapped_column(Integer)
    # The card photograph: an item's working image, or a separate upload of the card.
    source: Mapped[str] = mapped_column(String(8))
    source_item_id: Mapped[int | None] = mapped_column(ForeignKey("items.id", ondelete="SET NULL"))
    source_photo_id: Mapped[int | None] = mapped_column(
        ForeignKey("photos.id", ondelete="SET NULL")
    )
    rect: Mapped[dict[str, int]] = mapped_column(JSON)
    method: Mapped[str] = mapped_column(String(64))
    method_version: Mapped[str] = mapped_column(String(16))
    params: Mapped[dict[str, object]] = mapped_column(JSON)
    status: Mapped[str] = mapped_column(String(8))
    refusal_reason: Mapped[str | None] = mapped_column(String(400))
    values: Mapped[dict[str, object] | None] = mapped_column(JSON)
    working_sha256: Mapped[str] = mapped_column(String(64))
    is_current: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    photo_session: Mapped[PhotoSession] = relationship(back_populates="cards")

    @property
    def gains(self) -> list[float]:
        assert self.values is not None
        return [float(g) for g in self.values["gains"]]  # type: ignore[attr-defined]


class ItemCorrection(Base):
    """A photograph corrected with a session card: the corrected image's hash and
    the share of pixels the correction clipped. File: corrected_c<card>.png in the photo folder."""

    __tablename__ = "item_corrections"
    __table_args__ = (UniqueConstraint("photo_id", "card_id", name="uq_photo_correction"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    photo_id: Mapped[int] = mapped_column(ForeignKey("photos.id", ondelete="CASCADE"), index=True)
    card_id: Mapped[int] = mapped_column(
        ForeignKey("session_cards.id", ondelete="CASCADE"), index=True
    )
    sha256: Mapped[str] = mapped_column(String(64))
    clipped_share: Mapped[float] = mapped_column(Float)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    photo: Mapped[Photo] = relationship(back_populates="corrections")
    card: Mapped[SessionCard] = relationship(lazy="joined")


class Storyboard(Base):
    """A Content Studio board: an ordered set of scenes for one experiment."""

    __tablename__ = "storyboards"
    __table_args__ = (
        CheckConstraint("format IN ('9:16', '4:5', '1:1')", name="storyboard_format"),
        CheckConstraint("ground IN ('ivory', 'espresso')", name="storyboard_ground"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    experiment_id: Mapped[str] = mapped_column(String(32))
    title: Mapped[str] = mapped_column(String(200))
    format: Mapped[str] = mapped_column(String(8), default="9:16")
    ground: Mapped[str] = mapped_column(String(16), default="ivory")
    # Owner-edited safe-zone margins per format: {"9:16": {"preset": "tiktok", "top": …}}.
    safe_zones: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    # Raised by every saved change to the board or its scenes; exports record it.
    version: Mapped[int] = mapped_column(Integer, default=1)
    # Optional voiceover (an audio media file) placed on the board's timeline.
    voiceover_id: Mapped[int | None] = mapped_column(
        ForeignKey("studio_media.id", ondelete="SET NULL")
    )
    voiceover_offset_ms: Mapped[int] = mapped_column(Integer, default=0)
    voiceover_volume: Mapped[float] = mapped_column(Float, default=1.0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    voiceover: Mapped[StudioMedia | None] = relationship(lazy="joined")
    scenes: Mapped[list[Scene]] = relationship(
        back_populates="storyboard",
        cascade="all, delete-orphan",
        order_by="Scene.position",
        lazy="selectin",
    )


class Scene(Base):
    """One scene of a board. `text` is the owner's words; `bindings` are references to
    stored records and results, pinned to the versions current when they were set."""

    __tablename__ = "scenes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    storyboard_id: Mapped[int] = mapped_column(
        ForeignKey("storyboards.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    template: Mapped[str] = mapped_column(String(32))
    text: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    bindings: Mapped[dict[str, object]] = mapped_column(JSON, default=dict)
    duration_ms: Mapped[int] = mapped_column(Integer, default=4000)
    entrance: Mapped[str] = mapped_column(String(16), default="rise")
    # How this scene arrives from the one before it (ignored on the first scene).
    transition: Mapped[str] = mapped_column(String(16), default="cut")
    # Your clip or photo: the whole scene (template "footage") or a backdrop under a template.
    media_id: Mapped[int | None] = mapped_column(ForeignKey("studio_media.id", ondelete="SET NULL"))
    trim_in_ms: Mapped[int] = mapped_column(Integer, default=0)
    trim_out_ms: Mapped[int | None] = mapped_column(Integer)  # None: to the clip's end
    mute: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    storyboard: Mapped[Storyboard] = relationship(back_populates="scenes")
    media: Mapped[StudioMedia | None] = relationship(lazy="joined")


class StudioMedia(Base):
    """Your own clip, photo or voiceover for the Studio. The original is kept, never served;
    what is served is a stripped copy (proxy video, photo, audio, poster) with no metadata."""

    __tablename__ = "studio_media"
    __table_args__ = (
        CheckConstraint("kind IN ('video', 'photo', 'audio')", name="studio_media_kind"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    sha256: Mapped[str] = mapped_column(String(64), unique=True)
    kind: Mapped[str] = mapped_column(String(8))
    original_filename: Mapped[str] = mapped_column(String(255))
    original_ext: Mapped[str] = mapped_column(String(16))
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    width: Mapped[int | None] = mapped_column(Integer)
    height: Mapped[int | None] = mapped_column(Integer)
    has_audio: Mapped[bool] = mapped_column(Boolean, default=False)
    # The upload carried location data (GPS EXIF, QuickTime location atoms); never copied.
    had_location: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StudioExport(Base):
    """A video render of a storyboard (or one scene): frames from the browser, encoded locally
    by ffmpeg into data/studio/exports/<id>/ with the sources manifest."""

    __tablename__ = "studio_exports"
    __table_args__ = (
        CheckConstraint("scope IN ('board', 'scene')", name="studio_export_scope"),
        CheckConstraint(
            "status IN ('receiving', 'encoding', 'done', 'failed')", name="studio_export_status"
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    storyboard_id: Mapped[int] = mapped_column(
        ForeignKey("storyboards.id", ondelete="CASCADE"), index=True
    )
    storyboard_version: Mapped[int] = mapped_column(Integer)
    kind: Mapped[str] = mapped_column(String(8), default="mp4")
    scope: Mapped[str] = mapped_column(String(8))
    scene_id: Mapped[int | None] = mapped_column(Integer)
    format: Mapped[str] = mapped_column(String(8))
    # The plan the browser renders against: scenes, frame counts, layers, transitions, media.
    settings: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    manifest: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(12), default="receiving")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    error: Mapped[str | None] = mapped_column(Text)
    files: Mapped[list[str]] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CollectionSnapshot(Base):
    """A collection-level measurement over a fixed set of item results (statement kind:
    measured). `inputs` lists, per specimen, the result ids it was computed from; the
    fingerprint (method versions, weights, inputs) makes the snapshot reusable."""

    __tablename__ = "collection_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    kind: Mapped[str] = mapped_column(String(32))
    method: Mapped[str] = mapped_column(String(64))
    method_version: Mapped[str] = mapped_column(String(16))
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    params: Mapped[dict[str, object]] = mapped_column(JSON)
    inputs: Mapped[list[dict[str, int]]] = mapped_column(JSON)
    values: Mapped[dict[str, object]] = deferred(mapped_column(JSON))
    duration_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class StylingRuleSet(Base):
    """One saved version of the styling rules (YAML). Exactly one is active."""

    __tablename__ = "styling_rule_sets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version: Mapped[int] = mapped_column(Integer, unique=True)
    yaml: Mapped[str] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64))
    is_active: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OutfitRun(Base):
    """One run of the outfit engine (statement kind: opinion) over a fixed set of inputs:
    a rule set, and per piece its records and result ids. Reused while they match."""

    __tablename__ = "outfit_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    rule_set_id: Mapped[int] = mapped_column(
        ForeignKey("styling_rule_sets.id", ondelete="CASCADE"), index=True
    )
    engine_version: Mapped[str] = mapped_column(String(16))
    fingerprint: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    inputs: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    stats: Mapped[dict[str, object]] = mapped_column(JSON)
    excluded: Mapped[list[dict[str, object]]] = mapped_column(JSON)
    duration_ms: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    rule_set: Mapped[StylingRuleSet] = relationship()
    recommendations: Mapped[list[OutfitRecommendation]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
        order_by="OutfitRecommendation.rank",
        lazy="selectin",
    )


class OutfitRecommendation(Base):
    """One recommended outfit (statement kind: opinion), with the trace that produced it."""

    __tablename__ = "outfit_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("outfit_runs.id", ondelete="CASCADE"))
    rank: Mapped[int] = mapped_column(Integer)
    item_ids: Mapped[list[int]] = mapped_column(JSON)
    score: Mapped[float] = mapped_column(Float)
    trace: Mapped[dict[str, object]] = mapped_column(JSON)

    run: Mapped[OutfitRun] = relationship(back_populates="recommendations")


class ColourRole(Base):
    """The owner's correction of one measured colour of a piece: base or accent (statement
    kind: recorded). Matched to the piece's palette by HEX; a correction whose colour is no
    longer measured (after re-measuring) is kept but no longer applies."""

    __tablename__ = "colour_roles"
    __table_args__ = (
        UniqueConstraint("item_id", "hex", name="uq_colour_role_item_hex"),
        CheckConstraint("role IN ('base', 'accent')", name="colour_role_role"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    item_id: Mapped[int] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    hex: Mapped[str] = mapped_column(String(7))
    role: Mapped[str] = mapped_column(String(6))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class OutfitFeedback(Base):
    """The owner's verdict on a set of pieces (statement kind: recorded). Kept as history;
    the latest entry counts. It never changes a measurement or a score."""

    __tablename__ = "outfit_feedback"
    __table_args__ = (
        CheckConstraint("verdict IN ('worn', 'rejected', 'cleared')", name="feedback_verdict"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    items_key: Mapped[str] = mapped_column(String(200), index=True)  # sorted ids, "3,7,12"
    recommendation_id: Mapped[int | None] = mapped_column(
        ForeignKey("outfit_recommendations.id", ondelete="SET NULL")
    )
    verdict: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
