"""The guided workflow's Discover step: four findings about the wardrobe, ready to present.

Nothing here is a new measurement or a new threshold. Every number comes from stored
results and records:

1. Colour palette (measured, across photographs). Every measured piece's colours, as the
   colour method extracted them from inside its confirmed cut-out (so backgrounds, skin and
   anything else left out of the cut-out are not counted), are grouped with Experiment 001's
   collection-palette method: weighted k-means in CIELAB, k by silhouette score, seed 42.
   Each piece weighs the same however large it is in its photograph (each colour's weight is
   its share of the piece ÷ the number of pieces). A group's swatch is its heaviest member:
   a colour as it was extracted, not an average.
2. Base and accent colours (measured, then classified). A piece's base colour is its single
   largest colour; every other colour of it is an accent. The owner can correct any colour
   (`colour_roles`, recorded). The same groups as (1); their weight split by role, so base
   and accent percentages add up to the whole palette.
3. Animal prints (recorded, per piece). Each piece with a print family counts once.
   Swatches are squares cropped from inside each piece's confirmed cut-out.
4. Shorts (per piece). A piece is shorts when its recorded category holds the word
   "shorts". Each one's own extracted colours; their palette grouped as in (1), over the
   shorts alone; and their print families, counted once per piece.

A section that cannot be supported yet says why and carries no numbers.
"""

from __future__ import annotations

import io
from collections import defaultdict
from typing import Annotated, Any, Literal

import cv2
import numpy as np
from fastapi import APIRouter, HTTPException, Response, status
from PIL import Image
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select

from wardrobe_lab.analysis.colour import nearest_name
from wardrobe_lab.analysis.colour_space import lab_from_srgb, srgb_from_hex
from wardrobe_lab.api.deps import SessionDep, StoreDep
from wardrobe_lab.experiments.e001_obsession import compute as e001c
from wardrobe_lab.experiments.e001_obsession import metrics
from wardrobe_lab.services import isolation, sessions, views
from wardrobe_lab.services import similarity as sim
from wardrobe_lab.storage.models import ColourRole, Item, Photo
from wardrobe_lab.vocab import PrintFamily

router = APIRouter(tags=["guide"])

Role = Literal["base", "accent"]
SWATCH_PX = 320  # served size of a print crop


class GuidePiece(BaseModel):
    id: int
    catalogue_number: int
    name: str | None
    type: str | None
    category: str | None
    print_family: str | None
    cutout: str | None
    swatch: str | None  # a square of the print from inside the confirmed cut-out
    measured: bool
    # Measured on a rectangle of its print chosen by the owner, not the whole piece.
    section: bool = False


# Words of the CSS colour names, to write "darkolivegreen" as "Dark olive green".
_WORDS = (
    "alice antique aqua aquamarine azure beige bisque black blanched almond blue violet "
    "brown burly wood cadet chartreuse chocolate coral cornflower cornsilk crimson cyan "
    "dark goldenrod green grey khaki magenta olive orange orchid red salmon sea slate "
    "turquoise deep pink sky dim dodger firebrick floral forest gainsboro ghost gold "
    "honeydew hot indian indigo ivory lavender blush lawn lemon chiffon light yellow lime "
    "linen maroon medium purple spring midnight mint cream misty rose moccasin navajo navy "
    "old lace drab pale papaya whip peach puff peru plum powder rebecca rosy royal saddle "
    "sandy seashell sienna silver snow steel tan teal thistle tomato wheat smoke white "
    "fuchsia gray"
)
_NAME_WORDS = frozenset(_WORDS.split())


def _spaced(css: str) -> str:
    """Splits a CSS colour name into words, fewest words first; unknown names stay whole."""
    best: list[list[str] | None] = [[]] + [None] * len(css)
    for j in range(1, len(css) + 1):
        for i in range(j):
            prev = best[i]
            fewer = best[j] is None or len(prev or []) + 1 < len(best[j] or [])
            if prev is not None and css[i:j] in _NAME_WORDS and fewer:
                best[j] = [*prev, css[i:j]]
    words = best[-1] or [css]
    return " ".join(words).capitalize()


def colour_name(hx: str) -> str:
    """The nearest CSS named colour (CIEDE2000) to an extracted colour, as words. Approximate:
    the same nearest-name rule the colour analysis reports, applied to the swatch's colour."""
    name, _, _ = nearest_name(lab_from_srgb(np.array(srgb_from_hex(hx), dtype=np.float64)))
    return _spaced(name)


class _Named(BaseModel):
    hex: str
    name: str = ""

    @model_validator(mode="after")
    def _name(self) -> _Named:
        if not self.name:
            self.name = colour_name(self.hex)
        return self


class ColourSwatch(_Named):
    hex: str  # a colour as extracted from one of the pieces
    share: float  # of all the colour measured across the pieces
    items: list[int]


class PaletteSection(BaseModel):
    kind: Literal["measured"] = "measured"
    available: bool
    reason: str | None = None
    n: int = 0
    colours: list[ColourSwatch] = []


class PieceColour(_Named):
    hex: str
    share: float  # of this piece
    role: Role
    corrected: bool  # the owner set this role


class PieceColours(BaseModel):
    item_id: int
    colours: list[PieceColour]


class RolesSection(BaseModel):
    kind: Literal["measured"] = "measured"
    available: bool
    reason: str | None = None
    n: int = 0
    base_share: float = 0
    accent_share: float = 0
    base: list[ColourSwatch] = []
    accent: list[ColourSwatch] = []
    pieces: list[PieceColours] = []
    corrections: int = 0
    stale_corrections: int = 0  # corrections whose colour is no longer measured


class FamilyRow(BaseModel):
    family: str
    count: int
    share: float
    items: list[int]


class PrintsSection(BaseModel):
    kind: Literal["recorded"] = "recorded"
    available: bool
    reason: str | None = None
    n: int = 0
    families: list[FamilyRow] = []


class ShortsPiece(BaseModel):
    item_id: int
    print_family: str | None
    measured: bool
    colours: list[PieceColour] = []


class ShortsSection(BaseModel):
    available: bool
    reason: str | None = None
    n: int = 0
    measured: int = 0
    colours: list[ColourSwatch] = []  # their palette, when enough of them are measured
    colours_reason: str | None = None
    families: list[FamilyRow] = []  # "none" counts pieces without a print
    pieces: list[ShortsPiece] = []


class GuideWaiting(BaseModel):
    item_id: int
    reason: str


class Technical(BaseModel):
    k: int = 0
    silhouette: dict[str, float] = {}
    seed: int = e001c.SEED
    k_max: int = e001c.K_MAX


class DiscoverOut(BaseModel):
    pieces_total: int
    measured: int
    min_n: int
    needs_details: list[int]
    waiting: list[GuideWaiting]
    basis_note: str | None
    palette: PaletteSection
    roles: RolesSection
    prints: PrintsSection
    shorts: ShortsSection
    technical: Technical
    pieces: list[GuidePiece]


class RoleIn(BaseModel):
    hex: Annotated[str, Field(pattern=r"^#[0-9A-Fa-f]{6}$")]
    role: Role | None  # null: back to the rule (largest colour is the base)


def _is_section(item: Item) -> bool:
    mask = item.primary_photo.current_mask
    ops: Any = (mask.corrections or {}).get("ops") if mask is not None else None
    return isinstance(ops, list) and any(isinstance(o, dict) and o.get("op") == "area" for o in ops)


def _confirmed(photo: Photo) -> Any:
    mask = photo.current_mask
    return mask if mask is not None and mask.status == "ok" and mask.confirmed_at else None


def _swatch_url(item: Item) -> str | None:
    photo = views.structure_photo(item)
    mask = _confirmed(photo)
    return None if mask is None else f"/api/guide/swatch/{item.id}?v={photo.id}-{mask.version}"


def _key(lab: Any) -> tuple[float, ...]:
    # The same rounding collection_palette uses to merge identical colours.
    return tuple(round(float(v), 6) for v in lab)


def colour_sections(
    specs: list[sim.Specimen], overrides: dict[int, dict[str, str]], min_n: int
) -> tuple[PaletteSection, RolesSection, Technical]:
    n = len(specs)
    if n < min_n:
        why = f"needs at least {min_n} measured pieces; {n} so far"
        return (
            PaletteSection(available=False, reason=why),
            RolesSection(available=False, reason=why),
            Technical(),
        )
    pal = metrics.collection_palette([s.palette for s in specs], k_max=e001c.K_MAX, seed=e001c.SEED)
    group_of = {tuple(p): g for p, g in zip(pal["points"], pal["labels"], strict=True)}
    k = len(pal["clusters"])
    # Per group: weight, items and heaviest member, overall and per role.
    mass = np.zeros(k)
    role_mass: dict[str, np.ndarray] = {"base": np.zeros(k), "accent": np.zeros(k)}
    roles3 = ("all", "base", "accent")
    items: dict[str, list[set[int]]] = {r: [set() for _ in range(k)] for r in roles3}
    best: dict[str, list[tuple[float, str]]] = {
        r: [(-1.0, "")] * k for r in ("all", "base", "accent")
    }
    pieces: list[PieceColours] = []
    used = 0
    for s in specs:
        total = sum(float(sh) for _, sh in s.palette)
        own = overrides.get(s.item_id, {})
        colours: list[PieceColour] = []
        for (lab, share), hx in zip(s.palette, s.hexes, strict=True):
            hx = hx.upper()
            w = float(share) / total / n
            g = group_of[_key(lab)]
            role: Role = own.get(hx) or ("base" if not colours else "accent")  # type: ignore[assignment]
            used += hx in own
            colours.append(
                PieceColour(hex=hx, share=float(share) / total, role=role, corrected=hx in own)
            )
            mass[g] += w
            role_mass[role][g] += w
            for r in ("all", role):
                items[r][g].add(s.item_id)
                if w > best[r][g][0]:
                    best[r][g] = (w, hx)
        pieces.append(PieceColours(item_id=s.item_id, colours=colours))

    def swatches(weights: np.ndarray, r: str) -> list[ColourSwatch]:
        order = sorted((g for g in range(k) if weights[g] > 0), key=lambda g: -weights[g])
        return [
            ColourSwatch(hex=best[r][g][1], share=float(weights[g]), items=sorted(items[r][g]))
            for g in order
        ]

    all_corrections = sum(len(v) for v in overrides.values())
    return (
        PaletteSection(available=True, n=n, colours=swatches(mass, "all")),
        RolesSection(
            available=True,
            n=n,
            base_share=float(role_mass["base"].sum()),
            accent_share=float(role_mass["accent"].sum()),
            base=swatches(role_mass["base"], "base"),
            accent=swatches(role_mass["accent"], "accent"),
            pieces=pieces,
            corrections=used,
            stale_corrections=all_corrections - used,
        ),
        Technical(k=pal["k"], silhouette=pal["silhouette"]),
    )


def print_section(pieces: list[GuidePiece], min_n: int) -> PrintsSection:
    printed = [p for p in pieces if p.print_family and p.print_family != PrintFamily.NONE.value]
    n = len(printed)
    if n < min_n:
        return PrintsSection(
            available=False, reason=f"needs at least {min_n} printed pieces; {n} so far"
        )
    by: dict[str, list[int]] = defaultdict(list)
    for p in printed:
        by[str(p.print_family)].append(p.id)
    rows = sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return PrintsSection(
        available=True,
        n=n,
        families=[
            FamilyRow(family=f, count=len(ids), share=len(ids) / n, items=sorted(ids))
            for f, ids in rows
        ],
    )


def is_shorts(category: str | None) -> bool:
    words = (category or "").lower().replace("-", " ").split()
    return "shorts" in words


def shorts_section(
    pieces: list[GuidePiece], specs: list[sim.Specimen], min_n: int
) -> ShortsSection:
    shorts = [p for p in pieces if is_shorts(p.category)]
    if not shorts:
        return ShortsSection(available=False, reason='no piece has the category "shorts" yet')
    ids = {p.id for p in shorts}
    measured = [s for s in specs if s.item_id in ids]
    own = {}
    for s in measured:
        total = sum(float(sh) for _, sh in s.palette)
        own[s.item_id] = [
            PieceColour(
                hex=hx.upper(),
                share=float(sh) / total,
                role="base" if i == 0 else "accent",
                corrected=False,
            )
            for i, ((_, sh), hx) in enumerate(zip(s.palette, s.hexes, strict=True))
        ]
    palette, _, _ = colour_sections(measured, {}, min_n)
    by: dict[str, list[int]] = defaultdict(list)
    for p in shorts:
        by[p.print_family or "not recorded"].append(p.id)
    rows = sorted(by.items(), key=lambda kv: (-len(kv[1]), kv[0]))
    return ShortsSection(
        available=True,
        n=len(shorts),
        measured=len(measured),
        colours=palette.colours,
        colours_reason=palette.reason,
        families=[
            FamilyRow(family=f, count=len(v), share=len(v) / len(shorts), items=sorted(v))
            for f, v in rows
        ],
        pieces=[
            ShortsPiece(
                item_id=p.id,
                print_family=p.print_family,
                measured=p.measured,
                colours=own.get(p.id, []),
            )
            for p in shorts
        ],
    )


def _overrides(session: SessionDep) -> dict[int, dict[str, str]]:
    out: dict[int, dict[str, str]] = defaultdict(dict)
    for r in session.scalars(select(ColourRole)):
        out[r.item_id][r.hex.upper()] = r.role
    return out


@router.get("/guide/discover", response_model=DiscoverOut)
def discover(session: SessionDep) -> DiscoverOut:
    items = sorted(session.scalars(select(Item)).unique().all(), key=lambda i: i.id)
    specs, excluded = sim.gather(session)
    measured = {s.item_id for s in specs}
    pieces = []
    needs_details = []
    for item in items:
        rec = item.record
        fam = rec.print_family.value if rec and rec.print_family else None
        typ = rec.type.value if rec and rec.type else None
        if fam is None or typ is None:
            needs_details.append(item.id)
        pieces.append(
            GuidePiece(
                id=item.id,
                catalogue_number=item.catalogue_number,
                name=rec.name if rec else None,
                type=typ,
                category=rec.category if rec else None,
                print_family=fam,
                cutout=views.cutout_url(item.primary_photo),
                swatch=_swatch_url(item),
                measured=item.id in measured,
                section=_is_section(item),
            )
        )
    palette, roles, technical = colour_sections(specs, _overrides(session), e001c.MIN_N)
    basis = sessions.basis_mix(session, [s.inputs for s in specs]) if specs else None
    return DiscoverOut(
        pieces_total=len(items),
        measured=len(specs),
        min_n=e001c.MIN_N,
        needs_details=needs_details,
        waiting=[GuideWaiting(item_id=x["item_id"], reason=x["reason"]) for x in excluded],
        basis_note=basis["note"] if basis else None,
        palette=palette,
        roles=roles,
        prints=print_section(pieces, e001c.MIN_N),
        shorts=shorts_section(pieces, specs, e001c.MIN_N),
        technical=technical,
        pieces=pieces,
    )


@router.put("/guide/colour-roles/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def set_colour_role(item_id: int, body: RoleIn, session: SessionDep) -> Response:
    """Correct one measured colour of a piece to base or accent, or (role null) return it to
    the rule. The colour must be one the piece's current palette holds."""
    item = session.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such specimen")
    spec = sim.specimen_of(item)
    hx = body.hex.upper()
    if isinstance(spec, str) or hx not in {h.upper() for h in spec.hexes}:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, f"{hx} is not a measured colour of this piece"
        )
    row = next((r for r in item.colour_roles if r.hex.upper() == hx), None)
    if body.role is None:
        if row is not None:
            item.colour_roles.remove(row)
    elif row is None:
        item.colour_roles.append(ColourRole(hex=hx, role=body.role))
    else:
        row.role = body.role
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


def inscribed_square(mask: np.ndarray) -> tuple[int, int, int] | None:
    """The square (x, y, side) centred where the mask is widest, inside the largest disc that
    fits in it, so every pixel of the square belongs to the piece."""
    dist = cv2.distanceTransform(mask.astype(np.uint8), cv2.DIST_L2, 5)
    y, x = np.unravel_index(int(np.argmax(dist)), dist.shape)
    side = int(float(dist[y, x]) * np.sqrt(2)) - 2
    if side < 8:
        return None
    return int(x) - side // 2, int(y) - side // 2, side


@router.get(
    "/guide/swatch/{item_id}",
    response_class=Response,
    responses={200: {"content": {"image/jpeg": {}}}},
)
def swatch(item_id: int, session: SessionDep, store: StoreDep) -> Response:
    """A square of the piece's print, cropped from inside its confirmed cut-out on the
    photograph its print is measured from."""
    item = session.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no such specimen")
    photo = views.structure_photo(item)
    mask = _confirmed(photo)
    if mask is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "the cut-out is not confirmed yet")
    pixels, _ = isolation.load_working(store, photo)
    sq = inscribed_square(isolation.load_mask(store, photo, mask.version))
    if sq is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "the cut-out is too small to crop")
    x, y, side = sq
    crop = Image.fromarray(pixels[y : y + side, x : x + side]).resize(
        (SWATCH_PX, SWATCH_PX), Image.Resampling.LANCZOS
    )
    buf = io.BytesIO()
    crop.save(buf, "JPEG", quality=90)
    return Response(
        buf.getvalue(), media_type="image/jpeg", headers={"Cache-Control": "private, no-cache"}
    )
