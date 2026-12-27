"""Per-specimen features from stored analysis values: the palette (pooled over several
photographs) and the texture scalars. Pure functions with no database, so the browser build
(wardrobe_lab.browser) uses exactly what the server does. Moved here from
services/similarity.py, which still re-exports them; behaviour unchanged."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np

from wardrobe_lab.analysis.colour_space import delta_e00, hex_from_srgb, srgb_from_lab

SHARED_DELTA_E00 = 5.0  # palette colours this close count as shared
# Colours of different photographs of one specimen this close are pooled as one colour.
# No new threshold: the same distance at which two palettes already count a colour as
# shared (SHARED_DELTA_E00), a stated choice rather than a measured one.
POOL_DELTA_E00 = SHARED_DELTA_E00

Palette = tuple[tuple[tuple[float, float, float], float], ...]  # ((L, a, b), share)


def texture_features(
    structure: Mapping[str, Any], texture: Mapping[str, Any]
) -> dict[str, float | None]:
    """The eight texture scalars, plus the high-frequency share, from full `print.structure`
    and `texture.glcm_fft` values. None: not measurable on this garment (never 0)."""
    motifs = structure["motifs"]
    diameter = motifs.get("diameter_median_px") or 0.0  # no motifs: print scale 0
    fft = texture["fft"]
    hf, hf_rms = fft["high_freq_share"], fft.get("high_freq_rms")
    return {
        "edge_density": float(structure["edges"]["density"]),
        "motif_density": float(motifs["density_per_10k"]),
        "print_scale": math.log1p(float(diameter)),
        "contrast_rms": float(structure["contrast"]["rms"]),
        "entropy_bits": float(texture["entropy_bits"]),
        "glcm_contrast": float(texture["glcm"]["mean"]["contrast"]),
        "glcm_homogeneity": float(texture["glcm"]["mean"]["homogeneity"]),
        "high_freq_rms": None if hf_rms is None else float(hf_rms),
        # Not a similarity feature (v1.1); kept for styling rules that name it.
        "high_freq_share": None if hf is None else float(hf),
    }


def palette_of(colour: Mapping[str, Any]) -> tuple[tuple[tuple[float, float, float], float], ...]:
    return tuple(
        ((float(c["lab"][0]), float(c["lab"][1]), float(c["lab"][2])), float(c["share"]))
        for c in colour["clusters"]
    )


def hexes_of(colour: Mapping[str, Any]) -> tuple[str, ...]:
    return tuple(str(c["hex"]) for c in colour["clusters"])


def aggregate_palette(
    views: Sequence[Mapping[str, Any]],
) -> tuple[Palette, tuple[str, ...]]:
    """One palette from the colour results of several photographs of a specimen.

    Rule (features v2): every cluster carries its pixel count, so a photograph weighs by
    the isolated area the colour method measured on it. Clusters are taken largest pixel
    count first (ties: photograph order, then cluster order); each joins the nearest pooled
    colour within POOL_DELTA_E00 (CIEDE2000) that holds no cluster of the same photograph
    yet, else starts a new pooled colour. A pooled colour's centre is the pixel-weighted
    mean of its clusters' CIELAB centres; its share is its pixel count over all pixels.
    Pooled colours are ordered by share, largest first, so the ground is the largest.
    Clusters of one photograph are never pooled with each other: the colour method has
    already decided they are different colours. One photograph passes through unchanged.
    """
    if len(views) == 1:
        return palette_of(views[0]), hexes_of(views[0])
    clusters = [
        (int(c["pixel_count"]), v, i, np.array(c["lab"], np.float64), str(c["hex"]))
        for v, values in enumerate(views)
        for i, c in enumerate(values["clusters"])
    ]
    clusters.sort(key=lambda c: (-c[0], c[1], c[2]))
    pooled: list[dict[str, Any]] = []
    for count, v, _, lab, hx in clusters:
        best, best_de = None, POOL_DELTA_E00
        for p in pooled:
            if v in p["views"]:
                continue
            de = float(delta_e00(lab, p["lab"]))
            if de <= best_de:
                best, best_de = p, de
        if best is None:
            pooled.append({"count": count, "lab": lab, "views": {v}, "hexes": [hx]})
        else:
            total = best["count"] + count
            best["lab"] = (best["lab"] * best["count"] + lab * count) / total
            best["count"] = total
            best["views"].add(v)
            best["hexes"].append(hx)
    total = sum(p["count"] for p in pooled)
    pooled.sort(key=lambda p: -p["count"])
    palette: list[tuple[tuple[float, float, float], float]] = []
    hexes: list[str] = []
    for p in pooled:
        centre = (float(p["lab"][0]), float(p["lab"][1]), float(p["lab"][2]))
        palette.append((centre, p["count"] / total))
        if len(p["hexes"]) == 1:
            hexes.append(p["hexes"][0])
        else:
            rgb, _ = srgb_from_lab(np.array(p["lab"], np.float64))
            hexes.append(hex_from_srgb(rgb))
    return tuple(palette), tuple(hexes)
