"""`print.structure`: density, scale and contrast of the print (ARCHITECTURE.md, "Print structure").

Needs the item's colour result on the same mask (`colour.kmeans_lab`): its ground cluster
(the largest) is the ground; every other cluster is print.

1. Print layer: each item pixel (mask eroded by 3 px) is assigned to the nearest colour
   centre in CIELAB, the rule K-means itself uses. Pixels not assigned to the ground form
   the print layer.
2. Motifs: connected components of the print layer (8-connectivity). Components smaller
   than 0.01 % of the item's pixels are discarded as noise. Motif density is components
   per 10,000 item pixels; motif size is the median and interquartile range of their areas.
3. Edge density: Canny on L* (scaled to 0–255, Gaussian σ = 1, L2 gradient) with fixed
   thresholds, so items are comparable; edge pixels ÷ item pixels, inside the mask eroded
   by 5 px so the outline itself never counts.
4. Contrast: RMS contrast of L* (standard deviation ÷ 100), Michelson contrast between the
   5th and 95th percentiles of L*, and ΔE₀₀ between the ground and the darkest print colour.
"""

from __future__ import annotations

import time
from collections.abc import Mapping
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray

from wardrobe_lab.analysis.base import ItemContext, Measured, register
from wardrobe_lab.analysis.colour_space import delta_e00, lab_from_srgb
from wardrobe_lab.analysis.texture import erode, lightness

COLOUR = "colour.kmeans_lab"


def _r(x: float | None, nd: int = 4) -> float | None:
    return None if x is None else float(round(float(x), nd))


def edge_map(
    l_star: NDArray[np.float64], low: float, high: float, sigma: float
) -> NDArray[np.bool_]:
    img: NDArray[np.uint8] = np.clip(np.rint(l_star * 2.55), 0, 255).astype(np.uint8)
    if sigma > 0:
        img = np.asarray(cv2.GaussianBlur(img, (0, 0), sigma), dtype=np.uint8)
    return np.asarray(cv2.Canny(img, low, high, L2gradient=True)) > 0


def nearest_centre(lab: NDArray[np.float64], centres: NDArray[np.float64]) -> NDArray[np.int64]:
    d = ((lab[:, None, :] - centres[None, :, :]) ** 2).sum(axis=2)
    return np.asarray(np.argmin(d, axis=1), dtype=np.int64)


class PrintStructure:
    name = "print.structure"
    version = "1.0.0"
    requires: tuple[str, ...] = (COLOUR,)
    summary = (
        "Print density, scale and contrast: the print layer is every pixel not in the ground "
        "colour (from the colour result); motifs are its connected pieces (count per 10,000 "
        "item pixels, median size); edges from Canny on lightness with fixed thresholds; "
        "RMS and Michelson contrast of L*, and ΔE₀₀ between ground and darkest print colour."
    )
    limitations: tuple[str, ...] = (
        "Depends on the colour result: if the ground and print colours were merged, or k was "
        "set too low, the print layer is incomplete. Check § 3 first.",
        "Motifs that touch or overlap count as one; a rosette (ring and centre) counts as one "
        "motif, which is intended.",
        "Sizes are in pixels at the working scale (long side 1024 px): an item photographed "
        "from further away has smaller, denser motifs. Photograph items at a similar distance.",
        "Folds, seams, logos and labels add edges and motifs.",
    )
    default_params: Mapping[str, Any] = {
        "erode_px": 3,
        "edge_erode_px": 5,
        "min_pixels": 500,
        "canny_low": 30,
        "canny_high": 60,
        "blur_sigma": 1.0,
        "min_motif_share": 0.0001,
        "max_motifs_stored": 1500,
    }

    def run(self, ctx: ItemContext, params: Mapping[str, Any]) -> Measured:
        t0 = time.perf_counter()
        p = dict(params)

        def done(**kw: Any) -> Measured:
            return Measured(params=p, duration_ms=round((time.perf_counter() - t0) * 1000), **kw)

        colour = ctx.upstream.get(COLOUR)
        if colour is None:
            raise ValueError(f"{self.name} needs the {COLOUR} result")
        valid = erode(ctx.mask, int(p["erode_px"]))
        n = int(valid.sum())
        if n < p["min_pixels"]:
            return done(
                status="failed",
                failure_reason=(
                    f"too few item pixels to measure the print ({n}; "
                    f"at least {p['min_pixels']} needed)"
                ),
            )
        clusters = list(colour.values["clusters"])
        g = next((i for i, c in enumerate(clusters) if c.get("role") == "ground"), 0)
        clusters = [clusters[g], *clusters[:g], *clusters[g + 1 :]]  # ground first
        centres = np.array([c["lab"] for c in clusters], dtype=float)
        ys, xs = np.nonzero(valid)
        lab = lab_from_srgb(ctx.pixels[ys, xs])
        labels = nearest_centre(lab, centres) if len(centres) > 1 else np.zeros(n, np.int64)
        layer = np.zeros(valid.shape, np.uint8)
        layer[ys[labels != 0], xs[labels != 0]] = 1
        print_share = float((labels != 0).mean())

        # Motifs
        _, _, stats, cents = cv2.connectedComponentsWithStats(layer, connectivity=8)
        min_area = max(1, int(np.ceil(p["min_motif_share"] * n)))
        areas = np.asarray(stats)[1:, int(cv2.CC_STAT_AREA)]
        cents = np.asarray(cents)
        keep = np.nonzero(areas >= min_area)[0]
        kept_areas = areas[keep].astype(float)
        discarded = int(len(areas) - len(keep))
        motifs: list[list[float]] = sorted(
            (
                [round(float(cents[i + 1][0]), 1), round(float(cents[i + 1][1]), 1), int(areas[i])]
                for i in keep.tolist()
            ),
            key=lambda m: (-m[2], m[0], m[1]),
        )
        n_motifs = len(keep)
        if n_motifs:
            q25, med, q75 = (float(v) for v in np.percentile(kept_areas, [25, 50, 75]))
        else:
            q25 = med = q75 = None  # type: ignore[assignment]

        # Edges
        l_star = lightness(ctx.pixels)
        edges = edge_map(
            l_star, float(p["canny_low"]), float(p["canny_high"]), float(p["blur_sigma"])
        )
        inner = erode(ctx.mask, int(p["edge_erode_px"]))
        n_inner = int(inner.sum())
        edge_px = int((edges & inner).sum())

        # Contrast
        lv = l_star[valid]
        p5, p95 = (float(v) for v in np.percentile(lv, [5, 95]))
        michelson = (p95 - p5) / (p95 + p5) if p95 + p5 > 0 else 0.0
        darkest = None
        if len(clusters) > 1:
            j = 1 + int(np.argmin(centres[1:, 0]))
            darkest = {
                "cluster": j,
                "hex": clusters[j]["hex"],
                "delta_e00": _r(float(delta_e00(centres[0][None, :], centres[j][None, :])[0]), 2),
            }

        edge_img = np.where(edges & inner, 255, 0).astype(np.uint8)
        layer_img = (layer * 255).astype(np.uint8)
        return done(
            status="ok",
            values={
                "n_pixels": n,
                "ground": {"cluster": 0, "hex": clusters[0]["hex"]},
                "print_share": _r(print_share),
                "motifs": {
                    "count": n_motifs,
                    "density_per_10k": _r(n_motifs / n * 10_000, 3),
                    "min_area_px": min_area,
                    "discarded": discarded,
                    "area_median_px": _r(med, 1),
                    "area_q25_px": _r(q25, 1),
                    "area_q75_px": _r(q75, 1),
                    "diameter_median_px": None if med is None else _r(2 * np.sqrt(med / np.pi), 1),
                    "columns": ["x", "y", "area"],
                    "rows": motifs[: int(p["max_motifs_stored"])],
                },
                "edges": {
                    "pixels": edge_px,
                    "area_px": n_inner,
                    "density": _r(edge_px / n_inner if n_inner else 0.0),
                },
                "contrast": {
                    "rms": _r(float(lv.std()) / 100.0),
                    "michelson": _r(michelson),
                    "l_p5": _r(p5, 2),
                    "l_p95": _r(p95, 2),
                    "ground_darkest_print": darkest,
                },
            },
            artefacts={"edges": edge_img, "print_layer": layer_img},
        )

    def summarise(self, values: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "edge_density": values["edges"]["density"],
            "motif_count": values["motifs"]["count"],
            "motif_density": values["motifs"]["density_per_10k"],
            "motif_area_median": values["motifs"]["area_median_px"],
            "contrast_rms": values["contrast"]["rms"],
            "michelson": values["contrast"]["michelson"],
        }


PRINT_STRUCTURE = register(PrintStructure())
