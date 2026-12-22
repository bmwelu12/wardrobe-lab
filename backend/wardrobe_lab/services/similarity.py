"""Collection similarity: features v2 and similarity v1.2 (ARCHITECTURE.md, "Features and
similarity"; REQUIREMENTS §5).

features v2, per specimen, read from the current stored results of its photographs (each at
the analyzer's current version; a photograph measured with an older version leaves the
specimen out until `remeasure`). Which photographs, by kind: services/views.py.
  - palette: the colour clusters (CIELAB centre and share) of `colour.kmeans_lab` on the
    full views (front and back), pooled by pixel count (aggregate_palette);
  - texture: eight print and texture scalars (TEXTURE_FEATURES) from the print photograph
    (the detail, else the front), standardised within the collection (z = (x − mean) ÷ sd,
    population sd; sd = 0 gives z = 0). The scaler is stored with the snapshot.

A specimen with one photograph has exactly the features v1.2 gave it. v1.1 replaced the
high-frequency share with the high-frequency energy (RMS L*) of texture.glcm_fft 1.1.

features v1.2: a value the analyzer could not measure (the frequency measures need a square
of at least `fft_min_side` px inside the garment, which a narrow or small garment may not
have) stays missing. v1.1 put 0 in its place, which reads as "no high-frequency energy at
all", i.e. a perfectly plain garment. The scaler's mean and sd use measured values only.

similarity v1.1, per pair (a, b):
  - palette distance: Earth Mover's Distance between the two palettes, shares as mass,
    CIEDE2000 as ground distance (`cv2.EMD`). Units: ΔE00. It is the average colour
    difference the cheapest "repainting" of one palette into the other has to make.
  - texture distance: Euclidean distance between the standardised texture vectors. With a
    value missing on either side (v1.2), over the K' features both have, scaled by
    √(K ÷ K') so it stays on the scale of the full K features (pro-rated distance).
  - each distance is divided by its largest value in the snapshot, so the most different
    pair scores 1 on it; similarity = 1 − (w_p · d_palette_norm + w_t · d_texture_norm)
    ÷ (w_p + w_t). Default w_p = 0.6, w_t = 0.4.
Similarity is relative to the collection: adding a specimen can change every score.

Near-duplicates: pairs at or above a threshold; by default Q3 + 1.5 × IQR of all pair
similarities (a Tukey outlier fence), or a value the owner sets. On small collections the
fence can be 1 or more, so no pair could ever be flagged; then (v1.1) the threshold is the
95th percentile of the pair similarities instead (linear interpolation), and the rule used
is stored with the threshold.
Order: average-linkage hierarchical clustering on 1 − similarity, optimal leaf order.
Map: principal coordinates (classical MDS, i.e. PCA on the distance matrix 1 − similarity),
two axes; deterministic, no random seed involved.
"""

from __future__ import annotations

import hashlib
import json
import math
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import cv2
import numpy as np
from numpy.typing import NDArray
from scipy.cluster.hierarchy import leaves_list, linkage, optimal_leaf_ordering
from scipy.spatial.distance import squareform
from sqlalchemy import select
from sqlalchemy.orm import Session

from wardrobe_lab.analysis.base import REGISTRY
from wardrobe_lab.analysis.colour_space import delta_e00, hex_from_srgb, srgb_from_lab
from wardrobe_lab.services import views
from wardrobe_lab.storage import stored_once
from wardrobe_lab.storage.models import AnalysisResult, CollectionSnapshot, Item, Photo

FEATURES_VERSION = "2.0.0"
# features v2 of specimens with one photograph each are exactly features v1.2, so such a
# collection keeps the version, fingerprints and snapshots it had (features_version()).
SINGLE_PHOTO_FEATURES_VERSION = "1.2.0"
SIMILARITY_VERSION = "1.2.0"
FALLBACK_PERCENTILE = 95.0
DEFAULT_WEIGHTS: dict[str, float] = {"palette": 0.6, "texture": 0.4}
MIN_N = 3
SHARED_DELTA_E00 = 5.0  # palette colours this close count as shared
# Colours of different photographs of one specimen this close are pooled as one colour.
# No new threshold: the same distance at which two palettes already count a colour as
# shared (SHARED_DELTA_E00), a stated choice rather than a measured one.
POOL_DELTA_E00 = SHARED_DELTA_E00
NEIGHBOURS = 5

# (key, label, unit, source analyzer)
TEXTURE_FEATURES: tuple[tuple[str, str, str, str], ...] = (
    # Scale-dependent: counted in pixels at the photograph's scale, so they change with
    # camera distance (ARCHITECTURE.md, "Measurement limits").
    ("edge_density", "Edge density", "edge px ÷ item px, at photo scale", "print.structure"),
    ("motif_density", "Motif density", "per 10,000 px, at photo scale", "print.structure"),
    ("print_scale", "Print scale", "ln(1 + median motif ⌀ px), at photo scale", "print.structure"),
    ("contrast_rms", "RMS contrast", "sd(L*) ÷ 100", "print.structure"),
    ("entropy_bits", "L* entropy", "bits", "texture.glcm_fft"),
    ("glcm_contrast", "GLCM contrast", "levels²", "texture.glcm_fft"),
    ("glcm_homogeneity", "GLCM homogeneity", "0–1", "texture.glcm_fft"),
    ("high_freq_rms", "High-frequency energy", "RMS L* above 0.1 cycles/px", "texture.glcm_fft"),
)
TEXTURE_KEYS = tuple(f[0] for f in TEXTURE_FEATURES)


Palette = tuple[tuple[tuple[float, float, float], float], ...]  # ((L, a, b), share)


@dataclass(frozen=True)
class Specimen:
    """The features of one specimen, with the ids of the results and photographs they came
    from. `colour_result` is the first colour photograph's result; `colour_results` lists
    every one pooled into the palette (one for a single photograph)."""

    item_id: int
    colour_result: int
    print_result: int
    texture_result: int
    palette: Palette
    texture: Mapping[str, float | None]
    hexes: tuple[str, ...] = ()
    colour_results: tuple[int, ...] = ()
    colour_photos: tuple[int, ...] = ()
    print_photo: int | None = None

    @property
    def colours(self) -> tuple[int, ...]:
        return self.colour_results or (self.colour_result,)

    @property
    def key(self) -> tuple[Any, ...]:
        """What identifies these features: the item and every result they read."""
        return (self.item_id, self.colours, self.print_result, self.texture_result)

    @property
    def inputs(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "item": self.item_id,
            "colour": self.colour_result,
            "print": self.print_result,
            "texture": self.texture_result,
        }
        if len(self.colours) > 1 or self.colour_photos:
            out["colours"] = list(self.colours)
            out["photos"] = {"colour": list(self.colour_photos), "print": self.print_photo}
        return out


def input_key(row: Mapping[str, Any]) -> tuple[Any, ...]:
    """`Specimen.key` of a stored snapshot input (snapshots before features v2 hold one
    colour result per specimen)."""
    colours = tuple(int(c) for c in row.get("colours") or [row["colour"]])
    return (int(row["item"]), colours, int(row["print"]), int(row["texture"]))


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


# --- palette distance -----------------------------------------------------------------


def palette_emd(
    pa: Sequence[tuple[Sequence[float], float]], pb: Sequence[tuple[Sequence[float], float]]
) -> tuple[float, NDArray[np.float64], NDArray[np.float64]]:
    """EMD in ΔE00 between two palettes; returns (distance, flow matrix, cost matrix).

    Shares are renormalised to sum to 1, so the distance is the mass-weighted mean ΔE00
    of the optimal flow."""
    lab_a = np.array([c for c, _ in pa], np.float64)
    lab_b = np.array([c for c, _ in pb], np.float64)
    wa = np.array([s for _, s in pa], np.float64)
    wb = np.array([s for _, s in pb], np.float64)
    wa, wb = wa / wa.sum(), wb / wb.sum()
    cost = delta_e00(lab_a[:, None, :], lab_b[None, :, :])
    dist, _, flow = cv2.EMD(
        wa.astype(np.float32)[:, None],
        wb.astype(np.float32)[:, None],
        cv2.DIST_USER,
        cost=cost.astype(np.float32),
    )
    return float(dist), np.asarray(flow, np.float64), cost


def shared_colours(
    flow: NDArray[np.float64], cost: NDArray[np.float64], limit: float = SHARED_DELTA_E00
) -> list[dict[str, Any]]:
    """Flows between colours within `limit` ΔE00, largest first."""
    out = [
        {"a": int(i), "b": int(j), "mass": float(flow[i, j]), "delta_e00": float(cost[i, j])}
        for i, j in zip(*np.nonzero(flow > 1e-6), strict=True)
        if cost[i, j] <= limit
    ]
    return sorted(out, key=lambda f: -f["mass"])


# --- collection ---------------------------------------------------------------------


def parse_weights(raw: Mapping[str, float] | None) -> dict[str, float]:
    w = dict(DEFAULT_WEIGHTS)
    for k, v in (raw or {}).items():
        if k not in w:
            raise ValueError(f"unknown similarity weight {k!r}")
        w[k] = float(v)
    if any(v < 0 for v in w.values()):
        raise ValueError("weights cannot be negative")
    if sum(w.values()) <= 0:
        raise ValueError("at least one weight must be above zero")
    return w


def fingerprint(specimens: Sequence[Specimen], weights: Mapping[str, float]) -> str:
    payload = {
        "features": features_version(specimens),
        "similarity": SIMILARITY_VERSION,
        "weights": {k: round(float(weights[k]), 6) for k in sorted(weights)},
        "inputs": sorted(fp_key(s) for s in specimens),
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def features_version(specimens: Sequence[Specimen]) -> str:
    """The features version a set of specimens was computed with: 2.0.0 as soon as one of
    them pools several photographs, else 1.2.0 (the two are identical then)."""
    if any(s.print_photo is not None for s in specimens):
        return FEATURES_VERSION
    return SINGLE_PHOTO_FEATURES_VERSION


def fp_key(s: Specimen) -> list[Any]:
    """A specimen's part of a fingerprint. One colour result is written as before, so
    single-photograph collections keep their fingerprints."""
    colours: Any = s.colours[0] if len(s.colours) == 1 else list(s.colours)
    return [s.item_id, colours, s.print_result, s.texture_result]


def _scaler(specimens: Sequence[Specimen]) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    for key in TEXTURE_KEYS:
        xs = np.array([v for s in specimens if (v := s.texture[key]) is not None], np.float64)
        out[key] = {
            "mean": float(xs.mean()) if xs.size else 0.0,
            "sd": float(xs.std()) if xs.size else 0.0,
            "n": int(xs.size),
        }
    return out


def standardise(
    texture: Mapping[str, float | None], scaler: Mapping[str, Mapping[str, float]]
) -> dict[str, float | None]:
    out: dict[str, float | None] = {}
    for k in TEXTURE_KEYS:
        x = texture[k]
        if x is None:
            out[k] = None
        elif not scaler[k]["sd"]:
            out[k] = 0.0
        else:
            out[k] = (x - scaler[k]["mean"]) / scaler[k]["sd"]
    return out


def texture_distances(z: NDArray[np.float64]) -> NDArray[np.float64]:
    """Pairwise Euclidean distance of standardised vectors (NaN = missing), pro-rated over
    the features both specimens have: √(K ÷ K' · Σ over the K' shared features)."""
    k = z.shape[1]
    have = ~np.isnan(z)
    zz = np.where(have, z, 0.0)
    both = have[:, None, :] & have[None, :, :]
    sq = np.where(both, (zz[:, None, :] - zz[None, :, :]) ** 2, 0.0).sum(-1)
    shared = both.sum(-1)
    with np.errstate(divide="ignore", invalid="ignore"):
        d = np.sqrt(np.where(shared > 0, sq * k / np.maximum(shared, 1), 0.0))
    return np.asarray(d, dtype=np.float64)


def auto_threshold(values: NDArray[np.float64]) -> dict[str, Any]:
    """The Tukey fence Q3 + 1.5 × IQR; when that is ≥ 1 (no pair could reach it), the 95th
    percentile of the pair similarities. `rule` says which: "fence" or "p95"."""
    q1, q3, p95 = (float(x) for x in np.percentile(values, [25, 75, FALLBACK_PERCENTILE]))
    iqr = q3 - q1
    fence = q3 + 1.5 * iqr
    rule = "fence" if fence < 1.0 else "p95"
    return {
        "value": fence if rule == "fence" else p95,
        "rule": rule,
        "fence": fence,
        "p95": p95,
        "q1": q1,
        "q3": q3,
        "iqr": iqr,
    }


def threshold_rule_text(threshold: Mapping[str, Any]) -> str:
    """One line on how the automatic threshold was chosen, for figures and findings."""
    if threshold.get("rule") == "p95":
        return (
            f"95th percentile of pair similarities ({threshold['value']:.3f}); the fence "
            f"Q3 + 1.5 × IQR was {threshold['fence']:.3f}, which no pair can reach"
        )
    return f"Q3 + 1.5 × IQR of pair similarities ({threshold['value']:.3f})"


def _order(dist: NDArray[np.float64]) -> list[int]:
    n = dist.shape[0]
    if n < 3:
        return list(range(n))
    condensed = squareform(dist, checks=False)
    z = linkage(condensed, method="average")
    z = optimal_leaf_ordering(z, condensed)
    return [int(i) for i in leaves_list(z)]


def principal_coordinates(dist: NDArray[np.float64]) -> dict[str, Any]:
    """Classical MDS: double-centre −½D², keep the two largest positive eigenvalues."""
    n = dist.shape[0]
    j = np.eye(n) - np.ones((n, n)) / n
    b = -0.5 * j @ (dist**2) @ j
    vals, vecs = np.linalg.eigh(b)
    idx = np.argsort(vals)[::-1]
    vals, vecs = vals[idx], vecs[:, idx]
    positive = vals[vals > 1e-12]
    total = float(positive.sum()) if positive.size else 0.0
    coords: list[list[float]] = []
    explained: list[float] = []
    for axis in range(2):
        lam = float(vals[axis]) if axis < len(vals) else 0.0
        if lam <= 1e-12:
            coords.append([0.0] * n)
            explained.append(0.0)
            continue
        v = vecs[:, axis] * math.sqrt(lam)
        if v[int(np.argmax(np.abs(v)))] < 0:  # fix the sign: largest |coordinate| positive
            v = -v
        coords.append([float(x) for x in v])
        explained.append(lam / total)
    return {"x": coords[0], "y": coords[1], "explained": explained}


def compute(specimens: Sequence[Specimen], weights: Mapping[str, float]) -> dict[str, Any]:
    """Everything a snapshot stores. Needs at least MIN_N specimens."""
    if len(specimens) < MIN_N:
        raise ValueError(f"similarity needs at least {MIN_N} measured specimens")
    specimens = sorted(specimens, key=lambda s: s.item_id)
    n = len(specimens)
    scaler = _scaler(specimens)
    z = np.array(
        [
            [
                np.nan if (v := standardise(s.texture, scaler)[k]) is None else v
                for k in TEXTURE_KEYS
            ]
            for s in specimens
        ],
        np.float64,
    )
    d_pal = np.zeros((n, n))
    for i in range(n):
        for j in range(i + 1, n):
            d, _, _ = palette_emd(specimens[i].palette, specimens[j].palette)
            d_pal[i, j] = d_pal[j, i] = d
    d_tex = texture_distances(z)
    pal_max, tex_max = float(np.max(d_pal)), float(np.max(d_tex))
    norm_p = d_pal / pal_max if pal_max > 0 else np.zeros_like(d_pal)
    norm_t = d_tex / tex_max if tex_max > 0 else np.zeros_like(d_tex)
    wp, wt = float(weights["palette"]), float(weights["texture"])
    sim = 1.0 - (wp * norm_p + wt * norm_t) / (wp + wt)
    np.fill_diagonal(sim, 1.0)
    dist = 1.0 - sim
    np.fill_diagonal(dist, 0.0)
    upper = sim[np.triu_indices(n, 1)]
    return {
        "item_ids": [s.item_id for s in specimens],
        "inputs": [s.inputs for s in specimens],
        "features": [
            {
                "palette": [
                    {"lab": list(c), "share": sh, "hex": s.hexes[k] if k < len(s.hexes) else None}
                    for k, (c, sh) in enumerate(s.palette)
                ],
                "texture": dict(s.texture),
                "texture_z": {
                    k: None if np.isnan(x) else float(x)
                    for k, x in zip(TEXTURE_KEYS, z[i], strict=True)
                },
            }
            for i, s in enumerate(specimens)
        ],
        "scaler": scaler,
        "weights": {"palette": wp, "texture": wt},
        "palette_distance": _round(d_pal, 3),
        "texture_distance": _round(d_tex, 4),
        "norms": {"palette_max": pal_max, "texture_max": tex_max},
        "similarity": _round(sim, 4),
        "order": _order(dist),
        "threshold": auto_threshold(upper),
        "map": principal_coordinates(dist),
    }


def _round(m: NDArray[np.float64], nd: int) -> list[list[float]]:
    return [[round(float(x), nd) for x in row] for row in m]


def near_duplicates(snapshot: Mapping[str, Any], threshold: float) -> list[dict[str, Any]]:
    ids: list[int] = snapshot["item_ids"]
    sim: list[list[float]] = snapshot["similarity"]
    out = [
        {"a": ids[i], "b": ids[j], "similarity": sim[i][j]}
        for i in range(len(ids))
        for j in range(i + 1, len(ids))
        if sim[i][j] >= threshold
    ]
    return sorted(out, key=lambda p: -p["similarity"])


def neighbours(snapshot: Mapping[str, Any], item_id: int, k: int = NEIGHBOURS) -> list[int]:
    """Indices of the k most similar other specimens (ties: lower catalogue number first)."""
    ids: list[int] = snapshot["item_ids"]
    i = ids.index(item_id)
    row = snapshot["similarity"][i]
    others = [j for j in range(len(ids)) if j != i]
    return sorted(others, key=lambda j: (-row[j], ids[j]))[:k]


def formula(weights: Mapping[str, float]) -> str:
    wp, wt = weights["palette"], weights["texture"]
    return (
        f"S = 1 − ({wp:g}·d_palette ÷ max + {wt:g}·d_texture ÷ max) ÷ {wp + wt:g}; "
        "d_palette = EMD over palettes in ΔE00; d_texture = Euclidean over z-scored "
        "texture features; max = largest in the collection"
    )


# --- storage ------------------------------------------------------------------------

COLOUR = "colour.kmeans_lab"
STRUCTURE = "print.structure"
TEXTURE = "texture.glcm_fft"
KIND = "similarity"


OUTDATED = "measured with an older method version; run make remeasure"


def outdated(result: AnalysisResult) -> bool:
    """True when the result is from an older version than the registered analyzer."""
    a = REGISTRY.get(result.analyzer)
    return a is not None and result.version != a.version


def photo_results(
    photo: Photo, names: Sequence[str]
) -> tuple[dict[str, AnalysisResult], str | None]:
    """A photograph's current results of these analyzers on its current mask, or why they
    cannot be used."""
    mask = photo.current_mask
    if mask is None or mask.status != "ok":
        return {}, "not isolated"
    if mask.confirmed_at is None:
        return {}, "isolation not confirmed"
    out: dict[str, AnalysisResult] = {}
    c = photo.current_result(COLOUR)
    if c is None or c.mask_id != mask.id or c.status != "ok":
        return {}, "colour not measured"
    out[COLOUR] = c
    if STRUCTURE in names:
        s = photo.current_result(STRUCTURE)
        t = photo.current_result(TEXTURE)
        if (
            s is None
            or t is None
            or s.mask_id != mask.id
            or t.mask_id != mask.id
            or (s.summary or {}).get("inputs") != {COLOUR: c.id}
        ):
            return {}, "print not measured"
        if s.status != "ok" or t.status != "ok":
            return {}, "print measurement failed"
        out[STRUCTURE], out[TEXTURE] = s, t
    if any(outdated(r) for r in out.values()):
        return {}, OUTDATED
    if any(r.values is None for r in out.values()):
        return {}, "result values missing"
    return out, None


def _why(item: Item, photo: Photo, reason: str) -> str:
    return reason if len(item.photos) == 1 else f"{photo.kind} photograph {photo.id}: {reason}"


def specimen_of(item: Item) -> Specimen | str:
    """features v2 of a specimen from its photographs (services/views.py), or why there are
    none."""
    sp = views.structure_photo(item)
    structure, why = photo_results(sp, [COLOUR, STRUCTURE])
    if why is not None:
        return _why(item, sp, why)
    colours: list[tuple[Photo, AnalysisResult]] = []
    for photo in views.colour_photos(item):
        got, why = (structure, None) if photo is sp else photo_results(photo, [COLOUR])
        if why is not None:
            return _why(item, photo, why)
        colours.append((photo, got[COLOUR]))
    palette, hexes = aggregate_palette([r.values for _, r in colours])  # type: ignore[misc]
    s, t = structure[STRUCTURE], structure[TEXTURE]
    single = len(item.photos) == 1
    return Specimen(
        item_id=item.id,
        colour_result=colours[0][1].id,
        print_result=s.id,
        texture_result=t.id,
        palette=palette,
        texture=texture_features(s.values, t.values),  # type: ignore[arg-type]
        hexes=hexes,
        colour_results=tuple(r.id for _, r in colours),
        colour_photos=() if single else tuple(p.id for p, _ in colours),
        print_photo=None if single else sp.id,
    )


def gather(session: Session) -> tuple[list[Specimen], list[dict[str, Any]]]:
    """features v2 for every specimen that has them; the others, with a reason."""
    items = sorted(session.scalars(select(Item)).unique().all(), key=lambda i: i.id)
    specimens: list[Specimen] = []
    excluded: list[dict[str, Any]] = []
    for item in items:
        got = specimen_of(item)
        if isinstance(got, str):
            excluded.append({"item_id": item.id, "reason": got})
        else:
            specimens.append(got)
    return specimens, excluded


def snapshot(session: Session, weights: Mapping[str, float]) -> CollectionSnapshot:
    """The snapshot for the collection as it is now and these weights; computed and stored
    on first request, reused while the inputs are unchanged."""
    with stored_once.COMPUTE:
        specimens, _ = gather(session)
        if len(specimens) < MIN_N:
            raise ValueError(f"similarity needs at least {MIN_N} measured specimens")
        fp = fingerprint(specimens, weights)

        def find() -> CollectionSnapshot | None:
            return session.scalar(
                select(CollectionSnapshot).where(CollectionSnapshot.fingerprint == fp)
            )

        found = find()
        if found is not None:
            return found
        t0 = time.perf_counter()
        values = compute(specimens, weights)
        snap = CollectionSnapshot(
            kind=KIND,
            method="similarity",
            method_version=SIMILARITY_VERSION,
            fingerprint=fp,
            params={
                "weights": dict(values["weights"]),
                "features_version": features_version(specimens),
                "shared_delta_e00": SHARED_DELTA_E00,
                "texture_features": list(TEXTURE_KEYS),
            },
            inputs=values["inputs"],
            values=values,
            duration_ms=int((time.perf_counter() - t0) * 1000),
        )
        return stored_once.insert_or_existing(session, snap, find)


def current_fingerprint(session: Session, weights: Mapping[str, float]) -> str | None:
    specimens, _ = gather(session)
    return fingerprint(specimens, weights) if len(specimens) >= MIN_N else None
