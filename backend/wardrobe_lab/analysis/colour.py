"""`colour.kmeans_lab`: dominant colours of the isolated item (ARCHITECTURE.md, "Colour").

1. Erode the mask by 3 px, so edge halos (backdrop blended into the outline) don't count.
2. Convert every item pixel to CIELAB (D65).
3. Fit K-means on a seeded subsample of up to 20,000 pixels. k is chosen by the mean
   silhouette score over k = 2…8 on a seeded 5,000-pixel sample: the largest k scoring
   within 5 % of the best (a small accent colour should not be folded into the ground
   for a negligible score difference). Or the owner sets k.
4. Assign every item pixel to its nearest centre; centres are recomputed as the mean
   of all assigned pixels.
5. Merge clusters that are one colour, and record each merge: centres closer than
   ΔE₀₀ 3, or no gap between them (`gap_ratio`; noise or shading that K-means cut in
   two). The no-gap test sees colour only, so it cannot tell shading from a soft-edged
   two-tone print of one hue (dark rosettes on a tan fur): when the owner sets k, only
   the ΔE₀₀ 3 merge applies (v1.1.0; in v1.0.0 the no-gap merge undid the owner's k).
   Order by share.
6. Report HEX, sRGB, CIELAB, share and the nearest named colour (CIEDE2000) for each
   cluster, an 8×8×8 CIELAB histogram, a seeded sample of pixels with their cluster,
   and a low-resolution label map (for the Studio animation).
"""

from __future__ import annotations

import time
import warnings
from collections.abc import Mapping
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray
from sklearn.cluster import KMeans  # type: ignore[import-untyped]
from sklearn.exceptions import ConvergenceWarning  # type: ignore[import-untyped]
from sklearn.metrics import silhouette_score  # type: ignore[import-untyped]

from wardrobe_lab.analysis.base import ItemContext, Measured, register
from wardrobe_lab.analysis.colour_names import NAMED_COLOURS, TABLE_NAME
from wardrobe_lab.analysis.colour_space import (
    delta_e00,
    hex_from_srgb,
    lab_from_srgb,
    srgb_from_hex,
    srgb_from_lab,
)

OUTSIDE = 255  # label-map value for pixels outside the (eroded) item

_NAME_LAB = lab_from_srgb(np.array([srgb_from_hex(h) for _, h in NAMED_COLOURS]))


def _r(x: float, nd: int = 4) -> float:
    return float(round(float(x), nd))


def nearest_name(lab: NDArray[np.float64]) -> tuple[str, str, float]:
    d = delta_e00(_NAME_LAB, lab[None, :])
    i = int(np.argmin(d))
    return NAMED_COLOURS[i][0], NAMED_COLOURS[i][1], float(d[i])


def _erode(mask: NDArray[np.uint8], px: int) -> NDArray[np.uint8]:
    if px <= 0:
        return mask.astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * px + 1, 2 * px + 1))
    return np.asarray(cv2.erode(mask.astype(np.uint8), kernel), dtype=np.uint8)


def _kmeans(points: NDArray[np.float64], k: int, p: Mapping[str, Any]) -> KMeans:
    with warnings.catch_warnings():
        # Fewer distinct colours than k: K-means still returns; the merge step resolves it.
        warnings.simplefilter("ignore", ConvergenceWarning)
        return KMeans(n_clusters=k, n_init=p["n_init"], random_state=p["seed"]).fit(points)


def gap_ratio(a: NDArray[np.float64], b: NDArray[np.float64]) -> float:
    """How empty the space between two clusters is.

    Pixels of both clusters are projected onto the line joining their centres. The
    result is the density midway between the centres divided by the lower of the
    densities at the two centres: near 0 for two separate colours, near or above 1 when
    the "two" clusters are one colour that K-means cut in half (noise, shading).
    """
    ca, cb = a.mean(axis=0), b.mean(axis=0)
    axis = cb - ca
    length = float(np.linalg.norm(axis))
    if length == 0:
        return float("inf")
    t = np.concatenate([a, b]) @ (axis / length)
    t0, t1 = float(ca @ axis / length), float(cb @ axis / length)
    half = length / 10  # density window: a fifth of the distance between the centres

    def density(x: float) -> float:
        return float(np.count_nonzero(np.abs(t - x) <= half))

    low = min(density(t0), density(t1))
    return density((t0 + t1) / 2) / low if low else float("inf")


def _merge(
    labs: list[NDArray[np.float64]],
    counts: list[int],
    points: list[NDArray[np.float64]],
    threshold: float,
    no_gap: float | None,
) -> tuple[list[NDArray[np.float64]], list[int], list[list[int]], list[dict[str, Any]]]:
    """Merge pairs that are one colour, closest first, until none remain.

    A pair merges when its centres are closer than the ΔE₀₀ threshold, or (if `no_gap`
    is set) when there is no gap between them (`gap_ratio` ≥ no_gap).
    """
    members = [[i] for i in range(len(labs))]
    merges: list[dict[str, Any]] = []
    while len(labs) > 1:
        arr = np.array(labs)
        d = delta_e00(arr[:, None, :], arr[None, :, :])
        pairs = sorted(
            (float(d[i, j]), i, j) for i in range(len(labs)) for j in range(i + 1, len(labs))
        )
        chosen = None
        for dist, i, j in pairs:
            if dist < threshold:
                chosen = (i, j, {"reason": "close", "delta_e00": _r(dist, 3)})
                break
            if no_gap is not None and len(points[i]) and len(points[j]):
                ratio = gap_ratio(points[i], points[j])
                if ratio >= no_gap:
                    chosen = (
                        i,
                        j,
                        {"reason": "no_gap", "delta_e00": _r(dist, 3), "gap_ratio": _r(ratio, 3)},
                    )
                    break
        if chosen is None:
            break
        i, j, info = chosen
        merges.append({"colours": [_hex(labs[i]), _hex(labs[j])], **info})
        n = counts[i] + counts[j]
        labs[i] = (labs[i] * counts[i] + labs[j] * counts[j]) / n
        counts[i] = n
        points[i] = np.concatenate([points[i], points[j]])
        members[i] += members[j]
        del labs[j], counts[j], members[j], points[j]
    return labs, counts, members, merges


def _hex(lab: NDArray[np.float64]) -> str:
    rgb, _ = srgb_from_lab(lab)
    return hex_from_srgb(rgb)


class KMeansLab:
    name = "colour.kmeans_lab"
    version = "1.1.0"
    requires: tuple[str, ...] = ()
    summary = (
        "Dominant colours of the isolated item: K-means clustering of its pixels in CIELAB, "
        "k by silhouette score, near-identical clusters merged (ΔE₀₀ < 3)."
    )
    limitations: tuple[str, ...] = (
        "Colours are as photographed: lighting, white balance and camera processing change "
        "them. Without a grey card, compare items from one consistent photo session.",
        "K-means measures how much of each colour there is, not where it is: a spotted "
        "and a striped item with the same colours in the same amounts get the same palette.",
        "Silhouette scoring tends to prefer fewer clusters, so k is the largest within 5 % of "
        "the best score; a colour covering only a few percent can still be absorbed. The "
        "scores for every k are stored, and k can be set by hand.",
        "The no-gap merge sees colour only: a soft-edged print whose two tones share a hue "
        "(dark rosettes on tan fur) looks like shading and is merged to one colour by the "
        "automatic k. The merge is recorded; set k by hand for such prints, and then only "
        "colours under ΔE00 3 merge.",
        "Colour names come from the CSS named-colour list and are approximate; the ΔE₀₀ to "
        "the named colour is shown with each name.",
    )
    default_params: Mapping[str, Any] = {
        "erode_px": 3,
        "min_pixels": 500,
        "max_fit_pixels": 20_000,
        "silhouette_sample": 5_000,
        "k_min": 2,
        "k_max": 8,
        "k": None,
        "silhouette_tolerance": 0.05,
        "n_init": 10,
        "merge_delta_e00": 3.0,
        "merge_no_gap_ratio": 0.75,
        "hist_bins": 8,
        "n_samples": 600,
        "label_map_long_side": 160,
        "names": TABLE_NAME,
        "seed": 42,
    }

    def run(self, ctx: ItemContext, params: Mapping[str, Any]) -> Measured:
        t0 = time.perf_counter()
        p = dict(params)

        def done(**kw: Any) -> Measured:
            return Measured(params=p, duration_ms=round((time.perf_counter() - t0) * 1000), **kw)

        if p["names"] != TABLE_NAME:
            raise ValueError(f"unknown colour-name table {p['names']!r}")
        mask = _erode(ctx.mask, int(p["erode_px"]))
        ys, xs = np.nonzero(mask)
        n = int(ys.size)
        if n < p["min_pixels"]:
            return done(
                status="failed",
                failure_reason=(
                    f"too few item pixels to measure colour ({n} after a {p['erode_px']} px "
                    f"edge erosion; at least {p['min_pixels']} needed)"
                ),
            )
        lab = lab_from_srgb(ctx.pixels[ys, xs])
        rng = np.random.default_rng(p["seed"])
        fit_idx = np.sort(rng.choice(n, size=min(n, p["max_fit_pixels"]), replace=False))
        fit = lab[fit_idx]
        distinct = len(np.unique(np.round(fit, 3), axis=0))

        silhouette: dict[str, float] = {}
        models: dict[int, KMeans] = {}
        if p["k"] is not None:
            k = int(p["k"])
            if not 1 <= k <= 12:
                raise ValueError("k must be between 1 and 12")
            k = min(k, distinct)
            k_method = "owner"
            models[k] = _kmeans(fit, k, p)
        elif distinct < 2:
            k, k_method = 1, "uniform"
            models[1] = _kmeans(fit, 1, p)
        else:
            size = min(len(fit), p["silhouette_sample"])
            sample = fit[np.sort(rng.choice(len(fit), size=size, replace=False))]
            scores: dict[int, float] = {}
            for kk in range(p["k_min"], min(p["k_max"], distinct) + 1):
                model = _kmeans(fit, kk, p)
                models[kk] = model
                labels = model.predict(sample)
                if len(np.unique(labels)) < 2:
                    continue
                scores[kk] = float(silhouette_score(sample, labels))
                silhouette[str(kk)] = _r(scores[kk])
            if scores:
                # Scores a few hundredths apart are not a real preference, and small accent
                # colours matter in prints: take the largest k within the tolerance of the best.
                floor = max(scores.values()) * (1 - p["silhouette_tolerance"])
                k = max(kk for kk, sc in scores.items() if sc >= floor)
            else:
                k = min(models)
            k_method = "silhouette"

        assigned = models[k].predict(lab)
        present = [c for c in range(k) if (assigned == c).any()]
        labs = [lab[assigned == c].mean(axis=0) for c in present]
        counts = [int((assigned == c).sum()) for c in present]
        k_fitted = len(labs)
        fit_assigned = assigned[fit_idx]
        points = [fit[fit_assigned == c] for c in present]
        # The owner has judged the colours distinct: only identical colours merge then.
        no_gap = None if k_method == "owner" else p["merge_no_gap_ratio"]
        labs, counts, members, merges = _merge(
            labs,
            counts,
            points,
            float(p["merge_delta_e00"]),
            None if no_gap is None else float(no_gap),
        )

        order = sorted(range(len(labs)), key=lambda i: (-counts[i], tuple(labs[i])))
        remap = np.full(k, -1, dtype=np.int64)
        for new, i in enumerate(order):
            for m in members[i]:
                remap[present[m]] = new
        final = remap[assigned]

        clusters = []
        for new, i in enumerate(order):
            c_lab = labs[i]
            rgb, oog = srgb_from_lab(c_lab)
            name, name_hex, name_de = nearest_name(c_lab)
            member_fit = lab[fit_idx][final[fit_idx] == new]
            spread = (
                float(np.median(delta_e00(member_fit, c_lab[None, :]))) if len(member_fit) else 0.0
            )
            clusters.append(
                {
                    "role": "ground" if new == 0 else "print",
                    "hex": hex_from_srgb(rgb),
                    "srgb": [int(v) for v in rgb],
                    "lab": [_r(v, 3) for v in c_lab],
                    "out_of_gamut": bool(oog),
                    "share": counts[i] / n,
                    "pixel_count": counts[i],
                    "spread_delta_e00": _r(spread, 3),
                    "name": name,
                    "name_hex": name_hex,
                    "name_delta_e00": _r(name_de, 3),
                }
            )

        bins = int(p["hist_bins"])
        edges = [np.linspace(0, 100, bins + 1), *(np.linspace(-128, 128, bins + 1),) * 2]
        hist, _ = np.histogramdd(lab, bins=edges)
        flat = hist.ravel() / n
        histogram = [[int(i), _r(flat[i], 6)] for i in np.flatnonzero(flat)]

        s_idx = np.sort(rng.choice(n, size=min(n, p["n_samples"]), replace=False))
        samples = [
            [int(xs[i]), int(ys[i]), int(final[i]), *(_r(v, 1) for v in lab[i])] for i in s_idx
        ]

        h, w = mask.shape
        label_img = np.full((h, w), OUTSIDE, dtype=np.uint8)
        label_img[ys, xs] = final.astype(np.uint8)
        scale = min(1.0, p["label_map_long_side"] / max(h, w))
        size = (max(1, round(w * scale)), max(1, round(h * scale)))
        label_map = np.asarray(
            cv2.resize(label_img, size, interpolation=cv2.INTER_NEAREST), dtype=np.uint8
        )

        values = {
            "n_pixels": n,
            "k": len(clusters),
            "k_fitted": k_fitted,
            "k_method": k_method,
            "silhouette": silhouette,
            "merges": merges,
            "clusters": clusters,
            "ground_index": 0,
            "histogram": {
                "bins": bins,
                "ranges": {"L": [0, 100], "a": [-128, 128], "b": [-128, 128]},
                "nonzero": histogram,
            },
            "samples": {"columns": ["x", "y", "cluster", "L", "a", "b"], "rows": samples},
        }
        return done(status="ok", values=values, artefacts={"labels": label_map})

    def summarise(self, values: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "k": values["k"],
            "palette": [
                {"hex": c["hex"], "share": c["share"], "name": c["name"]}
                for c in values["clusters"]
            ],
        }


KMEANS_LAB = register(KMeansLab())
