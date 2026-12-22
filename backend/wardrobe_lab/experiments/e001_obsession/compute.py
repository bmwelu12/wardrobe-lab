"""Experiment 001: collect the collection's inputs, then compute every finding.

`collect` reads the database (current measured results and the owner's records) and
returns everything `compute` needs, with a fingerprint of it. `compute` is a pure
function of that input. The whole result is stored as a collection snapshot, so a
finding shown in the Studio can always be traced to the exact inputs behind it.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from wardrobe_lab.analysis.colour import nearest_name
from wardrobe_lab.analysis.colour_space import hex_from_srgb, srgb_from_lab
from wardrobe_lab.experiments.e001_obsession import metrics as m
from wardrobe_lab.services import collection
from wardrobe_lab.services import similarity as sim
from wardrobe_lab.statements import StatementKind
from wardrobe_lab.storage.models import Item
from wardrobe_lab.vocab import PrintFamily

VERSION = "1.2.0"
MIN_N = 3  # measured collection metrics
MIN_DATED = 10  # escalation (EXPERIMENTS.md)
SEED = 42
PERMUTATIONS = 10_000
NULL_DRAWS = 1_000
K_MAX = 8
THRESHOLDS = [round(0.5 + 0.01 * i, 2) for i in range(51)]
PRINT_FAMILIES = [f.value for f in PrintFamily if f is not PrintFamily.NONE]

MEASURED = StatementKind.MEASURED.value
RECORDED = StatementKind.RECORDED.value


@dataclass(frozen=True)
class Record:
    item_id: int
    family: str | None
    acquired_on: date | None
    times_worn: int | None


@dataclass
class Collected:
    as_of: date
    total_items: int
    records: list[Record]
    specimens: list[sim.Specimen]  # print pieces with features v1
    excluded: list[dict[str, Any]] = field(default_factory=list)
    fingerprint: str = ""

    @property
    def params(self) -> dict[str, Any]:
        return {
            "as_of": self.as_of.isoformat(),
            "seed": SEED,
            "permutations": PERMUTATIONS,
            "null_draws": NULL_DRAWS,
            "k_max": K_MAX,
            "similarity_weights": dict(sim.DEFAULT_WEIGHTS),
            "features_version": sim.FEATURES_VERSION,
            "similarity_version": sim.SIMILARITY_VERSION,
            "min_n": MIN_N,
            "min_dated": MIN_DATED,
        }

    @property
    def inputs(self) -> list[dict[str, Any]]:
        return [s.inputs for s in self.specimens]


def collect(session: Session, params: Mapping[str, Any]) -> Collected:
    as_of = params.get("as_of") or date.today()
    if isinstance(as_of, str):
        as_of = date.fromisoformat(as_of)
    items = sorted(session.scalars(select(Item)).unique().all(), key=lambda i: i.id)
    records = []
    for item in items:
        rec = item.record
        records.append(
            Record(
                item_id=item.id,
                family=rec.print_family.value if rec and rec.print_family else None,
                acquired_on=rec.acquired_on if rec else None,
                times_worn=rec.times_worn if rec else None,
            )
        )
    partners = {r.item_id for r in records if r.family == PrintFamily.NONE.value}
    measured, not_measured = sim.gather(session)
    specimens = [s for s in measured if s.item_id not in partners]
    excluded = [
        {"item_id": r.item_id, "reason": "partner piece (print family: none)"}
        for r in records
        if r.item_id in partners
    ] + [x for x in not_measured if x["item_id"] not in partners]
    out = Collected(
        as_of=as_of,
        total_items=len(items),
        records=records,
        specimens=specimens,
        excluded=sorted(excluded, key=lambda x: x["item_id"]),
    )
    payload = {
        "experiment": "e001",
        "version": VERSION,
        "params": out.params,
        "total": out.total_items,
        "inputs": sorted(
            (s.item_id, s.colour_result, s.print_result, s.texture_result) for s in specimens
        ),
        "records": [
            (
                r.item_id,
                r.family,
                r.acquired_on.isoformat() if r.acquired_on else None,
                r.times_worn,
            )
            for r in records
        ],
    }
    out.fingerprint = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
    return out


# --- formatting -----------------------------------------------------------------------


def _no(item_id: int) -> str:
    return f"No. {item_id:03d}"


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _hex(lab: Sequence[float]) -> str:
    rgb, _ = srgb_from_lab(np.asarray(lab, dtype=np.float64))
    return hex_from_srgb(rgb)


def _r(x: float, nd: int = 4) -> float:
    return round(float(x), nd)


def _finding(
    key: str,
    title: str,
    kinds: list[str],
    formula: str,
    reading: str,
    *,
    unit: str = "",
) -> dict[str, Any]:
    return {
        "key": key,
        "number": 0,
        "title": title,
        "kinds": kinds,
        "status": "insufficient",
        "reason": None,
        "value": None,
        "display": "—",
        "unit": unit,
        "formula": formula,
        "reading": reading,
        "n": 0,
        "items": [],
        "stats": [],
        "chart": {"type": "none", "unit": "", "rows": [], "reference": None},
    }


def _row(
    label: str,
    value: float,
    *,
    hex: str | None = None,
    item_id: int | None = None,
    x: float | None = None,
    highlight: bool = False,
) -> dict[str, Any]:
    return {
        "label": label,
        "value": _r(value, 6),
        "hex": hex,
        "item_id": item_id,
        "x": None if x is None else _r(x, 6),
        "highlight": bool(highlight),
    }


def _stat(label: str, value: str, kind: str = MEASURED) -> dict[str, str]:
    return {"label": label, "value": value, "kind": kind}


def _too_few(f: dict[str, Any], n: int, need: int, what: str) -> dict[str, Any]:
    f["n"] = n
    f["reason"] = f"needs at least {need} {what}; {n} so far"
    return f


def _decimal_year(d: date) -> float:
    start = date(d.year, 1, 1)
    days = (date(d.year + 1, 1, 1) - start).days
    return d.year + (d - start).days / days


# --- compute --------------------------------------------------------------------------


def compute(c: Collected) -> dict[str, Any]:
    specs = c.specimens
    ids = [s.item_id for s in specs]
    n = len(specs)
    findings: list[dict[str, Any]] = []
    axes: list[dict[str, Any]] = []
    rec_by_id = {r.item_id: r for r in c.records}

    # 1. Print share (recorded) ------------------------------------------------------
    f = _finding(
        "print_share",
        "Print share",
        [RECORDED],
        "print pieces ÷ all catalogued pieces; print piece = recorded print family other than none",
        "How much of what is catalogued is animal print. Only meaningful if the whole "
        "wardrobe is catalogued; otherwise read it as a count.",
    )
    prints = [r.item_id for r in c.records if r.family and r.family != PrintFamily.NONE.value]
    partners = [r.item_id for r in c.records if r.family == PrintFamily.NONE.value]
    unrecorded = [r.item_id for r in c.records if r.family is None]
    if c.total_items == 0:
        _too_few(f, 0, 1, "catalogued pieces")
    elif len(unrecorded) == c.total_items:
        f["n"] = c.total_items
        f["reason"] = (
            f"no print family is recorded yet for any of the {c.total_items} pieces "
            "(record it on each specimen page)"
        )
    else:
        share = len(prints) / c.total_items
        f.update(
            status="ok",
            value=share,
            display=_pct(share),
            unit="of catalogued pieces",
            n=c.total_items,
            items=prints,
            stats=[
                _stat("Print pieces", str(len(prints)), RECORDED),
                _stat("Partner pieces", str(len(partners)), RECORDED),
                _stat("Print family not recorded", str(len(unrecorded)), RECORDED),
            ],
            chart={
                "type": "share",
                "unit": "pieces",
                "rows": [
                    _row("Print", len(prints), hex="#6B1E24"),
                    _row("Partner", len(partners), hex="#3A2A21"),
                    _row("Not recorded", len(unrecorded), hex="#D8CCB8"),
                ],
                "reference": None,
            },
        )
    findings.append(f)

    # 2. Collection palette (measured) -------------------------------------------------
    f = _finding(
        "collection_palette",
        "Collection palette",
        [MEASURED],
        "every print piece's cluster colours re-clustered in CIELAB (weighted k-means, "
        f"seed {SEED}); weight = pixel share × 1/n so each piece counts equally; k = 2…"
        f"{K_MAX} by silhouette score",
        "What the collection looks like as a whole, one colour story per swatch.",
        unit="colours",
    )
    pal: dict[str, Any] = {"k": 0, "clusters": []}
    if n < MIN_N:
        _too_few(f, n, MIN_N, "measured print pieces")
    else:
        pal = m.collection_palette([s.palette for s in specs], k_max=K_MAX, seed=SEED)
        rows = []
        for cl in pal["clusters"]:
            name, _, _ = nearest_name(np.asarray(cl["lab"], dtype=np.float64))
            cl["hex"] = _hex(cl["lab"])
            cl["name"] = name
            rows.append(_row(name, cl["share"], hex=cl["hex"]))
        top3 = sum(cl["share"] for cl in pal["clusters"][:3])
        f.update(
            status="ok",
            value=float(pal["k"]),
            display=str(pal["k"]),
            n=n,
            items=ids,
            stats=[
                _stat("Largest colour", f"{rows[0]['label']}, {_pct(rows[0]['value'])}"),
                _stat("Three largest together", _pct(top3)),
                _stat(
                    "Silhouette by k",
                    ", ".join(f"{k}: {v:.2f}" for k, v in pal["silhouette"].items()) or "—",
                ),
            ],
            chart={
                "type": "swatches",
                "unit": "share of the collection",
                "rows": rows,
                "reference": None,
            },
        )
        pal["top3"] = top3
    findings.append(f)

    # 3. Palette concentration (measured) ----------------------------------------------
    f = _finding(
        "palette_concentration",
        "Palette concentration",
        [MEASURED],
        "H = Σ sᵢ² over the collection palette shares (Herfindahl–Hirschman); effective "
        "number of colours = 1/H",
        "1/H near 1: one colour story. Near k: the colours are used evenly.",
        unit="effective colours",
    )
    if n < MIN_N:
        _too_few(f, n, MIN_N, "measured print pieces")
    else:
        shares = [cl["share"] for cl in pal["clusters"]]
        h, eff = m.hhi(shares)
        f.update(
            status="ok",
            value=eff,
            display=f"{eff:.1f}",
            n=n,
            items=ids,
            stats=[
                _stat("H", f"{h:.3f}"),
                _stat("Colours in the palette (k)", str(pal["k"])),
                _stat("Lowest possible H for this k", f"{1 / pal['k']:.3f}"),
            ],
            chart={
                "type": "swatches",
                "unit": "share of the collection",
                "rows": findings[-1]["chart"]["rows"],
                "reference": None,
            },
        )
        axis = _axis(
            "concentration", "Palette concentration", "palette_concentration", h, f"H = {h:.3f}"
        )
        if pal["k"] < 2:
            axis["reason"] = "the palette has a single colour; no null to compare with"
        else:
            null = m.null_concentration(pal["k"], NULL_DRAWS, np.random.default_rng([SEED, 1]))
            _fill(
                axis,
                null,
                m.percentile(null, h),
                f"H for random shares over the same {pal['k']} colours (flat Dirichlet)",
                "Higher: the palette leans on fewer colours than random shares would.",
            )
        axes.append(axis)
    findings.append(f)

    # 4. Ground-colour spread (measured) -----------------------------------------------
    f = _finding(
        "ground_spread",
        "Ground-colour spread",
        [MEASURED],
        "median ΔE₀₀ over every pair of pieces' ground colours (each piece's largest "
        "colour cluster)",
        "Low: the same base colour again and again. Below about 5 ΔE₀₀ two grounds are "
        "hard to tell apart side by side.",
        unit="ΔE₀₀",
    )
    if n < MIN_N:
        _too_few(f, n, MIN_N, "measured print pieces")
    else:
        grounds = [s.palette[0][0] for s in specs]
        spread = m.median_pairwise_delta_e00(grounds)
        f.update(
            status="ok",
            value=spread,
            display=f"{spread:.1f}",
            n=n,
            items=ids,
            stats=[
                _stat("Pairs compared", str(n * (n - 1) // 2)),
                _stat("Closest pair", f"{float(np.min(m.pairwise_delta_e00(grounds))):.1f} ΔE₀₀"),
                _stat("Furthest pair", f"{float(np.max(m.pairwise_delta_e00(grounds))):.1f} ΔE₀₀"),
            ],
            chart={
                "type": "swatches",
                "unit": "ground colour per piece",
                "rows": [
                    _row(
                        _no(s.item_id),
                        1 / n,
                        hex=s.hexes[0] if s.hexes else _hex(g),
                        item_id=s.item_id,
                    )
                    for s, g in zip(specs, grounds, strict=True)
                ],
                "reference": None,
            },
        )
        pool = [lab for s in specs for lab, _ in s.palette]
        null = m.null_ground_spread(pool, n, NULL_DRAWS, np.random.default_rng([SEED, 2]))
        axis = _axis("ground", "Ground sameness", "ground_spread", spread, f"{spread:.1f} ΔE₀₀")
        _fill(
            axis,
            null,
            100 - m.percentile(null, spread),
            "median ΔE₀₀ when each piece's ground is a colour drawn at random from all "
            "the collection's colours",
            "Higher: the grounds are closer together than colours picked at random.",
        )
        axes.append(axis)
    findings.append(f)

    # 5–6. Redundancy and distinctiveness (measured) -----------------------------------
    red = _finding(
        "redundancy",
        "Redundancy rate",
        [MEASURED],
        "share of pieces whose nearest neighbour's similarity ≥ the near-duplicate "
        "threshold: Q3 + 1.5 × IQR of all pair similarities, or their 95th percentile when "
        "that fence is 1 or more (fixed per run)",
        "How many pieces are \u201canother one of those\u201d. The threshold is a choice: "
        "the curve shows the rate at every threshold.",
        unit="of print pieces",
    )
    dis = _finding(
        "distinctiveness",
        "Distinctiveness",
        [MEASURED],
        "per piece: 1 − similarity to its nearest neighbour",
        "The most and least unique pieces. 0 would be an exact copy of another piece.",
        unit="median",
    )
    if n < MIN_N:
        _too_few(red, n, MIN_N, "measured print pieces")
        _too_few(dis, n, MIN_N, "measured print pieces")
    else:
        sv = sim.compute(specs, sim.DEFAULT_WEIGHTS)
        s_mat = np.asarray(sv["similarity"], dtype=np.float64)
        threshold = float(sv["threshold"]["value"])
        nn, nn_idx = m.nearest(s_mat)
        rate = m.redundancy_rate(nn, threshold)
        flagged = [ids[i] for i in range(n) if nn[i] >= threshold]
        curve = m.redundancy_curve(nn, THRESHOLDS)
        red.update(
            status="ok",
            value=rate,
            display=_pct(rate),
            n=n,
            items=flagged,
            stats=[
                _stat("Threshold", sim.threshold_rule_text(sv["threshold"])),
                _stat("Pieces with a near-duplicate", f"{len(flagged)} of {n}"),
                _stat(
                    "Similarity weights",
                    f"palette {sim.DEFAULT_WEIGHTS['palette']:g}, "
                    f"texture {sim.DEFAULT_WEIGHTS['texture']:g}",
                ),
            ],
            chart={
                "type": "curve",
                "unit": "share of pieces with a neighbour at or above the threshold",
                "rows": [_row(f"{t:.2f}", r, x=t) for t, r in curve],
                "reference": threshold,
            },
        )
        p_dist = np.asarray(sv["palette_distance"], dtype=np.float64)
        t_dist = np.asarray(sv["texture_distance"], dtype=np.float64)
        null = m.null_redundancy(
            p_dist,
            t_dist,
            sim.DEFAULT_WEIGHTS,
            threshold,
            NULL_DRAWS,
            np.random.default_rng([SEED, 3]),
        )
        axis = _axis("redundancy", "Redundancy", "redundancy", rate, _pct(rate))
        _fill(
            axis,
            null,
            m.percentile(null, rate),
            "redundancy at the same threshold when textures are re-paired at random with "
            "other pieces' palettes",
            "Higher: more pieces match in colour and texture together than chance pairings give.",
        )
        axes.append(axis)

        d = 1 - nn
        order = sorted(range(n), key=lambda i: (-d[i], ids[i]))
        med = float(np.median(d))
        dis.update(
            status="ok",
            value=med,
            display=f"{med:.3f}",
            n=n,
            items=[ids[i] for i in order],
            stats=[
                _stat("Most distinct", f"{_no(ids[order[0]])}, {d[order[0]]:.3f}"),
                _stat(
                    "Least distinct",
                    f"{_no(ids[order[-1]])}, {d[order[-1]]:.3f} "
                    f"(nearest: {_no(ids[int(nn_idx[order[-1]])])})",
                ),
            ],
            chart={
                "type": "bars",
                "unit": "1 − nearest-neighbour similarity",
                "rows": [
                    _row(
                        _no(ids[i]),
                        d[i],
                        item_id=ids[i],
                        hex=specs[i].hexes[0] if specs[i].hexes else None,
                        highlight=nn[i] >= threshold,
                    )
                    for i in order
                ],
                "reference": 1 - threshold,
            },
        )
    findings.append(red)
    findings.append(dis)

    # 7. Print Intensity Index (measured) ----------------------------------------------
    f = _finding(
        "intensity",
        "Print Intensity Index",
        [MEASURED],
        "mean of z-scores (within the print pieces, population sd) of edge density, motif "
        "density, RMS contrast, L* entropy, GLCM contrast and high-frequency energy; equal "
        "weights",
        "Boldness ranking. Relative: the collection's mean is 0 by construction, so the "
        "index ranks pieces against each other, not against other wardrobes. Edge and motif "
        "density are counted per garment pixel at the photograph's scale, so the same "
        "garment photographed from further away scores higher: compare pieces photographed "
        "at a similar distance. A piece missing any component (a garment too narrow for the "
        "frequency patch) gets no index rather than a zero.",
        unit="boldest piece",
    )
    pii: dict[int, float] = {}
    if n < MIN_N:
        _too_few(f, n, MIN_N, "measured print pieces")
    else:
        out = collection.index(
            [
                collection.Row(
                    item_id=s.item_id, values={k: s.texture[k] for k in collection.METRIC_KEYS}
                )
                for s in specs
            ],
            {},
        )
        pii = {r["item_id"]: float(r["index"]) for r in out["rows"] if r["index"] is not None}
        ranked = sorted(pii, key=lambda i: (-pii[i], i))
        left_out = sorted(r["item_id"] for r in out["rows"] if r["index"] is None)
    if n >= MIN_N and len(pii) < MIN_N:
        complete = sum(all(s.texture[k] is not None for k in collection.METRIC_KEYS) for s in specs)
        _too_few(f, complete, MIN_N, "print pieces with every intensity component measured")
    elif n >= MIN_N:
        f.update(
            status="ok",
            value=pii[ranked[0]],
            display=_no(ranked[0]),
            n=len(pii),
            items=ranked,
            stats=[
                _stat("Boldest", f"{_no(ranked[0])}, {pii[ranked[0]]:+.2f}"),
                _stat("Quietest", f"{_no(ranked[-1])}, {pii[ranked[-1]]:+.2f}"),
                _stat("Range", f"{pii[ranked[0]] - pii[ranked[-1]]:.2f}"),
                *(
                    [_stat("No index (a component unmeasured)", ", ".join(map(_no, left_out)))]
                    if left_out
                    else []
                ),
            ],
            chart={
                "type": "bars",
                "unit": "Print Intensity Index (mean z-score)",
                "rows": [_row(_no(i), pii[i], item_id=i) for i in ranked],
                "reference": 0.0,
            },
        )
    findings.append(f)

    # 8. Print-family mix (recorded) ---------------------------------------------------
    f = _finding(
        "family_mix",
        "Print-family mix",
        [RECORDED],
        "counts by recorded print family (partner pieces excluded); Shannon diversity "
        "H = −Σ pᵢ ln pᵢ; effective families = e^H",
        "e^H near 1: loyalty to one print. Higher: range across prints.",
        unit="effective families",
    )
    fams = Counter(r.family for r in c.records if r.family and r.family != PrintFamily.NONE.value)
    n_fam = sum(fams.values())
    if n_fam < MIN_N:
        _too_few(f, n_fam, MIN_N, "pieces with a recorded print family")
    else:
        h = m.shannon(fams)
        ranked_f = sorted(fams, key=lambda k: (-fams[k], k))
        f.update(
            status="ok",
            value=float(np.exp(h)),
            display=f"{np.exp(h):.1f}",
            n=n_fam,
            items=prints,
            stats=[
                _stat("Shannon H", f"{h:.3f} nats", RECORDED),
                _stat("Families present", str(len(fams)), RECORDED),
                _stat("Most common", f"{ranked_f[0]}, {_pct(fams[ranked_f[0]] / n_fam)}", RECORDED),
            ],
            chart={
                "type": "bars",
                "unit": "pieces",
                "rows": [_row(k, fams[k]) for k in ranked_f],
                "reference": None,
            },
        )
        null = m.null_family_diversity(
            n_fam, len(PRINT_FAMILIES), NULL_DRAWS, np.random.default_rng([SEED, 5])
        )
        axis = _axis(
            "family", "Family loyalty", "family_mix", h, f"H = {h:.2f} nats", kind=RECORDED
        )
        _fill(
            axis,
            null,
            100 - m.percentile(null, h),
            f"Shannon H when each of the {n_fam} pieces' families is drawn uniformly from "
            f"the {len(PRINT_FAMILIES)} print families",
            "Higher: fewer print families than chance would give.",
        )
        axes.append(axis)
    findings.append(f)

    # 9. Escalation (measured × recorded) ----------------------------------------------
    f = _finding(
        "escalation",
        "Escalation",
        [MEASURED, RECORDED],
        f"Spearman ρ between acquisition date (recorded) and Print Intensity Index "
        f"(measured); two-sided permutation p, {PERMUTATIONS:,} permutations, seed {SEED}",
        "ρ > 0: later pieces are bolder. The p-value is the chance of a correlation at "
        "least this strong if dates were unrelated to boldness.",
        unit="Spearman ρ",
    )
    dated = [i for i in sorted(pii) if rec_by_id[i].acquired_on is not None]
    axis = _axis("escalation", "Escalation", "escalation", None, "—", kind=MEASURED)
    if len(dated) < MIN_DATED:
        _too_few(f, len(dated), MIN_DATED, "print pieces with an acquisition date and an index")
        axis["reason"] = f["reason"]
    else:
        acquired = {i: rec_by_id[i].acquired_on for i in dated}
        xs = [float(acquired[i].toordinal()) for i in dated]  # type: ignore[union-attr]
        ys = [pii[i] for i in dated]
        test = m.permutation_test(xs, ys, permutations=PERMUTATIONS, seed=SEED)
        rho, p = float(test["rho"]), float(test["p"])
        f.update(
            status="ok",
            value=rho,
            display=f"{rho:+.2f}",
            n=len(dated),
            items=dated,
            stats=[
                _stat("Permutation p", f"{p:.4f}"),
                _stat("Dated pieces", str(len(dated)), RECORDED),
                _stat(
                    "Earliest – latest",
                    f"{min(acquired.values())} – {max(acquired.values())}",  # type: ignore[type-var]
                    RECORDED,
                ),
            ],
            chart={
                "type": "scatter",
                "unit": "Print Intensity Index by acquisition date",
                "rows": [
                    _row(_no(i), pii[i], item_id=i, x=_decimal_year(acquired[i]))  # type: ignore[arg-type]
                    for i in dated
                ],
                "reference": 0.0,
            },
        )
        axis["observed"] = rho
        axis["observed_display"] = f"ρ = {rho:+.2f}"
        _fill(
            axis,
            np.asarray(test["null"]),
            m.percentile(test["null"], rho),
            f"ρ with acquisition dates shuffled ({PERMUTATIONS:,} permutations)",
            "Higher: boldness rises with acquisition date more than shuffled dates give.",
        )
    axes.insert(3 if len(axes) >= 3 else len(axes), axis)
    findings.append(f)

    # 10. Wear rate (recorded) ---------------------------------------------------------
    f = _finding(
        "wear_rate",
        "Wear rate",
        [RECORDED],
        f"per piece: times worn ÷ months owned (days ÷ {m.DAYS_PER_MONTH:.4g}), up to "
        f"{c.as_of.isoformat()}; median over the print pieces that have both",
        "High: loved and worn. Near 0: kept rather than worn.",
        unit="wears per month",
    )
    rates: dict[int, float] = {}
    for r in c.records:
        if r.item_id in prints and r.times_worn is not None and r.acquired_on is not None:
            v = m.wear_rate(r.times_worn, r.acquired_on, c.as_of)
            if v is not None:
                rates[r.item_id] = v
    if not rates:
        _too_few(f, 0, 1, "print pieces with times worn and an acquisition date")
    else:
        ranked_w = sorted(rates, key=lambda i: (-rates[i], i))
        med = float(np.median(list(rates.values())))
        f.update(
            status="ok",
            value=med,
            display=f"{med:.2f}",
            n=len(rates),
            items=ranked_w,
            stats=[
                _stat("Most worn", f"{_no(ranked_w[0])}, {rates[ranked_w[0]]:.2f}/month", RECORDED),
                _stat(
                    "Least worn", f"{_no(ranked_w[-1])}, {rates[ranked_w[-1]]:.2f}/month", RECORDED
                ),
                _stat("Reference date", c.as_of.isoformat(), RECORDED),
            ],
            chart={
                "type": "bars",
                "unit": "wears per month",
                "rows": [_row(_no(i), rates[i], item_id=i) for i in ranked_w],
                "reference": None,
            },
        )
    findings.append(f)

    for number, f in enumerate(findings, start=1):
        f["number"] = number
        if f["status"] == "ok" and f["value"] is not None:
            f["value"] = _r(f["value"], 6)

    axis_order = ["concentration", "ground", "redundancy", "escalation", "family"]
    labels = {
        "concentration": ("Palette concentration", "palette_concentration", MEASURED),
        "ground": ("Ground sameness", "ground_spread", MEASURED),
        "redundancy": ("Redundancy", "redundancy", MEASURED),
        "escalation": ("Escalation", "escalation", MEASURED),
        "family": ("Family loyalty", "family_mix", RECORDED),
    }
    by_key = {a["key"]: a for a in axes}
    profile = []
    for key in axis_order:
        if key in by_key:
            profile.append(by_key[key])
        else:
            label, finding, kind = labels[key]
            a = _axis(key, label, finding, None, "—", kind=kind)
            a["reason"] = next(x["reason"] for x in findings if x["key"] == finding)
            profile.append(a)

    return {
        "experiment": "e001",
        "version": VERSION,
        "as_of": c.as_of.isoformat(),
        "params": c.params,
        "n_items": c.total_items,
        "n_specimens": n,
        "inputs": c.inputs,
        "excluded": c.excluded,
        "findings": findings,
        "profile": {
            "axes": profile,
            "reading": "Each axis is a percentile against its own null reference: 50 is "
            "what chance gives, 100 is narrower or more repetitive than every null draw. "
            "The axes are not combined into one score.",
        },
    }


def _axis(
    key: str,
    label: str,
    finding: str,
    observed: float | None,
    display: str,
    *,
    kind: str = MEASURED,
) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "finding": finding,
        "kind": kind,
        "status": "insufficient",
        "reason": None,
        "observed": None if observed is None else _r(observed, 6),
        "observed_display": display,
        "percentile": None,
        "null": None,
        "reading": "",
    }


def _fill(
    axis: dict[str, Any],
    null: np.ndarray[Any, Any],
    pct: float,
    description: str,
    reading: str,
) -> None:
    axis.update(
        status="ok",
        percentile=_r(pct, 2),
        null={
            "description": description,
            "draws": len(null),
            "seed": SEED,
            **{k: _r(v, 6) for k, v in m.summary(np.asarray(null, dtype=np.float64)).items()},
        },
        reading=reading,
    )
