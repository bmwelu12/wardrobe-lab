"""API models for items. Recorded fields are grouped under `record` and the
statement kind is stated explicitly, so clients cannot mistake them for
measurements."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from wardrobe_lab.statements import StatementKind
from wardrobe_lab.vocab import ItemType, PrintFamily


class RecordOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    kind: Literal[StatementKind.RECORDED] = StatementKind.RECORDED
    name: str | None
    type: ItemType | None
    category: str | None
    print_family: PrintFamily | None
    brand: str | None
    acquired_on: date | None
    price: Decimal | None
    times_worn: int | None
    notes: str | None
    updated_at: datetime


class ItemFiles(BaseModel):
    working: str
    thumb: str


class ItemProvenance(BaseModel):
    """How the working image was produced. Facts about the file, not measurements."""

    sha256: str
    original_filename: str
    source_format: str
    byte_size: int
    source_width: int
    source_height: int
    working_width: int
    working_height: int
    scale_factor: float
    exif_orientation: int
    had_icc_profile: bool
    had_alpha: bool
    low_resolution: bool
    normalise_version: str


class RectModel(BaseModel):
    x: Annotated[int, Field(ge=0)]
    y: Annotated[int, Field(ge=0)]
    width: Annotated[int, Field(ge=1)]
    height: Annotated[int, Field(ge=1)]


class MaskQuality(BaseModel):
    coverage: float
    touches_edge: bool
    edge_contact: float
    regions_before_cleanup: int
    discarded_share: float
    missed_share: float
    backdrop_plain: bool
    backdrop_spread_de: float
    item_backdrop_de: float | None
    low_contrast: bool
    rect_source: Literal["auto", "fallback", "owner", "previous"]
    rect: RectModel
    warnings: list[str]


class MaskFiles(BaseModel):
    mask: str
    cutout: str
    cutout_thumb: str


class MaskOut(BaseModel):
    """One isolation run. A computed result: statement kind `measured`."""

    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    version: int
    status: Literal["ok", "failed"]
    failure_reason: str | None
    method: str
    method_version: str
    params: dict[str, object]
    created_by: Literal["auto", "owner"]
    base_version: int | None
    is_current: bool
    quality: MaskQuality | None
    duration_ms: int
    created_at: datetime
    files: MaskFiles | None


class MaskDetail(MaskOut):
    corrections: dict[str, object] | None
    #: Mask boundary as polygons in working-image pixels (outer edges and holes).
    outline: list[list[tuple[int, int]]]


class Isolation(BaseModel):
    state: Literal["pending", "ok", "failed"]
    current: MaskOut | None


class ItemOut(BaseModel):
    id: int
    catalogue_number: int
    created_at: datetime
    record: RecordOut
    provenance: ItemProvenance
    files: ItemFiles
    isolation: Isolation


class StrokeIn(BaseModel):
    mode: Literal["item", "background"]
    width: Annotated[int, Field(ge=1, le=400)]
    points: Annotated[list[tuple[float, float]], Field(min_length=1, max_length=5000)]


class MaskCorrection(BaseModel):
    """Owner corrections, in working-image pixels. Creates a new mask version."""

    model_config = ConfigDict(extra="forbid")

    base_version: int | None = None
    rect: RectModel | None = None
    strokes: Annotated[list[StrokeIn], Field(max_length=300)] = []

    @field_validator("strokes")
    @classmethod
    def _some(cls, v: list[StrokeIn]) -> list[StrokeIn]:
        return v


class CurrentMask(BaseModel):
    version: int


class PendingResult(BaseModel):
    queued: int


def _blank_to_none(value: object) -> object:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


ShortText = Annotated[str, Field(max_length=200)]


class RecordUpdate(BaseModel):
    """Partial update of the owner's record. Only fields sent are changed;
    sending null or an empty string clears a field."""

    model_config = ConfigDict(extra="forbid")

    name: ShortText | None = None
    type: ItemType | None = None
    category: Annotated[str, Field(max_length=80)] | None = None
    print_family: PrintFamily | None = None
    brand: Annotated[str, Field(max_length=120)] | None = None
    acquired_on: date | None = None
    price: Annotated[Decimal, Field(ge=0, max_digits=10, decimal_places=2)] | None = None
    times_worn: Annotated[int, Field(ge=0, le=100_000)] | None = None
    notes: Annotated[str, Field(max_length=5000)] | None = None

    @field_validator("name", "category", "brand", "notes", "type", "print_family", mode="before")
    @classmethod
    def _strip(cls, value: object) -> object:
        return _blank_to_none(value)

    @field_validator("category")
    @classmethod
    def _lower(cls, value: str | None) -> str | None:
        return value.lower() if value else value

    @field_validator("acquired_on")
    @classmethod
    def _not_future(cls, value: date | None) -> date | None:
        if value and value > date.today():
            raise ValueError("acquisition date is in the future")
        return value


class DuplicateOut(BaseModel):
    filename: str
    existing_id: int
    catalogue_number: int


class RejectedOut(BaseModel):
    filename: str
    reason: str


class UploadResult(BaseModel):
    created: list[ItemOut]
    duplicates: list[DuplicateOut]
    rejected: list[RejectedOut]


class Vocabulary(BaseModel):
    types: list[ItemType]
    print_families: list[PrintFamily]
    category_suggestions: dict[ItemType, list[str]]
