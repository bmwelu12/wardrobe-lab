"""Descriptions of every method, for the Methods page and exports.

Analyzers describe themselves (name, version, params, summary, limitations); the two
preparation steps that are not analyzers are described here.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

from wardrobe_lab.analysis import base
from wardrobe_lab.analysis import segmentation as seg
from wardrobe_lab.analysis.normalise import NORMALISE_VERSION

Stage = Literal["preparation", "isolation", "measurement"]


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
                "No colour correction: colours are as the camera recorded them.",
                "Photographs smaller than the working size are kept as they are and flagged "
                "low resolution.",
            ),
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
    return out
