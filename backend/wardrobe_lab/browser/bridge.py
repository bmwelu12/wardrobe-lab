"""What the browser build runs: the server's analysis and styling, without a database.

Each function mirrors one server step and calls the same code with the same parameters:

- prepare: services/ingest.py (normalise, then the working PNG and thumbnail it stores)
- isolate / refine: services/isolation.py (automatic and corrected masks, and their files)
- analyse: services/pipeline.py (every registered analyzer, in order, on a confirmed mask)
- piece / recommend / evaluate: services/outfits.py (pieces, the rule engine, explanations)

Images travel as files (PNG for working images and masks, as the server stores them), so a
measurement re-run later reads exactly what was stored. Storage, ids and caching are the
browser's (W2); nothing here keeps state between calls.
"""

from __future__ import annotations

import hashlib
import io
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image

import wardrobe_lab.analysis.colour
import wardrobe_lab.analysis.print_structure
import wardrobe_lab.analysis.texture  # noqa: F401  (registers the three analyzers)
from wardrobe_lab.analysis import base
from wardrobe_lab.analysis import segmentation as seg
from wardrobe_lab.analysis.features import hexes_of, palette_of, texture_features
from wardrobe_lab.analysis.normalise import (
    ImageRejected,
    encode_png,
    encode_thumbnail,
    normalise,
)
from wardrobe_lab.styling import default_yaml
from wardrobe_lab.styling import engine as eng
from wardrobe_lab.styling.explain import explain
from wardrobe_lab.styling.rules import parse

WORKING_LONG_SIDE = 1024  # config.Settings.working_long_side


def _png(arr: NDArray[np.uint8], mode: str) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(arr, mode).save(buf, format="PNG")
    return buf.getvalue()


def load_working(png: bytes) -> NDArray[np.uint8]:
    """isolation.load_working."""
    return np.asarray(Image.open(io.BytesIO(png)).convert("RGB"), dtype=np.uint8)


def load_mask(png: bytes) -> seg.Mask:
    """isolation.load_mask."""
    img = Image.open(io.BytesIO(png)).convert("L")
    return (np.asarray(img, dtype=np.uint8) > 127).astype(np.uint8)


def prepare(data: bytes, long_side: int = WORKING_LONG_SIDE) -> dict[str, Any]:
    """An uploaded photograph as the server ingests it, or why it is rejected."""
    if not data:
        return {"rejected": "file is empty"}
    try:
        norm = normalise(data, long_side=long_side)
    except ImageRejected as exc:
        return {"rejected": str(exc)}
    return {
        "sha256": hashlib.sha256(data).hexdigest(),
        "working_png": encode_png(norm.pixels),
        "thumbnail_jpeg": encode_thumbnail(norm.pixels),
        "source_format": norm.source_format,
        "source_width": norm.source_width,
        "source_height": norm.source_height,
        "working_width": norm.width,
        "working_height": norm.height,
        "scale_factor": norm.scale_factor,
        "exif_orientation": norm.exif_orientation,
        "had_icc_profile": norm.had_icc_profile,
        "had_alpha": norm.had_alpha,
        "low_resolution": norm.low_resolution,
        "normalise_version": norm.version,
    }


def _mask_result(pixels: NDArray[np.uint8], result: seg.SegmentationResult) -> dict[str, Any]:
    """The mask and its files, as isolation._store_result writes them."""
    out: dict[str, Any] = {
        "status": result.status,
        "failure_reason": result.failure_reason,
        "duration_ms": result.duration_ms,
        "params": result.params,
        "quality": None,
    }
    if result.quality is not None:
        out["quality"] = {**asdict(result.quality), "warnings": result.quality.warnings()}
    if result.status == "ok" and result.mask is not None:
        mask = result.mask
        rgba = seg.cutout(pixels, mask)
        h, w = mask.shape
        scale = min(1.0, 480 / max(h, w))
        thumb = rgba
        if scale < 1.0:
            size = (max(1, round(w * scale)), max(1, round(h * scale)))
            thumb = np.asarray(cv2.resize(rgba, size, interpolation=cv2.INTER_AREA), np.uint8)
        out["mask_png"] = _png((mask * 255).astype(np.uint8), "L")
        out["cutout_png"] = _png(rgba, "RGBA")
        out["cutout_thumb_png"] = _png(thumb, "RGBA")
    return out


def isolate(working_png: bytes) -> dict[str, Any]:
    pixels = load_working(working_png)
    return _mask_result(pixels, seg.auto_segment(pixels))


def refine(
    working_png: bytes,
    base_mask_png: bytes | None,
    rect: Mapping[str, int] | None,
    strokes: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """The owner's correction: a frame and brush strokes, in working-image pixels."""
    pixels = load_working(working_png)
    base_mask = None if base_mask_png is None else load_mask(base_mask_png)
    r = (
        None
        if rect is None
        else seg.Rect(**{k: int(rect[k]) for k in ("x", "y", "width", "height")})
    )
    s = [
        seg.Stroke(
            mode=st["mode"],
            width=int(st["width"]),
            points=[(float(x), float(y)) for x, y in st["points"]],
        )
        for st in strokes
    ]
    return _mask_result(pixels, seg.refine_segment(pixels, base_mask, r, s))


def analyse(
    working_png: bytes,
    mask_png: bytes,
    overrides: Mapping[str, Mapping[str, Any] | None] | None = None,
) -> list[dict[str, Any]]:
    """Every registered analyzer, in dependency order, on a confirmed mask (pipeline.py).
    `overrides[name]` are the owner's parameters for that analyzer (e.g. a chosen k)."""
    pixels = load_working(working_png)
    mask = load_mask(mask_png)
    upstream: dict[str, base.Upstream] = {}
    out: list[dict[str, Any]] = []
    for n, analyzer in enumerate(base.ordered()):
        owner = dict((overrides or {}).get(analyzer.name) or {})
        params = base.resolve_params(analyzer, owner)
        missing = next((d for d in analyzer.requires if d not in upstream), None)
        if missing is not None:
            measured = base.Measured(
                status="failed",
                params=params,
                duration_ms=0,
                failure_reason=f"needs a {missing} result, which failed",
            )
        else:
            measured = analyzer.run(base.ItemContext(pixels, mask, upstream), params)
        values = measured.values
        if measured.status == "ok" and values is not None:
            upstream[analyzer.name] = base.Upstream(n + 1, analyzer.version, values)
        out.append(
            {
                "analyzer": analyzer.name,
                "version": analyzer.version,
                "params": measured.params,
                "params_hash": base.params_hash(params),
                "overrides": owner or None,
                "status": measured.status,
                "failure_reason": measured.failure_reason,
                "values": values,
                "summary": None if values is None else analyzer.summarise(values),
                "duration_ms": measured.duration_ms,
                "artefacts": {
                    k: _png(v, "L" if v.ndim == 2 else "RGB") for k, v in measured.artefacts.items()
                },
            }
        )
    return out


def piece(
    record: Mapping[str, Any],
    colour: Mapping[str, Any],
    structure: Mapping[str, Any],
    texture: Mapping[str, Any],
    print_intensity: float | None = None,
) -> dict[str, Any]:
    """A one-photograph piece for the rule engine (outfits.gather with features v2 of one
    photograph): record fields, the colour clusters and the texture scalars."""
    return {
        "item_id": int(record["item_id"]),
        "name": record.get("name"),
        "type": record.get("type"),
        "category": record.get("category"),
        "print_family": record.get("print_family"),
        "palette": [[list(lab), share] for lab, share in palette_of(colour)],
        "hexes": list(hexes_of(colour)),
        "metrics": {**texture_features(structure, texture), "print_intensity": print_intensity},
    }


def _pieces(pieces: Sequence[Mapping[str, Any]]) -> list[eng.Piece]:
    return [
        eng.Piece(
            item_id=int(p["item_id"]),
            name=p.get("name"),
            type=p["type"],
            category=p.get("category"),
            print_family=p.get("print_family"),
            palette=tuple(
                ((float(lum), float(a), float(b)), float(s)) for (lum, a, b), s in p["palette"]
            ),
            hexes=tuple(p.get("hexes") or ()),
            metrics=dict(p.get("metrics") or {}),
        )
        for p in pieces
        if p.get("type")  # outfits.gather: a piece without a recorded type is excluded
    ]


def _explained(pool: Sequence[eng.Piece], outfit: Mapping[str, Any]) -> list[dict[str, Any]]:
    by_id = {p.item_id: p for p in pool}
    return [line.as_dict() for line in explain(by_id, outfit["item_ids"], outfit["trace"])]


def default_rules() -> str:
    return default_yaml()


def recommend(pieces: Sequence[Mapping[str, Any]], rules_yaml: str | None = None) -> dict[str, Any]:
    """Ranked outfits with their trace and explanation (RulesInvalid if the rules do not
    validate)."""
    pool = _pieces(pieces)
    result = eng.recommend(parse(rules_yaml or default_yaml()), pool)
    for o in result["outfits"]:
        o["explanation"] = _explained(pool, o)
    return result


def evaluate(
    pieces: Sequence[Mapping[str, Any]], item_ids: Sequence[int], rules_yaml: str | None = None
) -> dict[str, Any]:
    """One chosen set of pieces, with the same rules (ValueError if one is not in the pool)."""
    pool = _pieces(pieces)
    result = eng.evaluate_set(parse(rules_yaml or default_yaml()), pool, item_ids)
    result["explanation"] = _explained(pool, result)
    return result
