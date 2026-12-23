"""Garment isolation by the owner: `segmentation.interactive` (ARCHITECTURE.md, "Garment
isolation").

`segmentation.grabcut` assumes one item on a plain backdrop. A photograph of the owner
wearing several garments in a room breaks that assumption: the automatic mask keeps the
body, other garments, furniture and walls. This method lets the owner select the one
garment to measure and decide every pixel that matters.

An edit is an ordered list of operations, applied to a starting mask (a stored version, or
nothing). Every operation is recorded with the mask version it produced, so the mask can be
rebuilt exactly from the working image and the list (`reproduce`).

- `box` {x, y, width, height}: the garment lies inside this rectangle; everything outside
  it is background.
- `click` {mode: include | exclude, x, y}: a positive or negative point. It fixes a disc of
  `click_radius_px` as garment or background. An exclude click also removes the region
  under it: the selected pixels connected to the click (8-connectivity) whose CIE76 ΔE
  from the disc's median CIELAB colour is below `exclude_region_de`, so one click takes out
  a wall stripe or a trouser leg the mask had kept. Those pixels are fixed as background.
- `brush` {mode: add | erase, width, points}: painted pixels, exact. `add` makes them
  garment, `erase` background. A brush is never second-guessed by the assistant.
- `reset`: start again from an empty mask; earlier operations no longer count.
- `area` {x, y, width, height} (v1.1): the selection becomes exactly this rectangle, a
  representative section of the print chosen by the owner when the garment cannot be
  isolated whole. Earlier operations no longer count; nothing is assisted, and every
  measurement then describes that section, not the whole piece.

Assisted step. Each run of consecutive `box` and `click` operations re-runs GrabCut
(OpenCV, seeded, as in `segmentation.grabcut`) on the whole photograph, with: the current
mask as "probably garment / probably background"; everything outside the latest box as
background; every click and brush so far as fixed labels. The result keeps only the
connected regions that hold an include click or added brush pixels (or, with neither, the
largest region), so a sleeve of another garment that GrabCut joins elsewhere in the frame
is dropped. Holes smaller than `max_hole_frac` of the image are filled only if they hold no
erased or excluded pixels, so the gaps an owner erased stay open, and so do the dark
rosettes of a print, which GrabCut keeps as garment.

Brush strokes are then applied exactly, in order. Nothing after a brush changes its pixels
except a later operation.

Without any box or click, no assistant runs at all: the mask is the starting mask edited by
the brushes, which works whether or not automatic segmentation helps on a photograph.

Deterministic: the same image, starting mask and operations give the same mask. The editor
previews after every operation, so the state after each prefix of the list is kept in a small
in-memory cache (`_PREFIXES`, keyed by a digest of the image, the starting mask, the
parameters and the operations so far); a preview then computes only the new operations.
The steps are the same and in the same order, so the result equals a full recomputation
(tested).
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from collections import OrderedDict
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from wardrobe_lab.analysis import segmentation as seg
from wardrobe_lab.analysis.colour_space import delta_e76, srgb_to_lab

NAME = "segmentation.interactive"
VERSION = "1.1.0"  # 1.1: the `area` operation; other operations unchanged

Mask = seg.Mask


@dataclass(frozen=True)
class Params:
    click_radius_px: int = 6
    exclude_region_de: float = 12.0
    iterations: int = 5
    work_long_side: int = 800
    edge_band_px: int = 3
    edge_iterations: int = 2
    max_hole_frac: float = 0.002
    seed: int = 42


DEFAULT_PARAMS = Params()


class EditRefused(ValueError):
    """Operations that cannot be applied (bad shape, coordinates outside the photograph)."""


def _num(op: Mapping[str, Any], key: str) -> float:
    v = op.get(key)
    if not isinstance(v, int | float) or isinstance(v, bool) or not np.isfinite(v):
        raise EditRefused(f"{op.get('op')}: {key} must be a number")
    return float(v)


def validate(ops: Sequence[Mapping[str, Any]], width: int, height: int) -> list[dict[str, Any]]:
    """Check and normalise operations (coordinates in working-image pixels). Returns plain
    dicts that are stored with the mask version."""
    out: list[dict[str, Any]] = []
    if len(ops) > 2000:
        raise EditRefused("too many operations in one edit (at most 2,000)")
    for op in ops:
        kind = op.get("op")
        if kind == "reset":
            out.append({"op": "reset"})
        elif kind in ("box", "area"):
            x, y = _num(op, "x"), _num(op, "y")
            w, h = _num(op, "width"), _num(op, "height")
            if w < 2 or h < 2:
                raise EditRefused(f"{kind}: draw a frame at least 2 px wide and high")
            x0, y0 = max(0, round(x)), max(0, round(y))
            x1, y1 = min(width, round(x + w)), min(height, round(y + h))
            if x1 - x0 < 2 or y1 - y0 < 2:
                raise EditRefused(f"{kind}: the frame lies outside the photograph")
            out.append({"op": kind, "x": x0, "y": y0, "width": x1 - x0, "height": y1 - y0})
        elif kind == "click":
            mode = op.get("mode")
            if mode not in ("include", "exclude"):
                raise EditRefused("click: mode must be include or exclude")
            x, y = round(_num(op, "x")), round(_num(op, "y"))
            if not (0 <= x < width and 0 <= y < height):
                raise EditRefused("click: the point lies outside the photograph")
            out.append({"op": "click", "mode": mode, "x": x, "y": y})
        elif kind == "brush":
            mode = op.get("mode")
            if mode not in ("add", "erase"):
                raise EditRefused("brush: mode must be add or erase")
            bw = round(_num(op, "width"))
            if not 1 <= bw <= 400:
                raise EditRefused("brush: width must be 1 to 400 px")
            pts = op.get("points")
            if not isinstance(pts, list) or not pts or len(pts) > 5000:
                raise EditRefused("brush: give 1 to 5,000 points")
            clean = []
            for p in pts:
                if not isinstance(p, list | tuple) or len(p) != 2:
                    raise EditRefused("brush: each point is [x, y]")
                px, py = (_num({"op": "brush", "v": v}, "v") for v in p)
                clean.append([round(px, 1), round(py, 1)])
            out.append({"op": "brush", "mode": mode, "width": bw, "points": clean})
        else:
            raise EditRefused(f"unknown operation {kind!r}")
    return out


def _paint(layer: NDArray[np.uint8], op: Mapping[str, Any]) -> None:
    pts = np.round(np.asarray(op["points"], np.float64)).astype(np.int32).reshape(-1, 1, 2)
    w = int(op["width"])
    if len(pts) == 1:
        cv2.circle(layer, (int(pts[0, 0, 0]), int(pts[0, 0, 1])), max(1, w // 2), 1, -1)
    else:
        cv2.polylines(layer, [pts], False, 1, thickness=max(1, w))
        # Round caps, so a stroke ends where the brush stopped.
        for end in (pts[0, 0], pts[-1, 0]):
            cv2.circle(layer, (int(end[0]), int(end[1])), max(1, w // 2), 1, -1)


def _exclude_region(
    lab: NDArray[np.float32],
    mask: Mask,
    disc: NDArray[np.uint8],
    keep: Sequence[NDArray[np.float32]],
    p: Params,
) -> NDArray[np.bool_]:
    """Selected pixels connected to the click and close in colour to it.

    A pixel goes only if it is nearer the clicked colour than every colour clicked as
    garment (`keep`): skin and a tan fur can be within the threshold of each other, and
    an exclude click on a hand must not take the coat behind it. A later click wins over
    an earlier stroke, so pixels painted as garment can still be clicked out."""
    on = disc > 0
    ref = np.median(lab[on], axis=0).astype(np.float32)
    d = delta_e76(lab, ref)
    near = (d < p.exclude_region_de) & (mask > 0)
    for k in keep:
        near &= d < delta_e76(lab, k)
    near |= on
    _, labels = cv2.connectedComponents(near.astype(np.uint8), connectivity=8)
    ids = {int(v) for v in np.unique(labels[on]) if v != 0}
    return np.isin(labels, list(ids)) if ids else on


def _disc_median(
    lab: NDArray[np.float32], x: int, y: int, H: int, W: int, p: Params
) -> NDArray[np.float32]:
    disc = np.zeros((H, W), np.uint8)
    cv2.circle(disc, (x, y), p.click_radius_px, 1, -1)
    return np.median(lab[disc > 0], axis=0).astype(np.float32)


def _assist(
    pixels: NDArray[np.uint8],
    mask: Mask,
    box: dict[str, Any] | None,
    fixed_fg: NDArray[np.uint8],
    fixed_bg: NDArray[np.uint8],
    p: Params,
) -> Mask:
    H, W = mask.shape
    gc = np.where(mask > 0, cv2.GC_PR_FGD, cv2.GC_PR_BGD).astype(np.uint8)
    if box is not None:
        inside = np.zeros((H, W), bool)
        inside[box["y"] : box["y"] + box["height"], box["x"] : box["x"] + box["width"]] = True
        if not mask[inside].any():
            gc[inside] = cv2.GC_PR_FGD  # a fresh frame: its content is probably the garment
        gc[~inside] = cv2.GC_BGD
    gc[fixed_bg > 0] = cv2.GC_BGD
    gc[fixed_fg > 0] = cv2.GC_FGD
    if not np.isin(gc, (cv2.GC_FGD, cv2.GC_PR_FGD)).any():
        return np.zeros((H, W), np.uint8)
    if not np.isin(gc, (cv2.GC_BGD, cv2.GC_PR_BGD)).any():
        gc[0, :] = gc[-1, :] = cv2.GC_PR_BGD
        gc[:, 0] = gc[:, -1] = cv2.GC_PR_BGD
    gp = seg.Params(
        iterations=p.iterations,
        work_long_side=p.work_long_side,
        edge_band_px=p.edge_band_px,
        edge_iterations=p.edge_iterations,
        seed=p.seed,
    )
    scale = min(1.0, p.work_long_side / max(H, W))
    small = seg._downscale(pixels, scale)
    h, w = small.shape[:2]
    small_gc = gc if scale >= 1.0 else cv2.resize(gc, (w, h), interpolation=cv2.INTER_NEAREST)
    # Fixed labels must survive the downscale even where thin.
    if scale < 1.0:
        fg_s = cv2.resize(fixed_fg, (w, h), interpolation=cv2.INTER_AREA) > 0
        bg_s = cv2.resize(fixed_bg, (w, h), interpolation=cv2.INTER_AREA) > 0
        small_gc[bg_s] = cv2.GC_BGD
        small_gc[fg_s] = cv2.GC_FGD
    try:
        out = seg._grabcut(small, np.asarray(small_gc, np.uint8), gp)
    except cv2.error:
        return mask
    raw = seg._upscale_labels(out, H, W)
    if box is not None:
        raw[gc == cv2.GC_BGD] = 0
    raw[fixed_bg > 0] = 0
    raw[fixed_fg > 0] = 1
    try:
        refined = seg._refine_edges(pixels, raw, gp)
    except cv2.error:
        refined = raw
    refined[gc == cv2.GC_BGD] = 0
    refined[fixed_fg > 0] = 1
    return _keep_selected(refined, fixed_fg, fixed_bg, p)


def _keep_selected(
    mask: Mask, fixed_fg: NDArray[np.uint8], fixed_bg: NDArray[np.uint8], p: Params
) -> Mask:
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if n <= 1:
        return mask
    if fixed_fg.any():
        keep = {int(v) for v in np.unique(labels[fixed_fg > 0]) if v != 0}
    else:
        keep = {int(np.argmax(stats[1:, cv2.CC_STAT_AREA])) + 1}
    kept = np.isin(labels, list(keep)).astype(np.uint8)
    # Fill small enclosed holes that hold nothing the owner removed.
    inv = (1 - kept).astype(np.uint8)
    hn, hl, hs, _ = cv2.connectedComponentsWithStats(inv, connectivity=4)
    H, W = kept.shape
    limit = round(p.max_hole_frac * kept.size)
    for i in range(1, hn):
        x, y, cw, ch, area = hs[i]
        if x == 0 or y == 0 or x + cw == W or y + ch == H or area > limit:
            continue
        hole = hl == i
        if not fixed_bg[hole].any():
            kept[hole] = 1
    return kept


@dataclass
class _State:
    mask: Mask
    fixed_fg: NDArray[np.uint8]
    fixed_bg: NDArray[np.uint8]
    box: dict[str, Any] | None
    pending: bool
    assisted: int
    keep: list[tuple[int, int]]  # include clicks: the garment's colours, sampled there

    def copy(self) -> _State:
        return _State(
            self.mask.copy(),
            self.fixed_fg.copy(),
            self.fixed_bg.copy(),
            None if self.box is None else dict(self.box),
            self.pending,
            self.assisted,
            list(self.keep),
        )


_PREFIXES: OrderedDict[str, _State] = OrderedDict()
_PREFIX_LIMIT = 32
_PREFIX_LOCK = threading.Lock()


def _seed_digest(pixels: NDArray[np.uint8], base: Mask | None, p: Params) -> str:
    h = hashlib.sha256()
    h.update(str(pixels.shape).encode())
    h.update(np.ascontiguousarray(pixels).tobytes())
    h.update(b"-" if base is None else np.packbits(base > 0).tobytes())
    h.update(json.dumps(asdict(p), sort_keys=True).encode())
    return h.hexdigest()


def _prefix_key(seed: str, ops: Sequence[Mapping[str, Any]]) -> str:
    return hashlib.sha256((seed + json.dumps(list(ops), sort_keys=True)).encode()).hexdigest()


def clear_cache() -> None:
    with _PREFIX_LOCK:
        _PREFIXES.clear()


@dataclass
class EditResult:
    status: str  # ok | failed
    mask: Mask | None
    failure_reason: str | None
    duration_ms: int
    params: dict[str, Any]
    stats: dict[str, Any]


def edit(
    pixels: NDArray[np.uint8],
    base: Mask | None,
    ops: Sequence[Mapping[str, Any]],
    p: Params = DEFAULT_PARAMS,
) -> EditResult:
    """Apply validated operations to `base` (None: an empty mask)."""
    started = time.perf_counter()
    H, W = pixels.shape[:2]
    seed = _seed_digest(pixels, base, p)
    start = 0
    state = _State(
        np.zeros((H, W), np.uint8) if base is None else (base > 0).astype(np.uint8),
        np.zeros((H, W), np.uint8),
        np.zeros((H, W), np.uint8),
        None,
        False,
        0,
        [],
    )
    with _PREFIX_LOCK:
        for i in range(len(ops), 0, -1):
            hit = _PREFIXES.get(_prefix_key(seed, ops[:i]))
            if hit is not None:
                _PREFIXES.move_to_end(_prefix_key(seed, ops[:i]))
                state, start = hit.copy(), i
                break
    mask, fixed_fg, fixed_bg = state.mask, state.fixed_fg, state.fixed_bg
    box, pending, assisted, keep = state.box, state.pending, state.assisted, state.keep
    lab: NDArray[np.float32] | None = None

    def run_assist() -> None:
        nonlocal mask, pending, assisted
        if pending:
            mask = _assist(pixels, mask, box, fixed_fg, fixed_bg, p)
            pending = False
            assisted += 1

    for i in range(start, len(ops)):
        op = ops[i]
        kind = op["op"]
        if kind == "reset":
            mask = np.zeros((H, W), np.uint8)
            fixed_fg[:] = 0
            fixed_bg[:] = 0
            box, pending, keep = None, False, []
        elif kind == "box":
            box = dict(op)
            pending = True
        elif kind == "area":
            x0, y0 = int(op["x"]), int(op["y"])
            x1, y1 = x0 + int(op["width"]), y0 + int(op["height"])
            mask = np.zeros((H, W), np.uint8)
            mask[y0:y1, x0:x1] = 1
            fixed_fg = mask.copy()
            fixed_bg = 1 - mask
            box, pending, keep = None, False, []
        elif kind == "click":
            layer = fixed_fg if op["mode"] == "include" else fixed_bg
            other = fixed_bg if op["mode"] == "include" else fixed_fg
            disc = np.zeros((H, W), np.uint8)
            cv2.circle(disc, (int(op["x"]), int(op["y"])), p.click_radius_px, 1, -1)
            region = disc > 0
            if op["mode"] == "include":
                keep.append((int(op["x"]), int(op["y"])))
            if op["mode"] == "exclude":
                # Decided against the mask as it stands before this click.
                run_assist()
                if lab is None:
                    lab = srgb_to_lab(pixels)
                refs = [_disc_median(lab, x, y, H, W, p) for x, y in keep]
                region = _exclude_region(lab, mask, disc, refs, p)
                mask[region] = 0
            layer[region] = 1
            other[region] = 0
            pending = True
        elif kind == "brush":
            run_assist()
            stroke = np.zeros((H, W), np.uint8)
            _paint(stroke, op)
            on = stroke > 0
            if op["mode"] == "add":
                mask[on] = 1
                fixed_fg[on] = 1
                fixed_bg[on] = 0
            else:
                mask[on] = 0
                fixed_bg[on] = 1
                fixed_fg[on] = 0
        snap = _State(mask, fixed_fg, fixed_bg, box, pending, assisted, keep).copy()
        with _PREFIX_LOCK:
            _PREFIXES[_prefix_key(seed, ops[: i + 1])] = snap
            while len(_PREFIXES) > _PREFIX_LIMIT:
                _PREFIXES.popitem(last=False)
    run_assist()
    ms = round((time.perf_counter() - started) * 1000)
    area = int(mask.sum())
    stats = {"pixels": area, "coverage": round(area / mask.size, 6), "assisted_runs": assisted}
    if area == 0:
        return EditResult("failed", None, "nothing is selected as garment", ms, asdict(p), stats)
    return EditResult("ok", mask, None, ms, asdict(p), stats)
