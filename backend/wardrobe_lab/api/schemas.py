"""API models for items. Recorded fields are grouped under `record` and the
statement kind is stated explicitly, so clients cannot mistake them for
measurements."""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal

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
    """Checks on a mask. Automatic runs (segmentation.grabcut) fill every field; a mask
    the owner drew (segmentation.interactive) has coverage and pixel counts only: the
    backdrop checks do not apply to it."""

    coverage: float
    touches_edge: bool | None = None
    edge_contact: float | None = None
    regions_before_cleanup: int | None = None
    discarded_share: float | None = None
    missed_share: float | None = None
    backdrop_plain: bool | None = None
    backdrop_spread_de: float | None = None
    item_backdrop_de: float | None = None
    low_contrast: bool | None = None
    rect_source: Literal["auto", "fallback", "owner", "previous"] | None = None
    rect: RectModel | None = None
    pixels: int | None = None
    assisted_runs: int | None = None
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
    # When the owner confirmed this mask holds the garment and nothing else (recorded).
    confirmed_at: datetime | None
    files: MaskFiles | None


class MaskDetail(MaskOut):
    corrections: dict[str, object] | None
    #: Mask boundary as polygons in working-image pixels (outer edges and holes).
    outline: list[list[tuple[int, int]]]


ReviewState = Literal[
    "awaiting_isolation",
    "needs_review",
    "manually_corrected",
    "confirmed",
    "reanalysis_required",
    "analysis_complete",
]


class Isolation(BaseModel):
    """`state`: whether the current mask run worked. `review`: where the garment isolation
    stands for measurement (services/isolation.review_state); only a confirmed mask is
    measured, and only a measured confirmed mask counts in collection results."""

    state: Literal["pending", "ok", "failed"]
    review: ReviewState
    review_note: str
    current: MaskOut | None


class PaletteEntry(BaseModel):
    hex: str
    share: float
    name: str


class ColourSummary(BaseModel):
    """Where an item's colour analysis stands. `waiting`: no usable, confirmed mask yet;
    `pending`: queued or running for the current mask."""

    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    state: Literal["waiting", "pending", "ok", "failed"]
    result_id: int | None = None
    k: int | None = None
    palette: list[PaletteEntry] | None = None
    failure_reason: str | None = None


class PrintSummary(BaseModel):
    """Where an item's print analysis (print.structure + texture.glcm_fft) stands, with
    the headline numbers. `waiting`: colour not measured yet."""

    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    state: Literal["waiting", "pending", "ok", "failed"]
    structure_id: int | None = None
    texture_id: int | None = None
    edge_density: float | None = None
    motif_count: int | None = None
    motif_density: float | None = None
    motif_area_median: float | None = None
    contrast_rms: float | None = None
    michelson: float | None = None
    entropy_bits: float | None = None
    glcm_contrast: float | None = None
    glcm_homogeneity: float | None = None
    high_freq_rms: float | None = None
    high_freq_share: float | None = None
    period_px: float | None = None
    failure_reason: str | None = None


class ItemAnalysis(BaseModel):
    colour: ColourSummary
    print: PrintSummary


class ItemSession(BaseModel):
    """The photo session the photograph is in (recorded by the owner) and whether its grey
    card has been accepted."""

    id: int
    name: str
    corrected: bool


class PhotoOut(BaseModel):
    """One photograph of a specimen (M14): its own isolation, correction and measurements."""

    id: int
    kind: Literal["front", "back", "detail"]
    is_primary: bool
    created_at: datetime
    # The day the photograph was taken, read from the original's EXIF; never the time.
    captured_on: date | None = None
    session: ItemSession | None = None
    provenance: ItemProvenance
    files: ItemFiles
    isolation: Isolation
    analysis: ItemAnalysis


class ItemReview(BaseModel):
    """The garment review of a specimen across its photographs: the state of the photograph
    that most needs the owner (order: REVIEW_ORDER in api/items.py), and how many of its
    photographs still need review or confirmation."""

    state: ReviewState
    photo_id: int
    photos_to_review: int


class ItemAggregate(BaseModel):
    """features v2 of a specimen (services/views.py, services/similarity.specimen_of): which
    photographs each part came from and the pooled palette. `waiting` gives the reason."""

    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    rule: str
    state: Literal["ok", "waiting"]
    reason: str | None = None
    colour_photo_ids: list[int]
    print_photo_id: int
    palette: list[PaletteEntry] = []


class ItemOut(BaseModel):
    """A specimen. The top-level photograph fields (captured_on to analysis) describe its
    primary photograph; `photos` lists every photograph, the primary one first."""

    id: int
    catalogue_number: int
    created_at: datetime
    primary_photo_id: int
    captured_on: date | None = None
    session: ItemSession | None = None
    record: RecordOut
    provenance: ItemProvenance
    files: ItemFiles
    isolation: Isolation
    analysis: ItemAnalysis
    photos: list[PhotoOut]
    review: ItemReview
    aggregate: ItemAggregate


class PhotoUpdate(BaseModel):
    kind: Literal["front", "back", "detail"] | None = None
    # Make this the item's primary photograph (the one that stands for it in lists).
    is_primary: Literal[True] | None = None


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


class Basis(BaseModel):
    """How the image a result was measured on was prepared (a fact about the file)."""

    kind: Literal["corrected", "as_photographed"]
    label: str
    session_id: int | None = None
    session_name: str | None = None
    card_id: int | None = None
    card_version: int | None = None
    correction_id: int | None = None
    gains: list[float] | None = None
    clipped_share: float | None = None


class ResultProvenance(BaseModel):
    analyzer: str
    version: str
    params: dict[str, object]
    params_hash: str
    overrides: dict[str, object] | None
    input_hash: str
    mask_version: int
    basis: Basis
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
    stage: Literal["preparation", "isolation", "measurement", "collection", "experiment", "styling"]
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


class MaskEdit(BaseModel):
    """The owner's isolation edit (segmentation.interactive), in working-image pixels.

    `ops` are applied in order to `base_version` (None: an empty mask). Each is one of
    {"op": "box", x, y, width, height}, {"op": "click", mode: include|exclude, x, y},
    {"op": "brush", mode: add|erase, width, points: [[x, y], ...]} or {"op": "reset"}.
    """

    model_config = ConfigDict(extra="forbid")

    base_version: int | None = None
    ops: Annotated[list[dict[str, Any]], Field(min_length=1, max_length=2000)]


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
Transition = Literal["cut", "dissolve", "wipe"]


class TemplateOut(BaseModel):
    name: str
    label: str
    needs_item: bool
    needs_colour: bool
    needs_print: bool
    min_items: int
    max_items: int
    needs_finding: bool
    needs_outfit: bool
    needs_media: bool
    animated: bool
    default_text: dict[str, str]


class TokenValue(BaseModel):
    value: str
    kind: Literal["measured", "recorded", "opinion"]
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


class ScenePatch(BaseModel):
    x: int
    y: int
    side: int


class ScenePrint(BaseModel):
    result_id: int
    version: str
    edges: str
    print_layer: str
    print_share: float
    motif_count: int
    motif_density: float
    motif_area_median: float | None
    motif_diameter: float | None
    edge_density: float
    contrast_rms: float
    michelson: float
    ground_darkest_delta_e: float | None
    motifs: list[list[float]]


class SceneTexture(BaseModel):
    result_id: int
    version: str
    entropy_bits: float
    glcm_contrast: float
    glcm_homogeneity: float
    high_freq_rms: float | None = None
    high_freq_share: float | None
    period_px: float | None
    peak_prominence: float | None
    patch: ScenePatch | None
    spectrum: str | None


class CompareSwatch(BaseModel):
    hex: str | None
    share: float
    lab: list[float]


class CompareCrop(BaseModel):
    x: float
    y: float
    width: float
    height: float


class CompareItem(BaseModel):
    crop: CompareCrop
    id: int
    catalogue_number: int
    name: str | None
    cutout: str
    width: int
    height: int
    palette: list[CompareSwatch]


class CompareFlow(BaseModel):
    a: int
    b: int
    mass: float


class CompareShared(BaseModel):
    a: int
    b: int
    mass: float
    delta_e00: float
    hex_a: str | None
    hex_b: str | None


class ComparePair(BaseModel):
    a: int
    b: int
    similarity: float
    palette_distance: float
    texture_distance: float
    rank: int
    near_duplicate: bool
    flows: list[CompareFlow]
    shared: list[CompareShared]


class SceneCompare(BaseModel):
    snapshot_id: int
    version: str
    n: int
    weights: dict[str, float]
    threshold: float
    threshold_rule: str = ""
    shared_delta_e00: float
    items: list[CompareItem]
    pairs: list[ComparePair]


class MediaUrls(BaseModel):
    poster: str
    proxy: str | None = None
    photo: str | None = None
    audio: str | None = None


class SceneMedia(BaseModel):
    id: int
    kind: Literal["video", "photo", "audio"]
    width: int | None
    height: int | None
    duration_ms: int | None
    has_audio: bool
    urls: MediaUrls


class ScenePhotoShown(BaseModel):
    """Which photograph of the specimen the scene shows; only for a specimen with several."""

    id: int
    kind: Literal["front", "back", "detail"]
    primary: bool


class SceneData(BaseModel):
    media: SceneMedia | None = None
    photo: ScenePhotoShown | None = None
    experiment: SceneExperiment | None = None
    counts: SceneCounts | None = None
    item: SceneItem | None = None
    mask: SceneMask | None = None
    colour: SceneColour | None = None
    print: ScenePrint | None = None
    texture: SceneTexture | None = None
    compare: SceneCompare | None = None
    insight: SceneInsight | None = None
    outfit: SceneOutfit | None = None


class SceneOut(BaseModel):
    id: int
    position: int
    template: str
    text: dict[str, str]
    bindings: dict[str, object]
    duration_ms: int
    entrance: str
    transition: Transition
    media_id: int | None
    trim_in_ms: int
    trim_out_ms: int | None
    mute: bool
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


class TimelineScene(BaseModel):
    scene_id: int
    start_frame: int
    frames: int
    transition_frames: int


class Timeline(BaseModel):
    fps: int
    total_frames: int
    total_ms: int
    range_s: list[int]
    length_note: str | None
    scenes: list[TimelineScene]


class Voiceover(BaseModel):
    media: SceneMedia
    offset_ms: int
    volume: float


class StoryboardOut(BaseModel):
    id: int
    experiment_id: str
    title: str
    format: Format
    ground: Ground
    safe_zones: dict[Format, SafeZone]
    version: int
    voiceover: Voiceover | None
    timeline: Timeline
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
    voiceover_id: int | None = None  # send null to remove the voiceover
    voiceover_offset_ms: Annotated[int | None, Field(ge=0, le=600_000)] = None
    voiceover_volume: Annotated[float | None, Field(ge=0, le=2)] = None


class SceneCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    template: str
    item_id: int | None = None
    item_ids: Annotated[list[int] | None, Field(max_length=4)] = None
    finding: str | None = None
    recommendation: int | None = None
    media_id: int | None = None
    # M14: which photograph of `item_id` the scene shows; default its primary one.
    photo_id: int | None = None


class ScenePhoto(BaseModel):
    model_config = ConfigDict(extra="forbid")
    photo_id: int


class SceneUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: dict[str, Annotated[str, Field(max_length=600)]] | None = None
    entrance: Literal["none", "fade", "rise", "draw", "type"] | None = None
    # 0.5–15 s in 0.1 s steps (three frames at 30 fps).
    duration_ms: Annotated[int | None, Field(ge=500, le=15000, multiple_of=100)] = None
    transition: Transition | None = None
    media_id: int | None = None  # send null to remove the clip or photo
    trim_in_ms: Annotated[int | None, Field(ge=0)] = None
    trim_out_ms: Annotated[int | None, Field(ge=100)] = None  # send null for the clip's end
    mute: bool | None = None


class MediaOut(BaseModel):
    id: int
    kind: Literal["video", "photo", "audio"]
    original_filename: str
    duration_ms: int | None
    width: int | None
    height: int | None
    has_audio: bool
    had_location: bool
    created_at: datetime
    urls: MediaUrls
    used_by: int


class SceneOrder(BaseModel):
    model_config = ConfigDict(extra="forbid")
    scene_ids: list[int]


# ---- Print structure and texture (M6) ----


class Motifs(BaseModel):
    count: int
    density_per_10k: float
    min_area_px: int
    discarded: int
    area_median_px: float | None
    area_q25_px: float | None
    area_q75_px: float | None
    diameter_median_px: float | None
    columns: list[str]
    rows: list[list[float]]


class Edges(BaseModel):
    pixels: int
    area_px: int
    density: float


class DarkestPrint(BaseModel):
    cluster: int
    hex: str
    delta_e00: float


class Contrast(BaseModel):
    rms: float
    michelson: float
    l_p5: float
    l_p95: float
    ground_darkest_print: DarkestPrint | None


class GroundRef(BaseModel):
    cluster: int
    hex: str


class PrintValues(BaseModel):
    n_pixels: int
    ground: GroundRef
    print_share: float
    motifs: Motifs
    edges: Edges
    contrast: Contrast


class GlcmRow(BaseModel):
    distance: int
    angle: int
    contrast: float
    homogeneity: float
    energy: float
    correlation: float


class GlcmStats(BaseModel):
    contrast: float
    homogeneity: float
    energy: float
    correlation: float


class Glcm(BaseModel):
    levels: int
    table: list[GlcmRow]
    mean: GlcmStats
    by_distance: dict[str, GlcmStats]


class Patch(BaseModel):
    x: int
    y: int
    side: int


class Fft(BaseModel):
    patch: Patch | None
    high_freq_rms: float | None = None  # texture.glcm_fft 1.1 and later
    ac_rms: float | None = None  # texture.glcm_fft 1.1 and later
    high_freq_share: float | None
    period_px: float | None
    peak_prominence: float | None
    profile: list[float] | None
    note: str | None


class TextureValues(BaseModel):
    n_pixels: int
    glcm: Glcm
    entropy_bits: float
    fft: Fft


class PrintFiles(BaseModel):
    edges: str | None = None
    print_layer: str | None = None
    spectrum: str | None = None


class AnalysisOut(BaseModel):
    """One stored analysis result: provenance plus failure reason; values per analyzer."""

    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    id: int
    status: Literal["ok", "failed"]
    failure_reason: str | None
    is_current: bool
    provenance: ResultProvenance
    inputs: dict[str, int] = {}


class PrintStructureOut(AnalysisOut):
    values: PrintValues | None


class TextureOut(AnalysisOut):
    values: TextureValues | None


class PrintResult(BaseModel):
    structure: PrintStructureOut | None
    texture: TextureOut | None
    files: PrintFiles


class IndexMetric(BaseModel):
    key: str
    label: str
    unit: str
    analyzer: str
    n: int
    mean: float | None
    sd: float | None


class IndexRow(BaseModel):
    item_id: int
    catalogue_number: int
    name: str | None
    print_family: str | None
    values: dict[str, float | None]
    z: dict[str, float | None]
    index: float | None
    rank: int | None = None


class PrintIndex(BaseModel):
    """Print Intensity Index: relative to this collection (z-scores), weights shown."""

    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    weights: dict[str, float]
    metrics: list[IndexMetric]
    n: int
    min_n: int
    formula: str
    rows: list[IndexRow]


# ---- Similarity (M7) ----


class Swatch(BaseModel):
    hex: str
    share: float
    name: str | None = None
    lab: list[float] | None = None


class SimilarityItem(BaseModel):
    item_id: int
    catalogue_number: int
    name: str | None
    print_family: str | None
    colour_result: int
    # M14: every colour result pooled into the palette (one per full-view photograph).
    colour_results: list[int]
    print_result: int
    texture_result: int
    cutout: str | None
    palette: list[Swatch]


class BasisMix(BaseModel):
    """Which specimens were measured on grey-card-corrected images (facts about the files)."""

    corrected: list[int]
    as_photographed: list[int]
    mixed: bool
    note: str | None


class SimilarityExcluded(BaseModel):
    item_id: int
    catalogue_number: int
    reason: str


class SimilarityThreshold(BaseModel):
    value: float
    rule: Literal["auto", "owner"]
    auto: float
    # How the automatic threshold was chosen (similarity 1.1): the Tukey fence, or the 95th
    # percentile when the fence is 1 or more.
    auto_rule: Literal["fence", "p95"] = "fence"
    auto_rule_text: str = ""
    fence: float
    p95: float | None = None
    q1: float
    q3: float
    iqr: float


class SimilarityPair(BaseModel):
    a: int
    b: int
    similarity: float


class SimilarityMap(BaseModel):
    method: str
    x: list[float]
    y: list[float]
    explained: list[float]


class SimilarityFeature(BaseModel):
    key: str
    label: str
    unit: str
    analyzer: str
    mean: float
    sd: float


class SimilarityMethod(BaseModel):
    features_version: str
    similarity_version: str
    shared_delta_e00: float


class SimilarityOut(BaseModel):
    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    ready: bool
    n: int
    min_n: int
    excluded: list[SimilarityExcluded]
    method: SimilarityMethod
    weights: dict[str, float]
    formula: str
    snapshot_id: int | None = None
    created_at: datetime | None = None
    duration_ms: int | None = None
    items: list[SimilarityItem] = []
    order: list[int] = []
    similarity: list[list[float]] = []
    palette_distance: list[list[float]] = []
    texture_distance: list[list[float]] = []
    norms: dict[str, float] = {}
    features: list[SimilarityFeature] = []
    texture_z: list[dict[str, float | None]] = []
    threshold: SimilarityThreshold | None = None
    near_duplicates: list[SimilarityPair] = []
    map: SimilarityMap | None = None
    basis: BasisMix | None = None


class Neighbour(BaseModel):
    rank: int
    item: SimilarityItem
    similarity: float
    palette_distance: float
    texture_distance: float


class NeighboursOut(BaseModel):
    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    snapshot_id: int
    item_id: int
    weights: dict[str, float]
    n: int
    threshold: float
    threshold_rule: str = ""
    neighbours: list[Neighbour]


class ColourFlow(BaseModel):
    a: int
    b: int
    mass: float
    delta_e00: float


class TextureComparison(BaseModel):
    key: str
    label: str
    unit: str
    # None: not measurable on that garment (never shown as 0).
    a: float | None
    b: float | None
    z_a: float | None
    z_b: float | None


class CompareOut(BaseModel):
    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    snapshot_id: int
    weights: dict[str, float]
    formula: str
    a: SimilarityItem
    b: SimilarityItem
    similarity: float
    palette_distance: float
    palette_norm: float
    texture_distance: float
    texture_norm: float
    rank_of_b_for_a: int
    rank_of_a_for_b: int
    n: int
    threshold: float
    threshold_rule: str = ""
    near_duplicate: bool
    flows: list[ColourFlow]
    shared: list[ColourFlow]
    shared_delta_e00: float
    texture: list[TextureComparison]


# --- experiments (M8) -----------------------------------------------------------------

FindingKind = Literal["measured", "recorded"]


class ExperimentSummary(BaseModel):
    id: str
    number: str
    title: str
    question: str
    version: str
    required_analyzers: list[str]


class FindingStat(BaseModel):
    label: str
    value: str
    kind: FindingKind


class ChartRow(BaseModel):
    label: str
    value: float
    hex: str | None = None
    item_id: int | None = None
    x: float | None = None
    highlight: bool = False


class FindingChart(BaseModel):
    type: Literal["none", "share", "swatches", "bars", "curve", "scatter"]
    unit: str
    rows: list[ChartRow]
    reference: float | None = None


class Finding(BaseModel):
    """One metric of an experiment. `kinds` lists every kind of statement it rests on
    (escalation combines a measured index with recorded dates)."""

    key: str
    number: int
    title: str
    kinds: list[FindingKind]
    status: Literal["ok", "insufficient"]
    reason: str | None
    value: float | None
    display: str
    unit: str
    formula: str
    reading: str
    n: int
    items: list[int]
    stats: list[FindingStat]
    chart: FindingChart


class NullReference(BaseModel):
    description: str
    draws: int
    seed: int
    p5: float
    median: float
    p95: float


class ProfileAxis(BaseModel):
    key: str
    label: str
    finding: str
    kind: FindingKind
    status: Literal["ok", "insufficient"]
    reason: str | None
    observed: float | None
    observed_display: str
    percentile: float | None
    null: NullReference | None
    reading: str


class Profile(BaseModel):
    axes: list[ProfileAxis]
    reading: str


class ExperimentItem(BaseModel):
    id: int
    catalogue_number: int
    name: str | None
    print_family: PrintFamily | None
    cutout: str | None


class ExperimentExcluded(BaseModel):
    item_id: int
    reason: str


class ExperimentStatus(BaseModel):
    """Where an experiment's findings stand (services/experiments.status)."""

    experiment: str
    state: Literal["not_computed", "computing", "complete", "outdated", "incomplete", "failed"]
    version: str
    snapshot_id: int | None
    snapshot_version: str | None
    computed_at: datetime | None
    current_fingerprint: str
    total_items: int
    # Print pieces with every measurement the findings need (partners not counted).
    specimens_measured: int
    missing_measurements: list[ExperimentExcluded]
    findings: int
    withheld: list[str]
    error: str | None


class FindingsOut(BaseModel):
    experiment: ExperimentSummary
    snapshot_id: int
    fingerprint: str
    created_at: datetime
    duration_ms: int
    as_of: date
    params: dict[str, object]
    n_items: int
    n_specimens: int
    findings: list[Finding]
    profile: Profile
    items: list[ExperimentItem]
    excluded: list[ExperimentExcluded]
    basis: BasisMix


class InsightExperiment(BaseModel):
    id: str
    number: str
    title: str


class SceneInsight(BaseModel):
    experiment: InsightExperiment
    snapshot_id: int
    version: str
    as_of: date
    finding: Finding
    axis: ProfileAxis | None


# --- styling rules and outfits (M9) ---------------------------------------------------


class RuleErrorOut(BaseModel):
    line: int | None = Field(description="1-based line in the YAML, where known")
    path: str
    message: str


class RuleSummary(BaseModel):
    id: str
    kind: Literal["constraint", "preference"]
    description: str
    weight: float | None
    unless: str | None
    checks: list[str] = Field(description="check types, in order")


class RuleSetOut(BaseModel):
    kind: Literal[StatementKind.OPINION] = StatementKind.OPINION
    id: int
    version: int
    yaml: str
    is_default: bool
    created_at: datetime
    size: dict[str, int]
    show: int
    rules: list[RuleSummary]


class RulesIn(BaseModel):
    yaml: str = Field(max_length=50_000)


class TraceValue(BaseModel):
    label: str
    items: list[int]
    value: float | None
    unit: str
    kind: StatementKind
    meets: bool | None
    operands: list[float | None] | None = None


class TraceCheck(BaseModel):
    type: str
    status: Literal["pass", "fail", "n/a", "unknown"]
    summary: str
    values: list[TraceValue]


class TraceRule(BaseModel):
    rule: str
    kind: Literal["constraint", "preference"]
    description: str
    technical: str | None = None  # the thresholds in measurement terms (Technical details)
    status: Literal["pass", "fail", "n/a", "unknown"]
    outcome: Literal["passed", "failed", "excused", "rejected", "does not apply", "unknown"]
    excused_by: str | None
    weight: float | None
    contribution: float
    checks: list[TraceCheck]


class OutfitPiece(BaseModel):
    id: int
    catalogue_number: int
    name: str | None
    type: ItemType | None
    category: str | None
    print_family: PrintFamily | None
    hexes: list[str] = Field(description="measured palette, largest colour first")
    cutout: str | None


class Feedback(BaseModel):
    kind: Literal[StatementKind.RECORDED] = StatementKind.RECORDED
    verdict: Literal["worn", "rejected"]
    created_at: datetime


class ExplanationLine(BaseModel):
    """One sentence of a stylist's explanation, written from a rule this outfit passed and
    naming its own pieces (items) and measured colours. Opinion, not measurement."""

    rule: str
    text: str
    items: list[int]


class OutfitOut(BaseModel):
    kind: Literal[StatementKind.OPINION] = StatementKind.OPINION
    id: int | None = Field(description="stored recommendation id (none in a preview)")
    rank: int
    item_ids: list[int]
    score: float = Field(description="share of the total preference weight earned, 0–1")
    passed: list[str]
    trace: list[TraceRule]
    explanation: list[ExplanationLine] = Field(
        default_factory=list, description="why this outfit works, from its own pieces"
    )
    feedback: Feedback | None = None


class RunStats(BaseModel):
    pieces: int
    candidates: int
    pruned: int
    evaluated: int
    rejected: int
    valid: int
    rejected_by: dict[str, int]


class PoolSummary(BaseModel):
    """What the outfit pool holds (recorded types and print families), so an empty result
    can say what is missing."""

    pieces: int
    by_type: dict[str, int]
    prints: int
    partners: int


class OutfitsOut(BaseModel):
    kind: Literal[StatementKind.OPINION] = StatementKind.OPINION
    run_id: int | None
    fingerprint: str | None
    engine_version: str
    rule_set: dict[str, int | None]
    created_at: datetime | None
    duration_ms: int | None
    stats: RunStats
    outfits: list[OutfitOut]
    pieces: list[OutfitPiece]
    excluded: list[ExperimentExcluded]
    pool: PoolSummary


class PreviewOut(BaseModel):
    valid: bool
    errors: list[RuleErrorOut]
    result: OutfitsOut | None


class EvaluateIn(BaseModel):
    item_ids: list[int] = Field(min_length=2, max_length=4)


class EvaluationOut(BaseModel):
    kind: Literal[StatementKind.OPINION] = StatementKind.OPINION
    item_ids: list[int]
    score: float
    valid: bool
    rejected_by: list[str]
    passed: list[str]
    trace: list[TraceRule]
    explanation: list[ExplanationLine] = Field(default_factory=list)
    rule_set: dict[str, int]
    fingerprint: str


class FeedbackIn(BaseModel):
    item_ids: list[int] = Field(min_length=2, max_length=4)
    verdict: Literal["worn", "rejected", "cleared"]
    recommendation_id: int | None = None


class FeedbackOut(BaseModel):
    kind: Literal[StatementKind.RECORDED] = StatementKind.RECORDED
    id: int
    item_ids: list[int]
    verdict: Literal["worn", "rejected", "cleared"]
    recommendation_id: int | None
    created_at: datetime


class SceneOutfit(BaseModel):
    """An outfit scene: a stored recommendation, or pieces the owner chose (override),
    with the active rules' trace. Always opinion; an override is the owner's choice."""

    override: bool
    recommendation_id: int | None
    run_id: int | None
    rank: int | None
    score: float
    valid: bool
    rejected_by: list[str]
    passed: list[str]
    trace: list[TraceRule]
    explanation: list[ExplanationLine] = Field(default_factory=list)
    rule_set: dict[str, int]
    engine_version: str
    pieces: list[SceneOutfitPiece]


class SceneOutfitPiece(OutfitPiece):
    crop: CompareCrop
    width: int
    height: int


# ---- Studio video renders (M10) ----


class RenderCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    storyboard_id: int
    # The board version the browser rendered from; a newer one means it changed meanwhile.
    storyboard_version: int
    scope: Literal["board", "scene"] = "board"
    scene_id: int | None = None
    labels: dict[int, Annotated[str, Field(max_length=81)]] = {}
    overlay_frames: bool = False
    per_scene: bool = False
    manifest: dict[str, Any]
    sources_text: Annotated[str, Field(max_length=2_000_000)]
    captions: Annotated[str, Field(max_length=200_000)]


class RenderScene(BaseModel):
    scene_id: int
    position: int
    label: str
    template: str
    frames: int
    start_frame: int
    transition: Transition
    transition_frames: int
    over_clip: bool


class RenderOut(BaseModel):
    id: int
    storyboard_id: int
    storyboard_version: int
    scope: Literal["board", "scene"]
    format: Format
    status: Literal["receiving", "encoding", "done", "failed"]
    progress: float
    error: str | None
    fps: int
    width: int
    height: int
    total_frames: int
    overlay_frames: bool
    scenes: list[RenderScene]
    files: list[str]
    created_at: datetime
    finished_at: datetime | None


class FramesIn(BaseModel):
    received: int


# --- photo sessions and grey-card correction (M13) ----------------------------------------


class CardRect(BaseModel):
    """The grey card's rectangle on the working image, in pixels."""

    x: int = Field(ge=0)
    y: int = Field(ge=0)
    w: int = Field(gt=0)
    h: int = Field(gt=0)


class CardValues(BaseModel):
    """What the card check measured (statement kind: measured)."""

    kind: Literal[StatementKind.MEASURED] = StatementKind.MEASURED
    patch: dict[str, int]
    mean_srgb: list[float]
    mean_linear: list[float]
    mean_lab: list[float]
    l_sd: float
    clipped_share: float
    block_spread: float
    white_balance: list[float]
    exposure: float
    gains: list[float]
    target_l_star: float


class PhotoRef(BaseModel):
    """One photograph of a specimen (M14)."""

    photo_id: int
    item_id: int
    kind: Literal["front", "back", "detail"]


class CardOut(BaseModel):
    id: int
    version: int
    source: Literal["item", "upload"]
    source_item_id: int | None
    source_photo_id: int | None
    rect: CardRect
    method: str
    method_version: str
    params: dict[str, Any]
    status: Literal["ok", "refused"]
    refusal_reason: str | None
    values: CardValues | None
    is_current: bool
    created_at: datetime
    file: str


class SessionOut(BaseModel):
    """A photo session: photographs the owner says were taken in the same light (recorded)."""

    id: int
    kind: Literal[StatementKind.RECORDED] = StatementKind.RECORDED
    name: str
    notes: str | None
    created_at: datetime
    # Since M14 a session holds photographs; item_ids lists the specimens they show.
    photos: list[PhotoRef]
    item_ids: list[int]
    current_card: CardOut | None
    cards: list[CardOut]


class SessionCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    photo_ids: list[int] = Field(default_factory=list)


class SessionUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=120)
    notes: str | None = Field(default=None, max_length=2000)
    # Photograph ids to move into or out of the session.
    add: list[int] = Field(default_factory=list)
    remove: list[int] = Field(default_factory=list)


class CardFromPhoto(BaseModel):
    model_config = ConfigDict(extra="forbid")
    photo_id: int
    rect: CardRect


class SessionSuggestionGroup(BaseModel):
    captured_on: date
    photos: list[PhotoRef]


class SessionSuggestions(BaseModel):
    """Photographs in no session, grouped by the capture date read from each original.
    A suggestion: nothing is grouped until the owner says so."""

    groups: list[SessionSuggestionGroup]
    undated: list[PhotoRef]
