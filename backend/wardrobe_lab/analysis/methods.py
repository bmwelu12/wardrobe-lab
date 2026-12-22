"""Descriptions of every method, for the Methods page and exports.

Analyzers describe themselves (name, version, params, summary, limitations); the two
preparation steps that are not analyzers are described here.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

from wardrobe_lab.analysis import base, correction, interactive
from wardrobe_lab.analysis import segmentation as seg
from wardrobe_lab.analysis.normalise import NORMALISE_VERSION
from wardrobe_lab.services import similarity as sim

Stage = Literal["preparation", "isolation", "measurement", "collection", "experiment", "styling"]


@dataclass(frozen=True)
class MethodInfo:
    name: str
    version: str
    stage: Stage
    summary: str
    params: dict[str, Any]
    limitations: tuple[str, ...]


def methods(working_long_side: int) -> list[MethodInfo]:
    out = [
        MethodInfo(
            name="normalise",
            version=NORMALISE_VERSION,
            stage="preparation",
            summary=(
                "Working copy of each photograph: EXIF orientation applied, embedded colour "
                "profile converted to sRGB, transparency composited on white, long side "
                "reduced to the working size (never enlarged), metadata removed."
            ),
            params={
                "long_side": working_long_side,
                "resize": "INTER_AREA",
                "upscale": False,
                "white_balance": False,
            },
            limitations=(
                "No colour correction at this step: colours are as the camera recorded them. "
                "Photographs in a session with a grey card are corrected afterwards "
                "(colour.correction).",
                "Photographs smaller than the working size are kept as they are and flagged "
                "low resolution.",
            ),
        ),
        MethodInfo(
            name=correction.NAME,
            version=correction.VERSION,
            stage="preparation",
            summary=correction.SUMMARY,
            params=dict(correction.DEFAULT_PARAMS),
            limitations=correction.LIMITATIONS,
        ),
        MethodInfo(
            name=seg.NAME,
            version=seg.VERSION,
            stage="isolation",
            summary=(
                "Separates the item from its backdrop: CIELAB backdrop model from the image "
                "border, automatic frame, GrabCut, edge refinement and cleanup, with quality "
                "warnings. The owner can correct any mask; each run is a new version."
            ),
            params=asdict(seg.DEFAULT_PARAMS),
            limitations=(
                "Parts of an item the same colour as the backdrop (e.g. white stripes on "
                "cream) can be missed; this is flagged and can be corrected by hand.",
                "Busy or patterned backdrops are flagged; a plain matte backdrop works best.",
                "An automatic mask is never measured until the owner confirms it.",
            ),
        ),
        MethodInfo(
            name=interactive.NAME,
            version=interactive.VERSION,
            stage="isolation",
            summary=(
                "Selects one garment by hand: a frame, include and exclude clicks, brush and "
                "eraser. GrabCut grows the selection from the clicks; an exclude click removes "
                "the connected region nearer its colour than any colour clicked as garment. "
                "The operations are stored with the mask, so every mask can be recomputed."
            ),
            params=asdict(interactive.DEFAULT_PARAMS),
            limitations=(
                "A backdrop colour lying wholly inside the frame gives GrabCut nothing to "
                "learn it from: it stays selected until an exclude click or the eraser "
                "removes it.",
                "Skin, hair and a fur of similar colour meet in soft edges; check the outline "
                "at full zoom before confirming.",
                "No learned segmentation model is used; everything runs on this machine.",
            ),
        ),
    ]
    for a in base.ordered():
        out.append(
            MethodInfo(
                name=a.name,
                version=a.version,
                stage="measurement",
                summary=a.summary,
                params=dict(a.default_params),
                limitations=a.limitations,
            )
        )
    out.append(
        MethodInfo(
            name="similarity",
            version=sim.SIMILARITY_VERSION,
            stage="collection",
            summary=(
                "Pairwise similarity of specimens (features v"
                + sim.FEATURES_VERSION
                + "): Earth Mover's Distance between palettes in ΔE00, Euclidean distance "
                "between z-scored print and texture features, each divided by its largest "
                "value in the collection and combined with weights. Near-duplicates above a "
                "Tukey fence (Q3 + 1.5 × IQR), or the 95th percentile of pair similarities "
                "when the fence is 1 or more, or your threshold; average-linkage order; "
                "principal-coordinates map."
            ),
            params={
                "weights": dict(sim.DEFAULT_WEIGHTS),
                "texture_features": list(sim.TEXTURE_KEYS),
                "shared_delta_e00": sim.SHARED_DELTA_E00,
                "min_specimens": sim.MIN_N,
                "near_duplicate_fallback_percentile": sim.FALLBACK_PERCENTILE,
                "linkage": "average, optimal leaf order",
                "map": "classical MDS on 1 − similarity",
            },
            limitations=(
                "Relative to the collection: distances are scaled by the largest pair, so "
                "adding a specimen can change every score.",
                "Sizes and frequencies are in working pixels: the same print photographed "
                "closer or resampled reads as a different texture.",
                "The 95th-percentile fallback flags the top 5 % of pairs by construction: on "
                "a small collection, near-duplicate means most alike here, not alike in "
                "absolute terms.",
            ),
        )
    )
    from wardrobe_lab.experiments.e001_obsession import compute as e001

    out.append(
        MethodInfo(
            name="experiment.e001",
            version=e001.VERSION,
            stage="experiment",
            summary=(
                "Experiment 001, Can you quantify an obsession? Ten findings on the print "
                "pieces (partner pieces excluded): print share, collection palette, palette "
                "concentration, ground-colour spread, redundancy, distinctiveness, Print "
                "Intensity Index, print-family mix, escalation and wear rate; and the "
                "Obsession Profile, five percentiles against seeded null references."
            ),
            params={
                "seed": e001.SEED,
                "permutations": e001.PERMUTATIONS,
                "null_draws": e001.NULL_DRAWS,
                "palette_k_max": e001.K_MAX,
                "min_measured_pieces": e001.MIN_N,
                "min_dated_pieces": e001.MIN_DATED,
                "similarity_weights": dict(sim.DEFAULT_WEIGHTS),
            },
            limitations=(
                "Every measured finding inherits the limits of the analyzers behind it: "
                "lighting, one photograph per piece, sizes in pixels.",
                "The near-duplicate threshold comes from the collection's own similarity "
                "distribution; on a small collection the fence can rise above 1, and the "
                "95th percentile is used instead, which flags the most alike pairs whatever "
                "they are. The redundancy curve shows every threshold.",
                "Null references are simple: random shares, random grounds from the "
                "collection's colours, re-paired textures, uniform print families, shuffled "
                "dates. A percentile says how unusual a value is against that model only.",
                "Print share, family mix and wear rate are only as complete as the records.",
            ),
        )
    )
    from wardrobe_lab.styling import engine as styling

    out.append(
        MethodInfo(
            name="styling.rules",
            version=styling.ENGINE_VERSION,
            stage="styling",
            summary=(
                "Outfit recommendations (styling opinion, not measurement). Every combination "
                "of 2–4 pieces is filtered by the constraints and scored by the preferences "
                "in the active styling rules: score = passed preference weight ÷ total "
                "preference weight. Each outfit keeps a trace of every rule and the measured "
                "and recorded values it used."
            ),
            params={
                "rule_types": ["count", "colour_distance", "metric_difference", "combination"],
                "colour_difference": "CIEDE2000 between ground colours (largest cluster) or "
                "the closest colours above a share",
                "print_intensity": "M6 index, equal weights, z-scored within print pieces",
                "ranking": "score, then fewer pieces, then catalogue numbers",
            },
            limitations=(
                "The rules are opinions written down; a high score means the rules agree, "
                "not that an outfit is good.",
                "Colours are compared as measured from one photograph per piece, under that "
                "photograph's lighting.",
                "Pieces need a recorded type and measured colours and print to be used.",
                "Worn and rejected verdicts are recorded only; they never change a score.",
            ),
        )
    )
    return out
