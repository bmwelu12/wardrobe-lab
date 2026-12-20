"""Collection-level print figures: per-metric distributions and the Print Intensity Index.

Print Intensity Index (REQUIREMENTS R4.5): for each component metric, every specimen's
value becomes a z-score within the collection, z = (x − mean) / sd with the population
standard deviation of the specimens measured. The index is the weighted mean of a
specimen's z-scores, Σ wᵢ·zᵢ / Σ wᵢ (equal weights by default). It is relative: it ranks
specimens against this collection only, and changes when the collection changes.
Specimens missing any component with a non-zero weight get no index.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

# (key in the print summary, label, unit, source analyzer)
INDEX_METRICS: tuple[tuple[str, str, str, str], ...] = (
    ("edge_density", "Edge density", "edge px ÷ item px", "print.structure"),
    ("motif_density", "Motif density", "motifs per 10,000 px", "print.structure"),
    ("contrast_rms", "RMS contrast", "sd(L*) ÷ 100", "print.structure"),
    ("entropy_bits", "L* entropy", "bits", "texture.glcm_fft"),
    ("glcm_contrast", "GLCM contrast", "levels²", "texture.glcm_fft"),
    ("high_freq_share", "High-frequency energy", "share above 0.1 cycles/px", "texture.glcm_fft"),
)
METRIC_KEYS = tuple(m[0] for m in INDEX_METRICS)
MIN_N = 3


@dataclass
class Row:
    item_id: int
    values: dict[str, float | None]


def index(rows: Sequence[Row], weights: Mapping[str, float]) -> dict[str, Any]:
    unknown = set(weights) - set(METRIC_KEYS)
    if unknown:
        raise ValueError(f"unknown index metrics: {sorted(unknown)}")
    w = {k: float(weights.get(k, 1.0)) for k in METRIC_KEYS}
    if any(v < 0 for v in w.values()):
        raise ValueError("weights cannot be negative")
    active = [k for k in METRIC_KEYS if w[k] > 0]
    if not active:
        raise ValueError("at least one weight must be above zero")
    stats: dict[str, dict[str, Any]] = {}
    for key in METRIC_KEYS:
        xs = np.array([r.values[key] for r in rows if r.values.get(key) is not None], float)
        stats[key] = {
            "n": int(xs.size),
            "mean": float(xs.mean()) if xs.size else None,
            "sd": float(xs.std()) if xs.size else None,
        }
    complete = [r for r in rows if all(r.values.get(k) is not None for k in active)]
    enough = len(complete) >= MIN_N
    out_rows: list[dict[str, Any]] = []
    for r in rows:
        z: dict[str, float | None] = {}
        for key in METRIC_KEYS:
            x, s = r.values.get(key), stats[key]
            if x is None or s["mean"] is None:
                z[key] = None
            elif not s["sd"]:
                z[key] = 0.0
            else:
                z[key] = (x - s["mean"]) / s["sd"]
        value: float | None = None
        if enough and r in complete:
            total = sum(w[k] * float(z[k] or 0.0) for k in active)
            value = total / sum(w[k] for k in active)
        out_rows.append({"item_id": r.item_id, "values": r.values, "z": z, "index": value})
    ranked = sorted(
        (row for row in out_rows if row["index"] is not None), key=lambda x: -x["index"]
    )
    for rank, row in enumerate(ranked, start=1):
        row["rank"] = rank
    terms = " + ".join(f"{w[k]:g}·z({k})" for k in active)
    return {
        "weights": w,
        "metrics": [
            {"key": k, "label": label, "unit": unit, "analyzer": src, **stats[k]}
            for k, label, unit, src in INDEX_METRICS
        ],
        "n": len(complete),
        "min_n": MIN_N,
        "formula": (
            f"PII = ({terms}) ÷ {sum(w[k] for k in active):g}; "
            "z = (x − mean) ÷ sd within the collection"
        ),
        "rows": out_rows,
    }
