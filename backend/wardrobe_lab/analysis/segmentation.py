"""Background isolation: `segmentation.grabcut` (ARCHITECTURE.md, "Segmentation").

Separates the photographed item from a plain backdrop and returns a binary
mask. Steps:

1. **Border model.** Sample a frame of `border_frac` around the image, take its
   median CIELAB colour and measure how uniform it is.
2. **Seed.** Pixels far (CIE76 ΔE) from the border colour are item candidates.
   Nearby fragments are joined (a print's dark motifs are separate shapes), and
   the largest joined region plus a margin gives the GrabCut rectangle; if
   there is no such region the rectangle falls back to a 5 % inset.
3. **GrabCut** (OpenCV, `iterations`) on a copy scaled to `work_long_side`,
   seeded with: outside the rectangle = background; backdrop-coloured pixels
   in the border frame = background; candidates = probable item; everything
   else = probable background. The result is scaled back to full size and the
   boundary refined by GrabCut at full resolution within `edge_band_px`. The
   region spanned by the joined print fragments also counts as item, so light
   print colours close to the backdrop (a zebra's white stripes) stay in.
4. **Cleanup.** Morphological open and close, keep the largest region, fill
   holes smaller than `max_hole_frac` of the image (so dark rosettes misread
   as backdrop are restored, but the gap inside a bag handle stays open).
5. **Quality.** Coverage, whether the mask touches the image edge, how many
   regions there were before cleanup, backdrop uniformity, item/backdrop
   contrast. Coverage outside [`min_coverage`, `max_coverage`] is a failure.

Owner corrections (rectangle and "item" / "background" strokes) re-run GrabCut
from the previous mask with the strokes as fixed labels.

Deterministic: OpenCV's random generator is seeded before every GrabCut call.
Any change to the output for the same input needs a new VERSION.
"""

from __future__ import annotations

import contextlib
import time
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from typing import Literal

import cv2
import numpy as np
from numpy.typing import NDArray

from wardrobe_lab.analysis.colour_space import delta_e76, srgb_to_lab

NAME = "segmentation.grabcut"
VERSION = "1.0.0"

Mask = NDArray[np.uint8]  # H × W, values 0 (background) or 1 (item)


@dataclass(frozen=True)
class Params:
    border_frac: float = 0.03
    iterations: int = 5
    kernel_px: int = 5
    candidate_min_de: float = 12.0  # ΔE floor for "clearly not backdrop"
    candidate_margin_de: float = 6.0  # added to 3 × the backdrop's median spread
    rect_margin_frac: float = 0.03
    max_hole_frac: float = 0.01
    min_coverage: float = 0.02
    max_coverage: float = 0.98
    plain_backdrop_de: float = 6.0  # median border ΔE below this = plain backdrop
    low_contrast_de: float = 15.0  # item/backdrop ΔE below this = low contrast
    merge_frac: float = (
        0.03  # closing kernel, as a share of the short side, to join print fragments
    )
    work_long_side: int = 640  # GrabCut runs at this size; the mask is scaled back up
    edge_band_px: int = 4  # full-resolution refinement band either side of the boundary
    edge_iterations: int = 2
    seed: int = 42


DEFAULT_PARAMS = Params()


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int


@dataclass(frozen=True)
class Stroke:
    mode: Literal["item", "background"]
    width: int
    points: Sequence[tuple[float, float]]


@dataclass(frozen=True)
class Quality:
    coverage: float
    touches_edge: bool
    edge_contact: float  # share of edge pixels inside the mask
    regions_before_cleanup: int
    discarded_share: float  # share of the raw item area dropped by cleanup (other regions)
    missed_share: float  # non-backdrop-coloured area outside the mask, relative to mask area
    backdrop_plain: bool
    backdrop_spread_de: float  # median ΔE of border pixels from the border colour
    item_backdrop_de: float | None  # ΔE between median item colour and backdrop
    low_contrast: bool
    rect_source: Literal["auto", "fallback", "owner", "previous"]
    rect: Rect

    def warnings(self) -> list[str]:
        out = []
        if not self.backdrop_plain:
            out.append("busy backdrop: isolation is less reliable")
        if self.low_contrast:
            out.append("item is close in colour to the backdrop")
        if self.touches_edge:
            out.append("item touches the edge of the photo")
        if self.rect_source == "fallback":
            out.append("no clear item found; used a default frame")
        if self.discarded_share > 0.05 or self.missed_share > 0.10:
            out.append("parts of the item may be missing: strong colours lie outside the mask")
        return out


@dataclass
class SegmentationResult:
    status: Literal["ok", "failed"]
    mask: Mask | None
    quality: Quality | None
    failure_reason: str | None = None
    duration_ms: int = 0
    params: dict[str, object] = field(default_factory=dict)


def _work_scale(h: int, w: int, p: Params) -> float:
    return min(1.0, p.work_long_side / max(h, w))


def _downscale(img: NDArray[np.uint8], scale: float) -> NDArray[np.uint8]:
    if scale >= 1.0:
        return img
    h, w = img.shape[:2]
    size = (max(1, round(w * scale)), max(1, round(h * scale)))
    return np.asarray(cv2.resize(img, size, interpolation=cv2.INTER_AREA), dtype=np.uint8)


def _upscale_labels(gc: NDArray[np.uint8], h: int, w: int) -> NDArray[np.uint8]:
    """Scale a GrabCut result back up: smooth the item probability, threshold at ½."""
    if gc.shape == (h, w):
        return np.isin(gc, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)
    fg = np.isin(gc, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.float32)
    up = cv2.resize(fg, (w, h), interpolation=cv2.INTER_LINEAR)
    return (up >= 0.5).astype(np.uint8)


def _refine_edges(pixels: NDArray[np.uint8], raw: Mask, p: Params) -> Mask:
    """Re-decide only the pixels near the mask boundary, at full resolution."""
    if p.edge_band_px <= 0 or not raw.any():
        return raw
    k = _kernel(2 * p.edge_band_px + 1)
    sure_fg = cv2.erode(raw, k).astype(bool)
    maybe = cv2.dilate(raw, k).astype(bool)
    gc = np.full(raw.shape, cv2.GC_BGD, np.uint8)
    gc[maybe] = np.where(raw[maybe] > 0, cv2.GC_PR_FGD, cv2.GC_PR_BGD)
    gc[sure_fg] = cv2.GC_FGD
    if not (gc == cv2.GC_FGD).any():
        return raw
    out = _grabcut(pixels, gc, Params(**{**asdict(p), "iterations": p.edge_iterations}))
    return np.isin(out, (cv2.GC_FGD, cv2.GC_PR_FGD)).astype(np.uint8)


def _border_band(h: int, w: int, frac: float) -> NDArray[np.bool_]:
    b = max(2, round(min(h, w) * frac))
    band = np.zeros((h, w), dtype=bool)
    band[:b, :] = band[-b:, :] = True
    band[:, :b] = band[:, -b:] = True
    return band


def _kernel(px: int) -> NDArray[np.uint8]:
    return np.asarray(cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (px, px)), dtype=np.uint8)


def _largest_component(mask: Mask, keep_touching: Mask | None = None) -> tuple[Mask, int]:
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    regions = n - 1
    if regions <= 0:
        return np.zeros_like(mask), 0
    areas = stats[1:, cv2.CC_STAT_AREA]
    keep = {int(np.argmax(areas)) + 1}
    if keep_touching is not None:
        keep |= {int(v) for v in np.unique(labels[keep_touching > 0]) if v != 0}
    return np.isin(labels, list(keep)).astype(np.uint8), regions


def _fill_small_holes(mask: Mask, max_area: int) -> Mask:
    inv = (1 - mask).astype(np.uint8)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    h, w = mask.shape
    out = mask.copy()
    for i in range(1, n):
        x, y, cw, ch, area = stats[i]
        touches_edge = x == 0 or y == 0 or x + cw == w or y + ch == h
        if not touches_edge and area <= max_area:
            out[labels == i] = 1
    return out


def _cleanup(raw: Mask, p: Params, keep_touching: Mask | None = None) -> tuple[Mask, int, float]:
    k = _kernel(p.kernel_px)
    m = cv2.morphologyEx(raw, cv2.MORPH_OPEN, k)
    m = np.asarray(cv2.morphologyEx(m, cv2.MORPH_CLOSE, k), dtype=np.uint8)
    before = int(m.sum())
    kept, regions = _largest_component(m, keep_touching)
    discarded = (before - int(kept.sum())) / before if before else 0.0
    kept = _fill_small_holes(kept, round(p.max_hole_frac * kept.size))
    return kept, regions, discarded


def _clip_rect(x0: int, y0: int, x1: int, y1: int, w: int, h: int) -> Rect:
    x0, y0 = max(0, x0), max(0, y0)
    x1, y1 = min(w, x1), min(h, y1)
    return Rect(x0, y0, max(1, x1 - x0), max(1, y1 - y0))


def _quality(
    mask: Mask,
    lab: NDArray[np.float32],
    backdrop: NDArray[np.float32],
    spread: float,
    regions: int,
    discarded: float,
    rect: Rect,
    rect_source: Literal["auto", "fallback", "owner", "previous"],
    p: Params,
) -> Quality:
    de = delta_e76(lab, backdrop)
    threshold = _threshold(spread, p)
    strong = cv2.morphologyEx(
        (de > threshold).astype(np.uint8), cv2.MORPH_OPEN, _kernel(p.kernel_px)
    )
    # Ignore a thin ring around the mask, where shadows and edge blur sit.
    ring = cv2.dilate(mask, _kernel(4 * p.kernel_px + 1))
    missed = float((strong.astype(bool) & ~ring.astype(bool)).sum()) / max(1, int(mask.sum()))
    edge = np.concatenate([mask[0, :], mask[-1, :], mask[:, 0], mask[:, -1]])
    inside = mask.astype(bool)
    item_de = None
    if inside.any():
        item_lab = np.median(lab[inside], axis=0).astype(np.float32)
        item_de = float(np.linalg.norm(item_lab - backdrop))
    return Quality(
        coverage=float(mask.mean()),
        touches_edge=bool(edge.any()),
        edge_contact=float(edge.mean()),
        regions_before_cleanup=regions,
        discarded_share=round(discarded, 4),
        missed_share=round(missed, 4),
        backdrop_plain=spread < p.plain_backdrop_de,
        backdrop_spread_de=round(spread, 3),
        item_backdrop_de=None if item_de is None else round(item_de, 3),
        low_contrast=item_de is not None and item_de < p.low_contrast_de,
        rect_source=rect_source,
        rect=rect,
    )


def _grabcut(pixels: NDArray[np.uint8], gc: NDArray[np.uint8], p: Params) -> NDArray[np.uint8]:
    bgd = np.zeros((1, 65), np.float64)
    fgd = np.zeros((1, 65), np.float64)
    cv2.setRNGSeed(p.seed)
    bgr = np.ascontiguousarray(pixels[:, :, ::-1])
    # The rectangle argument is ignored with GC_INIT_WITH_MASK.
    out, _, _ = cv2.grabCut(bgr, gc, (0, 0, 1, 1), bgd, fgd, p.iterations, cv2.GC_INIT_WITH_MASK)
    return np.asarray(out, dtype=np.uint8)


def _finish(
    raw: Mask,
    lab: NDArray[np.float32],
    backdrop: NDArray[np.float32],
    spread: float,
    rect: Rect,
    rect_source: Literal["auto", "fallback", "owner", "previous"],
    p: Params,
    started: float,
    keep_touching: Mask | None = None,
    force_background: Mask | None = None,
) -> SegmentationResult:
    mask, regions, discarded = _cleanup(raw, p, keep_touching)
    # The owner's strokes are absolute: cleanup must not undo them.
    if keep_touching is not None:
        mask[keep_touching > 0] = 1
    if force_background is not None:
        mask[force_background > 0] = 0
    q = _quality(mask, lab, backdrop, spread, regions, discarded, rect, rect_source, p)
    ms = round((time.perf_counter() - started) * 1000)
    params = asdict(p)
    if q.coverage < p.min_coverage:
        return SegmentationResult(
            "failed", None, q, f"mask covers only {q.coverage:.1%} of the photo", ms, params
        )
    if q.coverage > p.max_coverage:
        return SegmentationResult(
            "failed", None, q, f"mask covers {q.coverage:.1%} of the photo", ms, params
        )
    return SegmentationResult("ok", mask, q, None, ms, params)


def _threshold(spread: float, p: Params) -> float:
    """ΔE above which a pixel is clearly not backdrop.

    Based on the border's *median* spread, so an item that runs into the
    border frame does not raise the threshold.
    """
    return max(p.candidate_min_de, 3.0 * spread + p.candidate_margin_de)


def _backdrop_model(
    lab: NDArray[np.float32], p: Params
) -> tuple[NDArray[np.bool_], NDArray[np.float32], NDArray[np.float32], float, float]:
    h, w = lab.shape[:2]
    band = _border_band(h, w, p.border_frac)
    backdrop = np.median(lab[band], axis=0).astype(np.float32)
    de = delta_e76(lab, backdrop)
    spread = float(np.median(de[band]))
    return band, backdrop, de, spread, _threshold(spread, p)


def auto_segment(pixels: NDArray[np.uint8], p: Params = DEFAULT_PARAMS) -> SegmentationResult:
    """Isolate the item in a normalised working image (H × W × 3, sRGB)."""
    started = time.perf_counter()
    H, W = pixels.shape[:2]
    lab_full = srgb_to_lab(pixels)
    scale = _work_scale(H, W, p)
    small = _downscale(pixels, scale)
    h, w = small.shape[:2]
    lab = srgb_to_lab(small)
    band, backdrop, de, spread, threshold = _backdrop_model(lab, p)

    if float(de.std()) < 1.0:
        ms = round((time.perf_counter() - started) * 1000)
        return SegmentationResult(
            "failed", None, None, "the photo is uniform: no item to isolate", ms, asdict(p)
        )

    candidates = np.asarray(
        cv2.morphologyEx((de > threshold).astype(np.uint8), cv2.MORPH_OPEN, _kernel(3)),
        dtype=np.uint8,
    )
    merge = max(3, round(min(h, w) * p.merge_frac)) | 1
    joined = cv2.morphologyEx(candidates, cv2.MORPH_CLOSE, _kernel(merge))
    largest, _ = _largest_component(np.asarray(joined, dtype=np.uint8))

    rect_source: Literal["auto", "fallback"]
    if largest.sum() >= p.min_coverage * largest.size:
        ys, xs = np.nonzero(largest)
        mx, my = round(w * p.rect_margin_frac), round(h * p.rect_margin_frac)
        x0, x1, y0, y1 = int(np.min(xs)), int(np.max(xs)), int(np.min(ys)), int(np.max(ys))
        rect = _clip_rect(x0 - mx, y0 - my, x1 + 1 + mx, y1 + 1 + my, w, h)
        rect_source = "auto"
        seed_fg = largest.astype(bool) & (de > threshold)
    else:
        ix, iy = round(w * 0.05), round(h * 0.05)
        rect = Rect(ix, iy, w - 2 * ix, h - 2 * iy)
        rect_source = "fallback"
        seed_fg = np.zeros((h, w), bool)

    gc = np.full((h, w), cv2.GC_PR_BGD, np.uint8)
    inside = np.zeros((h, w), bool)
    inside[rect.y : rect.y + rect.height, rect.x : rect.x + rect.width] = True
    gc[~inside] = cv2.GC_BGD
    if rect_source == "fallback":
        gc[inside] = cv2.GC_PR_FGD
    else:
        gc[inside & largest.astype(bool)] = cv2.GC_PR_FGD
        gc[seed_fg] = cv2.GC_PR_FGD
    gc[band & (de <= threshold)] = cv2.GC_BGD
    if not (np.isin(gc, (cv2.GC_FGD, cv2.GC_PR_FGD)).any() and (gc == cv2.GC_BGD).any()):
        ms = round((time.perf_counter() - started) * 1000)
        return SegmentationResult(
            "failed", None, None, "could not separate an item from the backdrop", ms, asdict(p)
        )

    try:
        out = _grabcut(small, gc, p)
    except cv2.error as exc:
        ms = round((time.perf_counter() - started) * 1000)
        return SegmentationResult("failed", None, None, f"GrabCut failed: {exc.msg}", ms, asdict(p))
    raw = _upscale_labels(out, H, W)
    if rect_source == "auto":
        spanned = cv2.resize(largest, (W, H), interpolation=cv2.INTER_NEAREST)
        raw = np.maximum(raw, cv2.erode(spanned, _kernel(3)).astype(np.uint8))
    # If refinement fails, keep the scaled-up mask (edges accurate to the working scale).
    with contextlib.suppress(cv2.error):
        raw = _refine_edges(pixels, raw, p)
    full_rect = _clip_rect(
        round(rect.x / scale),
        round(rect.y / scale),
        round((rect.x + rect.width) / scale),
        round((rect.y + rect.height) / scale),
        W,
        H,
    )
    return _finish(raw, lab_full, backdrop, spread, full_rect, rect_source, p, started)


def refine_segment(
    pixels: NDArray[np.uint8],
    base: Mask | None,
    rect: Rect | None,
    strokes: Sequence[Stroke],
    p: Params = DEFAULT_PARAMS,
) -> SegmentationResult:
    """Re-run isolation with the owner's rectangle and strokes.

    Coordinates are in working-image pixels. Strokes are fixed labels: "item"
    pixels are always kept, "background" pixels always removed. Without a base
    mask the rectangle (or the whole frame) is the starting guess.
    """
    started = time.perf_counter()
    H, W = pixels.shape[:2]
    lab_full = srgb_to_lab(pixels)
    _, backdrop, _, spread, _ = _backdrop_model(lab_full, p)

    # Full-resolution stroke layers: they are applied exactly after scaling back.
    item_full = np.zeros((H, W), np.uint8)
    bg_full = np.zeros((H, W), np.uint8)
    for s in strokes:
        pts = np.round(np.asarray(s.points, dtype=np.float64)).astype(np.int32).reshape(-1, 1, 2)
        target = item_full if s.mode == "item" else bg_full
        if len(pts) == 1:
            cv2.circle(target, (int(pts[0, 0, 0]), int(pts[0, 0, 1])), max(1, s.width // 2), 1, -1)
        else:
            cv2.polylines(target, [pts], False, 1, thickness=max(1, s.width))

    if rect is not None:
        used_rect = _clip_rect(rect.x, rect.y, rect.x + rect.width, rect.y + rect.height, W, H)
        rect_source: Literal["owner", "previous"] = "owner"
    elif base is not None and base.any():
        ys, xs = np.nonzero(base)
        used_rect = _clip_rect(
            int(np.min(xs)), int(np.min(ys)), int(np.max(xs)) + 1, int(np.max(ys)) + 1, W, H
        )
        rect_source = "previous"
    else:
        used_rect = Rect(0, 0, W, H)
        rect_source = "previous"

    full = np.full((H, W), cv2.GC_PR_FGD, np.uint8)
    if base is not None:
        full = np.where(base > 0, cv2.GC_PR_FGD, cv2.GC_PR_BGD).astype(np.uint8)
    if rect is not None:
        outside = np.ones((H, W), bool)
        r = used_rect
        outside[r.y : r.y + r.height, r.x : r.x + r.width] = False
        full[outside] = cv2.GC_BGD
        if base is None:
            full[~outside] = cv2.GC_PR_FGD
    full[bg_full > 0] = cv2.GC_BGD
    full[item_full > 0] = cv2.GC_FGD

    scale = _work_scale(H, W, p)
    small = _downscale(pixels, scale)
    h, w = small.shape[:2]
    gc = (
        full
        if scale >= 1.0
        else np.asarray(cv2.resize(full, (w, h), interpolation=cv2.INTER_NEAREST), dtype=np.uint8)
    )
    if not np.isin(gc, (cv2.GC_BGD, cv2.GC_PR_BGD)).any():
        # GrabCut needs some background; take the outer pixel ring as probable background.
        gc[0, :] = gc[-1, :] = cv2.GC_PR_BGD
        gc[:, 0] = gc[:, -1] = cv2.GC_PR_BGD
    if not np.isin(gc, (cv2.GC_FGD, cv2.GC_PR_FGD)).any():
        ms = round((time.perf_counter() - started) * 1000)
        return SegmentationResult(
            "failed", None, None, "the corrections leave nothing marked as item", ms, asdict(p)
        )
    try:
        out = _grabcut(small, gc, p)
    except cv2.error as exc:
        ms = round((time.perf_counter() - started) * 1000)
        return SegmentationResult("failed", None, None, f"GrabCut failed: {exc.msg}", ms, asdict(p))
    raw = _upscale_labels(out, H, W)
    raw[bg_full > 0] = 0
    raw[item_full > 0] = 1
    with contextlib.suppress(cv2.error):
        raw = _refine_edges(pixels, raw, p)
    raw[bg_full > 0] = 0
    raw[item_full > 0] = 1
    return _finish(
        raw,
        lab_full,
        backdrop,
        spread,
        used_rect,
        rect_source,
        p,
        started,
        keep_touching=item_full,
        force_background=bg_full,
    )


def outline(mask: Mask, epsilon: float = 1.0) -> list[list[tuple[int, int]]]:
    """Mask boundary as simplified polygons (outer edges and holes), for SVG."""
    contours, _ = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
    polys = []
    for c in contours:
        if cv2.contourArea(c) < 4:
            continue
        approx = cv2.approxPolyDP(c, epsilon, True).reshape(-1, 2)
        polys.append([(int(x), int(y)) for x, y in approx])
    return polys


def cutout(pixels: NDArray[np.uint8], mask: Mask) -> NDArray[np.uint8]:
    """RGBA image: the item on a transparent background."""
    alpha = (mask * 255).astype(np.uint8)[:, :, None]
    return np.concatenate([pixels, alpha], axis=2)


def iou(a: Mask, b: Mask) -> float:
    """Intersection over union of two binary masks."""
    a_, b_ = a.astype(bool), b.astype(bool)
    union = np.logical_or(a_, b_).sum()
    return float(np.logical_and(a_, b_).sum() / union) if union else 1.0
