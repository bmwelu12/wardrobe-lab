"""Experiment 001 metrics as pure functions (EXPERIMENTS.md, "Metrics").

Nothing here reads the database or the clock: every input is passed in, every random
draw comes from a generator seeded by the caller, so each function can be tested with
hand-computed answers.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import date
from typing import Any

import numpy as np
from numpy.typing import NDArray
from scipy.stats import rankdata
from sklearn.cluster import KMeans  # type: ignore[import-untyped]
from sklearn.metrics import silhouette_score  # type: ignore[import-untyped]
from threadpoolctl import threadpool_limits  # type: ignore[import-untyped]

from wardrobe_lab.analysis.colour_space import delta_e00

Lab = tuple[float, float, float]
Palette = Sequence[tuple[Sequence[float], float]]  # ((L, a, b), share)
Floats = Sequence[float] | NDArray[np.float64]

DAYS_PER_MONTH = 365.25 / 12


# --- colour ---------------------------------------------------------------------------


def collection_palette(
    palettes: Sequence[Palette], *, k_max: int = 8, seed: int = 42, n_init: int = 10
) -> dict[str, Any]:
    # One thread: parallel k-means sums in a varying order, and on small, evenly spaced
    # inputs that is enough to flip near-ties between runs.
    with threadpool_limits(1):
        return _collection_palette(palettes, k_max=k_max, seed=seed, n_init=n_init)


def _collection_palette(
    palettes: Sequence[Palette], *, k_max: int, seed: int, n_init: int
) -> dict[str, Any]:
    """Every item's cluster colours re-clustered in CIELAB.

    Each colour is weighted by its pixel share ÷ the item's total share, ÷ the number of
    items, so every item contributes a total weight of 1/n. k runs over 2…min(k_max,
    points − 1); the k with the highest silhouette score (on the unweighted colours) wins.
    """
    points: list[Sequence[float]] = []
    weights: list[float] = []
    owner: list[int] = []
    n = len(palettes)
    for idx, pal in enumerate(palettes):
        total = sum(float(s) for _, s in pal)
        if total <= 0:
            continue
        for lab, share in pal:
            points.append([float(v) for v in lab])
            weights.append(float(share) / total / n)
            owner.append(idx)
    if not points:
        return {"k": 0, "clusters": [], "silhouette": {}, "labels": [], "points": []}
    # Identical colours (to 1e-6) become one point carrying their summed weight, so
    # k-means never has to split duplicates (which makes its result order-dependent).
    merged: dict[tuple[float, ...], int] = {}
    pts: list[list[float]] = []
    wts: list[float] = []
    owners: list[set[int]] = []
    for p, wt, o in zip(points, weights, owner, strict=True):
        key = tuple(round(float(v), 6) for v in p)
        if key not in merged:
            merged[key] = len(pts)
            pts.append([float(v) for v in key])
            wts.append(0.0)
            owners.append(set())
        wts[merged[key]] += wt
        owners[merged[key]].add(o)
    x = np.asarray(pts, dtype=np.float64)
    w = np.asarray(wts, dtype=np.float64)
    distinct = len(x)
    scores: dict[str, float] = {}
    if distinct < 3:
        k = distinct
        model = KMeans(n_clusters=k, n_init=n_init, random_state=seed).fit(x, sample_weight=w)
    else:
        best: tuple[float, int] | None = None
        models: dict[int, KMeans] = {}
        for kk in range(2, min(k_max, distinct - 1) + 1):
            m = KMeans(n_clusters=kk, n_init=n_init, random_state=seed).fit(x, sample_weight=w)
            if len(set(m.labels_.tolist())) < 2:
                continue
            s = float(silhouette_score(x, m.labels_))
            scores[str(kk)] = round(s, 4)
            models[kk] = m
            if best is None or s > best[0]:
                best = (s, kk)
        if best is None:
            k = 1
            model = KMeans(n_clusters=1, n_init=n_init, random_state=seed).fit(x, sample_weight=w)
        else:
            k, model = best[1], models[best[1]]
    labels = np.asarray(model.labels_, dtype=np.int64)
    raw = []
    for c in range(k):
        member = labels == c
        mass = float(w[member].sum())
        centre = (x[member] * w[member, None]).sum(axis=0) / mass if mass else x[member][0]
        raw.append((mass, centre, member))
    order = sorted(range(k), key=lambda c: (-raw[c][0], tuple(raw[c][1])))
    remap = {old: new for new, old in enumerate(order)}
    clusters = [
        {
            "lab": [float(v) for v in raw[c][1]],
            "share": raw[c][0],
            "items": sorted(set().union(*(owners[i] for i in np.flatnonzero(raw[c][2])))),
        }
        for c in order
    ]
    return {
        "k": k,
        "clusters": clusters,
        "silhouette": scores,
        "labels": [remap[int(v)] for v in labels],
        "points": pts,
    }


def hhi(shares: Sequence[float]) -> tuple[float, float]:
    """Herfindahl–Hirschman index H = Σ sᵢ² (shares normalised to sum 1), and 1/H."""
    s = np.asarray(shares, dtype=np.float64)
    if s.size == 0 or s.sum() <= 0:
        raise ValueError("no shares")
    s = s / s.sum()
    h = float((s**2).sum())
    return h, 1.0 / h


def pairwise_delta_e00(labs: Sequence[Sequence[float]]) -> NDArray[np.float64]:
    """Upper-triangle ΔE00 between every pair of colours, row by row."""
    x = np.asarray(labs, dtype=np.float64)
    out = [
        float(delta_e00(x[i][None, :], x[j][None, :])[0])
        for i in range(len(x))
        for j in range(i + 1, len(x))
    ]
    return np.asarray(out, dtype=np.float64)


def median_pairwise_delta_e00(labs: Sequence[Sequence[float]]) -> float:
    d = pairwise_delta_e00(labs)
    if d.size == 0:
        raise ValueError("needs at least two colours")
    return float(np.median(d))


# --- similarity -----------------------------------------------------------------------


def nearest(similarity: NDArray[np.float64]) -> tuple[NDArray[np.float64], NDArray[np.int64]]:
    """Each item's highest similarity to another item, and which item that is (ties: the
    lower index)."""
    s = np.array(similarity, dtype=np.float64)
    np.fill_diagonal(s, -np.inf)
    idx = np.argmax(s, axis=1)
    return s[np.arange(len(s)), idx], idx.astype(np.int64)


def redundancy_rate(nn_similarity: Floats, threshold: float) -> float:
    """Share of items whose nearest neighbour is at or above the threshold."""
    x = np.asarray(nn_similarity, dtype=np.float64)
    return float((x >= threshold).mean())


def redundancy_curve(
    nn_similarity: Floats, thresholds: Sequence[float]
) -> list[tuple[float, float]]:
    return [(float(t), redundancy_rate(nn_similarity, t)) for t in thresholds]


def combine(
    palette_distance: NDArray[np.float64],
    texture_distance: NDArray[np.float64],
    weights: Mapping[str, float],
) -> NDArray[np.float64]:
    """similarity v1: S = 1 − (wp·dp/max dp + wt·dt/max dt) ÷ (wp + wt)."""
    wp, wt = float(weights["palette"]), float(weights["texture"])
    mp, mt = float(np.max(palette_distance)), float(np.max(texture_distance))
    dp = palette_distance / mp if mp > 0 else palette_distance * 0
    dt = texture_distance / mt if mt > 0 else texture_distance * 0
    return np.asarray(1.0 - (wp * dp + wt * dt) / (wp + wt), dtype=np.float64)


# --- recorded -------------------------------------------------------------------------


def shannon(counts: Mapping[str, int]) -> float:
    """Shannon diversity H = −Σ pᵢ ln pᵢ over the non-zero counts, in nats."""
    c = np.asarray([v for v in counts.values() if v > 0], dtype=np.float64)
    if c.size == 0:
        raise ValueError("no counts")
    p = c / c.sum()
    return float(-(p * np.log(p)).sum())


def months_between(start: date, end: date) -> float:
    return (end - start).days / DAYS_PER_MONTH


def wear_rate(times_worn: int, acquired: date, as_of: date) -> float | None:
    """Times worn ÷ months owned; None if acquired on or after the reference date."""
    months = months_between(acquired, as_of)
    return None if months <= 0 else times_worn / months


# --- statistics -----------------------------------------------------------------------


def spearman(x: Sequence[float], y: Sequence[float]) -> float:
    """Spearman ρ: Pearson correlation of average ranks (ties share their mean rank)."""
    rx = rankdata(np.asarray(x, dtype=np.float64))
    ry = rankdata(np.asarray(y, dtype=np.float64))
    return _pearson(rx, ry)


def _pearson(a: NDArray[np.float64], b: NDArray[np.float64]) -> float:
    a, b = a - a.mean(), b - b.mean()
    den = math.sqrt(float((a * a).sum()) * float((b * b).sum()))
    return 0.0 if den == 0 else float((a * b).sum() / den)


def permutation_test(
    x: Sequence[float], y: Sequence[float], *, permutations: int = 10_000, seed: int = 42
) -> dict[str, Any]:
    """Two-sided permutation test of Spearman ρ: y is shuffled against x.

    p = (1 + #{|ρ*| ≥ |ρ|}) ÷ (1 + permutations), so p is never zero.
    """
    rx = rankdata(np.asarray(x, dtype=np.float64))
    ry = rankdata(np.asarray(y, dtype=np.float64))
    rho = _pearson(rx, ry)
    rng = np.random.default_rng(seed)
    a = rx - rx.mean()
    b = ry - ry.mean()
    den = math.sqrt(float((a * a).sum()) * float((b * b).sum()))
    perms = np.argsort(rng.random((permutations, len(b))), axis=1)
    null = (b[perms] @ a) / den if den else np.zeros(permutations)
    extreme = int((np.abs(null) >= abs(rho) - 1e-12).sum())
    return {
        "rho": rho,
        "p": (1 + extreme) / (1 + permutations),
        "permutations": permutations,
        "seed": seed,
        "null": null,
    }


def percentile(null: Floats, observed: float) -> float:
    """Mid-rank percentile of the observed value in a null distribution, 0–100:
    100 × (#{null < obs} + ½ #{null = obs}) ÷ N."""
    z = np.asarray(null, dtype=np.float64)
    below = float((z < observed - 1e-12).sum())
    ties = float((np.abs(z - observed) <= 1e-12).sum())
    return 100.0 * (below + 0.5 * ties) / z.size


def summary(null: NDArray[np.float64]) -> dict[str, float]:
    return {
        "p5": float(np.percentile(null, 5)),
        "median": float(np.median(null)),
        "p95": float(np.percentile(null, 95)),
    }


# --- null references ------------------------------------------------------------------


def null_concentration(k: int, draws: int, rng: np.random.Generator) -> NDArray[np.float64]:
    """H for random shares over k colours (flat Dirichlet): concentration by chance."""
    s = rng.dirichlet(np.ones(k), size=draws)
    return np.asarray((s**2).sum(axis=1), dtype=np.float64)


def null_ground_spread(
    pool: Sequence[Sequence[float]], n_items: int, draws: int, rng: np.random.Generator
) -> NDArray[np.float64]:
    """Median pairwise ΔE00 of n colours drawn at random (without replacement where the
    pool allows) from every colour in the collection: grounds chosen by chance."""
    x = np.asarray(pool, dtype=np.float64)
    iu = np.triu_indices(n_items, k=1)
    out = np.empty(draws)
    replace = len(x) < n_items
    for d in range(draws):
        pick = x[rng.choice(len(x), size=n_items, replace=replace)]
        dist = delta_e00(np.repeat(pick, n_items, axis=0), np.tile(pick, (n_items, 1))).reshape(
            n_items, n_items
        )
        out[d] = float(np.median(dist[iu]))
    return out


def null_redundancy(
    palette_distance: NDArray[np.float64],
    texture_distance: NDArray[np.float64],
    weights: Mapping[str, float],
    threshold: float,
    draws: int,
    rng: np.random.Generator,
) -> NDArray[np.float64]:
    """Redundancy when each item's texture is re-paired at random with another item's
    palette: near-duplicates by coincidence of colour and texture."""
    n = len(palette_distance)
    out = np.empty(draws)
    for d in range(draws):
        p = rng.permutation(n)
        s = combine(palette_distance, texture_distance[np.ix_(p, p)], weights)
        nn, _ = nearest(s)
        out[d] = redundancy_rate(nn, threshold)
    return out


def null_family_diversity(
    n_items: int, families: int, draws: int, rng: np.random.Generator
) -> NDArray[np.float64]:
    """Shannon H when every piece's print family is drawn uniformly from the families."""
    picks = rng.integers(0, families, size=(draws, n_items))
    out = np.empty(draws)
    for d in range(draws):
        counts = np.bincount(picks[d], minlength=families)
        p = counts[counts > 0] / n_items
        out[d] = float(-(p * np.log(p)).sum())
    return out
