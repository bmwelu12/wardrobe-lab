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


class PaletteEntry(BaseModel):
    hex: str
    share: float
    name: str


class ColourSummary(BaseModel):
    """Where an item's colour analysis stands. `waiting`: no usable mask yet;
    `pending`: queued or running for the current mask."""

    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    state: Literal["waiting", "pending", "ok", "failed"]
    result_id: int | None = None
    k: int | None = None
    palette: list[PaletteEntry] | None = None
    failure_reason: str | None = None


class ItemAnalysis(BaseModel):
    colour: ColourSummary


class ItemOut(BaseModel):
    id: int
    catalogue_number: int
    created_at: datetime
    record: RecordOut
    provenance: ItemProvenance
    files: ItemFiles
    isolation: Isolation
    analysis: ItemAnalysis


class ColourCluster(BaseModel):
    role: Literal["ground", "print"]
    hex: str
    srgb: list[int]
    lab: list[float]
    out_of_gamut: bool
    share: float
    pixel_count: int
    spread_delta_e00: float
    name: str
    name_hex: str
    name_delta_e00: float


class ColourMerge(BaseModel):
    colours: list[str]
    reason: Literal["close", "no_gap"]
    delta_e00: float
    gap_ratio: float | None = None


class ColourHistogram(BaseModel):
    bins: int
    ranges: dict[str, list[float]]
    nonzero: list[tuple[int, float]]


class ColourSamples(BaseModel):
    columns: list[str]
    rows: list[list[float]]


class ColourValues(BaseModel):
    n_pixels: int
    k: int
    k_fitted: int
    k_method: Literal["silhouette", "owner", "uniform"]
    silhouette: dict[str, float]
    merges: list[ColourMerge]
    clusters: list[ColourCluster]
    ground_index: int
    histogram: ColourHistogram
    samples: ColourSamples


class ResultProvenance(BaseModel):
    analyzer: str
    version: str
    params: dict[str, object]
    params_hash: str
    overrides: dict[str, object] | None
    input_hash: str
    mask_version: int
    duration_ms: int
    created_at: datetime


class ColourFiles(BaseModel):
    labels: str


class ColourResult(BaseModel):
    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    id: int
    status: Literal["ok", "failed"]
    failure_reason: str | None
    is_current: bool
    provenance: ResultProvenance
    values: ColourValues | None
    files: ColourFiles | None


class ColourRun(BaseModel):
    """Re-run colour analysis. `k` set: use that many clusters (the owner's choice);
    `k` null: choose k automatically again."""

    model_config = ConfigDict(extra="forbid")
    k: Annotated[int | None, Field(ge=1, le=12)] = None


class MethodOut(BaseModel):
    name: str
    version: str
    stage: Literal["preparation", "isolation", "measurement"]
    summary: str
    params: dict[str, object]
    limitations: list[str]
    runs: int
    last_run: datetime | None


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


# --- Content Studio -------------------------------------------------------------------

Format = Literal["9:16", "4:5", "1:1"]
Ground = Literal["ivory", "espresso"]


class TemplateOut(BaseModel):
    name: str
    label: str
    needs_item: bool
    needs_colour: bool
    animated: bool
    default_text: dict[str, str]


class TokenValue(BaseModel):
    value: str
    kind: Literal["measured", "recorded"]
    source: str


class SceneIssue(BaseModel):
    level: Literal["block", "warn"]
    message: str


class SceneSource(BaseModel):
    kind: str
    label: str
    analyzer: str | None = None
    version: str | None = None
    result_id: int | None = None
    mask_version: int | None = None
    params_hash: str | None = None
    input_hash: str | None = None
    created_at: str | None = None


class SceneExperiment(BaseModel):
    id: str
    number: str
    title: str
    question: str


class SceneCounts(BaseModel):
    specimens: int
    colour_measured: int


class SceneItem(BaseModel):
    id: int
    catalogue_number: int
    name: str | None
    category: str | None
    type: str | None
    print_family: str | None


class SceneMask(BaseModel):
    version: int
    coverage: float
    warnings: int
    cutout: str
    working: str
    width: int
    height: int


class SceneCluster(BaseModel):
    hex: str
    share: float
    name: str
    lab: list[float]


class SceneColour(BaseModel):
    result_id: int
    version: str
    k: int
    n_pixels: int
    clusters: list[SceneCluster]
    samples: list[list[int]]


class SceneData(BaseModel):
    experiment: SceneExperiment | None = None
    counts: SceneCounts | None = None
    item: SceneItem | None = None
    mask: SceneMask | None = None
    colour: SceneColour | None = None


class SceneOut(BaseModel):
    id: int
    position: int
    template: str
    text: dict[str, str]
    bindings: dict[str, object]
    duration_ms: int
    entrance: str
    status: Literal["ok", "stale", "missing", "broken"]
    issues: list[SceneIssue]
    data: SceneData
    tokens: dict[str, TokenValue]
    sources: list[SceneSource]


class SafeZone(BaseModel):
    model_config = ConfigDict(extra="forbid")
    preset: Annotated[str, Field(max_length=32)]
    top: Annotated[int, Field(ge=0, le=900)]
    right: Annotated[int, Field(ge=0, le=500)]
    bottom: Annotated[int, Field(ge=0, le=900)]
    left: Annotated[int, Field(ge=0, le=500)]


class StoryboardOut(BaseModel):
    id: int
    experiment_id: str
    title: str
    format: Format
    ground: Ground
    safe_zones: dict[Format, SafeZone]
    created_at: datetime
    updated_at: datetime
    scenes: list[SceneOut]


class StoryboardCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str, Field(min_length=1, max_length=200)]
    experiment_id: Literal["e001"] = "e001"


class StoryboardUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: Annotated[str | None, Field(min_length=1, max_length=200)] = None
    format: Format | None = None
    ground: Ground | None = None
    safe_zones: dict[Format, SafeZone] | None = None


class SceneCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: str
    item_id: int | None = None


class SceneUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: dict[str, Annotated[str, Field(max_length=600)]] | None = None
    entrance: Literal["none", "fade", "rise", "draw", "type"] | None = None
    duration_ms: Annotated[int | None, Field(ge=500, le=15000)] = None


class SceneOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scene_ids: list[int]
