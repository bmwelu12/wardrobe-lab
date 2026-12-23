"""Content Studio: scene templates, pinned bindings and their resolution.

A scene never stores a measured value. It stores references (bindings) to stored
records and results, pinned to the versions current when they were set. `resolve`
reads them for every preview and export and reports the scene's status:

- ok: every reference resolves and is the current version;
- stale: it resolves, but a newer mask or measurement exists (the owner chooses
  whether to update);
- missing: something the template needs has not been measured yet;
- broken: a pinned reference no longer exists (e.g. the item was deleted).

Missing and broken block export.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from wardrobe_lab.experiments import REGISTRY as EXPERIMENTS
from wardrobe_lab.services import experiments as exps
from wardrobe_lab.services import outfits as outfit_svc
from wardrobe_lab.services import similarity as sim
from wardrobe_lab.services import views
from wardrobe_lab.storage.models import (
    AnalysisResult,
    CollectionSnapshot,
    Item,
    OutfitRecommendation,
    OutfitRun,
    Photo,
    Scene,
    Storyboard,
    StudioMedia,
)

Status = Literal["ok", "stale", "missing", "broken"]
COLOUR = "colour.kmeans_lab"
STRUCTURE = "print.structure"
TEXTURE = "texture.glcm_fft"
MOTIFS_IN_SCENE = 400  # largest motifs passed to templates (the full list stays in the result)

# Video timing. Frames are the unit: durations come in 0.1 s steps, three frames each.
FPS = 30
TRANSITION_FRAMES = 12  # 0.4 s, capped at half of the shorter neighbouring scene
TRANSITIONS = ("cut", "dissolve", "wipe")
LENGTH_RANGE_S = (30, 60)  # what a short video of this series should run


@dataclass(frozen=True)
class Template:
    name: str
    label: str
    needs_item: bool
    needs_colour: bool
    default_text: dict[str, str]
    animated: bool = False
    needs_print: bool = False
    items: tuple[int, int] = (0, 0)  # for multi-specimen templates: (min, max) specimens
    needs_finding: bool = False  # collection insight: one experiment finding
    needs_outfit: bool = False  # outfit application: a recommendation or chosen pieces
    needs_media: bool = False  # your footage: a clip or photo of yours, nothing measured


TEMPLATES: dict[str, Template] = {
    t.name: t
    for t in [
        Template(
            "title",
            "Experiment title card",
            needs_item=False,
            needs_colour=False,
            default_text={
                "kicker": "Experiment {number}",
                "title": "{title}",
                "subtitle": "{question}",
            },
        ),
        Template(
            "specimen",
            "Specimen card",
            needs_item=True,
            needs_colour=True,
            default_text={"annotation": ""},
        ),
        Template(
            "colour",
            "Colour extraction",
            needs_item=True,
            needs_colour=True,
            default_text={
                "headline": "Colour extraction",
                "caption": "{k} colours. The ground, {colour.1}, covers {share.1}.",
            },
            animated=True,
        ),
        Template(
            "pattern",
            "Pattern analysis",
            needs_item=True,
            needs_colour=True,
            needs_print=True,
            default_text={
                "headline": "Pattern analysis",
                "caption": "{motifs} motifs, a median {motif_size} each. "
                "Edges cover {edge_density} of the surface.",
            },
            animated=True,
        ),
        Template(
            "compare",
            "Garment comparison",
            needs_item=False,
            needs_colour=True,
            needs_print=True,
            default_text={
                "headline": "Side by side",
                "caption": "{a} and {b}: similarity {similarity}, {shared} shared colours.",
            },
            items=(2, 4),
        ),
        Template(
            "insight",
            "Collection insight",
            needs_item=False,
            needs_colour=False,
            default_text={
                "headline": "{title}",
                "caption": "{reading}",
            },
            needs_finding=True,
        ),
        Template(
            "outfit",
            "Outfit application",
            needs_item=False,
            needs_colour=False,
            default_text={
                "headline": "{title}",
                "caption": "Score {score}: the share of the rules' preference weight it earns.",
            },
            needs_outfit=True,
        ),
        Template(
            "footage",
            "Your footage",
            needs_item=False,
            needs_colour=False,
            default_text={"caption": ""},
            needs_media=True,
        ),
        Template(
            "closing",
            "Closing card",
            needs_item=False,
            needs_colour=False,
            default_text={
                "headline": "Next: Experiment 002",
                "signoff": "The Wardrobe Lab",
            },
        ),
    ]
}


class StudioError(ValueError):
    pass


@dataclass
class Resolved:
    status: Status = "ok"
    issues: list[dict[str, str]] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    tokens: dict[str, dict[str, str]] = field(default_factory=dict)
    sources: list[dict[str, Any]] = field(default_factory=list)

    def flag(self, status: Status, message: str) -> None:
        order = ["ok", "stale", "missing", "broken"]
        if order.index(status) > order.index(self.status):
            self.status = status
        level = "block" if status in ("missing", "broken") else "warn"
        self.issues.append({"level": level, "message": message})

    def token(self, name: str, value: str, kind: str, source: str) -> None:
        self.tokens[name] = {"value": value, "kind": kind, "source": source}


def _pct(x: float) -> str:
    return f"{x * 100:.1f}%"


def _counts(session: Session) -> tuple[int, int]:
    items = session.scalars(select(Item)).unique().all()
    measured = 0
    for i in items:
        photo = i.primary_photo
        mask = photo.current_mask
        r = photo.current_result(COLOUR)
        if mask is not None and r is not None and r.mask_id == mask.id and r.status == "ok":
            measured += 1
    return len(items), measured


# --- pinning ------------------------------------------------------------------------


def current_bindings(
    session: Session, template: Template, item: Item | None, photo_id: int | None = None
) -> dict[str, Any]:
    """Pins a specimen scene to the current results of one photograph of the specimen (M14:
    the owner picks which; by default the primary one)."""
    if template.name == "title":
        specimens, measured = _counts(session)
        return {"experiment": "e001", "specimens": specimens, "colour_measured": measured}
    if not template.needs_item:
        return {}
    if item is None:
        raise StudioError(f"the {template.label.lower()} needs a specimen")
    photo = item.photo(photo_id)
    if photo is None:
        raise StudioError(f"No. {item.catalogue_number:03d} has no photograph {photo_id}")
    mask = photo.current_mask
    bindings: dict[str, Any] = {
        "item": item.id,
        "photo": photo.id,
        "mask_version": None,
        "colour_result": None,
        "print_result": None,
        "texture_result": None,
    }
    if mask is None or mask.status != "ok":
        return bindings
    bindings["mask_version"] = mask.version
    r = photo.current_result(COLOUR)
    if r is None or r.mask_id != mask.id or r.status != "ok":
        return bindings
    bindings["colour_result"] = r.id
    s = photo.current_result(STRUCTURE)
    if (
        s is not None
        and s.mask_id == mask.id
        and s.status == "ok"
        and (s.summary or {}).get("inputs") == {COLOUR: r.id}
    ):
        bindings["print_result"] = s.id
    t = photo.current_result(TEXTURE)
    if t is not None and t.mask_id == mask.id and t.status == "ok":
        bindings["texture_result"] = t.id
    return bindings


def pinned_photo(item: Item, b: Mapping[str, Any]) -> Photo | None:
    """The photograph a scene's bindings name. Scenes pinned before M14 name none: they
    showed the item's only photograph, which kept the item's id."""
    pid = b.get("photo")
    if pid is None:
        return next((p for p in item.photos if p.id == item.id), item.primary_photo)
    return next((p for p in item.photos if p.id == int(pid)), None)


def specimen_bindings(session: Session, item: Item) -> dict[str, Any]:
    """A specimen's similarity features pinned: the results of the photographs they come
    from. A specimen without features is pinned like a single-specimen scene, so the
    comparison can say what is missing."""
    spec = sim.specimen_of(item)
    if isinstance(spec, str):
        return current_bindings(session, TEMPLATES["pattern"], item)
    colour = session.get(AnalysisResult, spec.colour_result)
    assert colour is not None
    return {
        "item": item.id,
        "photo": colour.photo_id,
        "mask_version": colour.mask.version,
        "colour_result": spec.colour_result,
        "colour_results": list(spec.colours),
        "print_result": spec.print_result,
        "texture_result": spec.texture_result,
    }


def _pinned_key(b: Mapping[str, Any]) -> tuple[Any, ...]:
    colours = tuple(int(c) for c in b.get("colour_results") or [b["colour_result"]])
    return (int(b["item"]), colours, b.get("print_result"), b.get("texture_result"))


def _items(session: Session, template: Template, item_ids: list[int] | None) -> list[Item]:
    lo, hi = template.items
    ids = list(dict.fromkeys(item_ids or []))
    if not lo <= len(ids) <= hi:
        raise StudioError(f"the {template.label.lower()} shows {lo} to {hi} different specimens")
    found: list[Item] = []
    for i in ids:
        item = session.get(Item, i)
        if item is None:
            raise StudioError(f"no specimen with id {i}")
        found.append(item)
    return found


def multi_bindings(session: Session, template: Template, items: list[Item]) -> dict[str, Any]:
    """Pins each specimen's features (the results of the photographs they come from,
    services/views.py) and the similarity snapshot that holds them all."""
    pinned = [specimen_bindings(session, item) for item in items]
    snap_id: int | None = None
    try:
        snap = sim.snapshot(session, sim.DEFAULT_WEIGHTS)
    except ValueError:
        snap = None
    if snap is not None:
        held = {sim.input_key(x) for x in snap.inputs}
        if all(b["print_result"] is not None and _pinned_key(b) in held for b in pinned):
            snap_id = snap.id
    return {"items": pinned, "snapshot": snap_id, "weights": dict(sim.DEFAULT_WEIGHTS)}


def insight_bindings(session: Session, experiment: str, finding: str | None) -> dict[str, Any]:
    """Pins one finding to the experiment snapshot of the collection as it is now."""
    try:
        exp = exps.get(experiment)
    except KeyError:
        raise StudioError(f"unknown experiment {experiment!r}") from None
    snap = exps.run(session, exp, {})
    values: dict[str, Any] = dict(snap.values)
    found: list[dict[str, Any]] = values["findings"]
    keys = [str(f["key"]) for f in found]
    if finding not in keys:
        raise StudioError(f"the collection insight needs one of these findings: {', '.join(keys)}")
    return {"experiment": exp.id, "finding": finding, "snapshot": snap.id}


def outfit_bindings(
    session: Session, recommendation: int | None, item_ids: list[int] | None
) -> dict[str, Any]:
    """Pins a stored recommendation (default: the current top outfit), or the pieces the
    owner chose (an override), to the rules and inputs as they are now."""
    rule_set = outfit_svc.active_rule_set(session)
    if item_ids:
        ids = sorted(set(item_ids))
        try:
            got = outfit_svc.evaluate(session, ids)
        except ValueError as e:
            raise StudioError(str(e)) from None
        return {
            "override": True,
            "items": ids,
            "rule_set": rule_set.id,
            "fingerprint": got["fingerprint"],
        }
    if recommendation is None:
        run = outfit_svc.run(session)
        if not run.recommendations:
            raise StudioError("the styling rules recommend no outfits yet (see Outfits)")
        rec = run.recommendations[0]
    else:
        found = session.get(OutfitRecommendation, recommendation)
        if found is None:
            raise StudioError(f"no outfit recommendation {recommendation}")
        rec = found
    return {
        "override": False,
        "recommendation": rec.id,
        "run": rec.run_id,
        "rule_set": rec.run.rule_set_id,
        "fingerprint": rec.run.fingerprint,
    }


def add_scene(
    session: Session,
    board: Storyboard,
    template_name: str,
    item_id: int | None,
    item_ids: list[int] | None = None,
    finding: str | None = None,
    recommendation: int | None = None,
    media: StudioMedia | None = None,
    photo_id: int | None = None,
) -> Scene:
    template = TEMPLATES.get(template_name)
    if template is None:
        raise StudioError(f"unknown template {template_name!r}")
    if media is not None and media.kind == "audio":
        raise StudioError("a scene shows a clip or a photo; audio goes on the voiceover")
    if template.needs_media:
        bindings: dict[str, Any] = {}
    elif template.needs_outfit:
        bindings = outfit_bindings(session, recommendation, item_ids)
    elif template.needs_finding:
        bindings = insight_bindings(session, board.experiment_id, finding)
    elif template.items[1]:
        bindings = multi_bindings(session, template, _items(session, template, item_ids))
    else:
        item = session.get(Item, item_id) if item_id is not None else None
        if item_id is not None and item is None:
            raise StudioError(f"no specimen with id {item_id}")
        bindings = current_bindings(session, template, item, photo_id)
    scene = Scene(
        storyboard_id=board.id,
        position=max((s.position for s in board.scenes), default=-1) + 1,
        template=template.name,
        text=dict(template.default_text),
        bindings=bindings,
        duration_ms=6000 if template.animated else 4000,
        media_id=media.id if media is not None else None,
    )
    session.add(scene)
    board.scenes.append(scene)
    board.version += 1
    session.commit()
    return scene


def update_bindings(session: Session, scene: Scene) -> Scene:
    template = TEMPLATES[scene.template]
    scene.storyboard.version += 1
    if template.needs_media:
        session.commit()
        return scene
    if scene.bindings.get("awaiting"):
        # A default-board scene made before its data existed: bind it to the data now.
        scene.bindings = _default_bindings(session, template)
        if scene.bindings.get("awaiting"):
            raise StudioError(str(_AWAITING[str(scene.bindings["awaiting"])]))
        session.commit()
        return scene
    if template.needs_outfit:
        b = scene.bindings
        if b.get("override"):
            raw = b.get("items")
            ids = [int(x) for x in raw] if isinstance(raw, list) else []
            scene.bindings = outfit_bindings(session, None, ids)
        else:
            # The same pieces in the current run if still recommended; else its top outfit.
            old = session.get(OutfitRecommendation, int(str(b.get("recommendation") or 0)))
            run = outfit_svc.run(session)
            same = next(
                (r for r in run.recommendations if old and r.item_ids == old.item_ids), None
            )
            scene.bindings = outfit_bindings(session, same.id if same else None, None)
        session.commit()
        return scene
    if template.needs_finding:
        b = scene.bindings
        scene.bindings = insight_bindings(session, str(b.get("experiment")), str(b.get("finding")))
        session.commit()
        return scene
    if template.items[1]:
        raw = scene.bindings.get("items")
        ids = [int(b["item"]) for b in raw] if isinstance(raw, list) else []
        items = [i for i in (session.get(Item, x) for x in ids) if i is not None]
        if len(items) < template.items[0]:
            raise StudioError("a specimen this scene shows no longer exists")
        scene.bindings = multi_bindings(session, template, items)
        session.commit()
        return scene
    item_id = scene.bindings.get("item")
    item = session.get(Item, int(str(item_id))) if item_id is not None else None
    if template.needs_item and item is None:
        raise StudioError("the specimen this scene shows no longer exists")
    photo = None if item is None else pinned_photo(item, scene.bindings)
    scene.bindings = current_bindings(session, template, item, None if photo is None else photo.id)
    session.commit()
    return scene


def set_photo(session: Session, scene: Scene, photo_id: int) -> Scene:
    """Show another photograph of the scene's specimen: pins that photograph's current
    results (a single-specimen scene only)."""
    template = TEMPLATES[scene.template]
    if not template.needs_item or template.items[1]:
        raise StudioError("only a scene of one specimen shows a chosen photograph")
    item = session.get(Item, int(str(scene.bindings.get("item"))))
    if item is None:
        raise StudioError("the specimen this scene shows no longer exists")
    scene.bindings = current_bindings(session, template, item, photo_id)
    scene.storyboard.version += 1
    session.commit()
    return scene


# --- resolution ---------------------------------------------------------------------


def resolve(session: Session, scene: Scene) -> Resolved:
    out = Resolved()
    template = TEMPLATES.get(scene.template)
    if template is None:
        out.flag("broken", f"unknown template {scene.template!r}")
        return out
    _resolve_media(scene, template, out)
    b = scene.bindings
    if b.get("awaiting"):
        out.flag("missing", _AWAITING.get(str(b["awaiting"]), "waiting for data"))
        return out
    if template.needs_media:
        return out
    if template.name == "title":
        _resolve_title(session, b, out)
    elif template.needs_outfit:
        _resolve_outfit(session, b, out)
    elif template.needs_finding:
        _resolve_insight(session, b, out)
    elif template.items[1]:
        _resolve_compare(session, template, b, out)
    elif template.needs_item:
        _resolve_item(session, template, b, out)
    return out


def _resolve_title(session: Session, b: dict[str, Any], out: Resolved) -> None:
    exp = EXPERIMENTS.get(str(b.get("experiment")))
    if exp is None:
        out.flag("broken", f"unknown experiment {b.get('experiment')!r}")
        return
    out.data["experiment"] = {
        "id": exp.id,
        "number": exp.number,
        "title": exp.title,
        "question": exp.question,
    }
    src = f"Experiment {exp.number} definition (EXPERIMENTS.md)"
    out.token("number", exp.number, "recorded", src)
    out.token("title", exp.title, "recorded", src)
    out.token("question", exp.question, "recorded", src)
    specimens, measured = int(b.get("specimens", 0)), int(b.get("colour_measured", 0))
    out.data["counts"] = {"specimens": specimens, "colour_measured": measured}
    out.token("specimens", str(specimens), "recorded", "specimens in the archive")
    out.token("measured", str(measured), "measured", "specimens with a colour measurement")
    out.sources.append({"kind": "experiment", "label": src})
    out.sources.append(
        {
            "kind": "count",
            "label": f"{specimens} specimens, {measured} colour-measured, when pinned",
        }
    )
    now = _counts(session)
    if now != (specimens, measured):
        out.flag(
            "stale",
            f"the archive now has {now[0]} specimens, {now[1]} colour-measured "
            f"(pinned: {specimens}, {measured})",
        )


def _resolve_item(session: Session, template: Template, b: dict[str, Any], out: Resolved) -> None:
    item = session.get(Item, int(b["item"])) if b.get("item") is not None else None
    if item is None:
        out.flag("broken", "the specimen this scene shows has been deleted")
        return
    rec = item.record
    label = f"No. {item.catalogue_number:03d}"
    out.data["item"] = {
        "id": item.id,
        "catalogue_number": item.catalogue_number,
        "name": rec.name if rec else None,
        "category": rec.category if rec else None,
        "type": rec.type.value if rec and rec.type else None,
        "print_family": rec.print_family.value if rec and rec.print_family else None,
    }
    out.token("catalogue", label, "recorded", "catalogue number")
    for key, value in (
        ("name", rec.name if rec else None),
        ("category", rec.category if rec else None),
        ("print_family", out.data["item"]["print_family"]),
    ):
        if value:
            out.token(key, str(value), "recorded", f"your record for {label}")

    photo = pinned_photo(item, b)
    if photo is None:
        out.flag("broken", f"photograph {b.get('photo')} of {label} has been deleted")
        return
    if len(item.photos) > 1:
        out.data["photo"] = {"id": photo.id, "kind": photo.kind, "primary": photo.is_primary}
    mv = b.get("mask_version")
    if mv is None:
        out.flag("missing", f"{label} is not isolated yet (§ 2)")
        return
    mask = next((m for m in photo.masks if m.version == int(mv)), None)
    if mask is None or mask.status != "ok":
        out.flag("broken", f"mask v{mv} of {label} no longer exists")
        return
    quality: dict[str, Any] = dict(mask.quality or {})
    coverage = float(quality.get("coverage", 0.0))
    base = f"/api/items/{item.id}"
    out.data["mask"] = {
        "version": mask.version,
        "coverage": coverage,
        "warnings": len(quality.get("warnings") or []),
        "cutout": f"{base}/masks/{mask.version}/files/cutout{views.photo_query(photo)}",
        "working": f"{base}/files/working{views.photo_query(photo)}",
        "width": photo.working_width,
        "height": photo.working_height,
    }
    msrc = f"{mask.method} v{mask.method_version} · mask v{mask.version}"
    out.token("coverage", _pct(coverage), "measured", msrc)
    out.sources.append(
        {
            "kind": "mask",
            "label": msrc,
            "analyzer": mask.method,
            "version": mask.method_version,
            "mask_version": mask.version,
            "input_hash": mask.input_sha256,
            "created_at": mask.created_at.isoformat(),
        }
    )
    current = photo.current_mask
    if current is not None and current.status == "ok" and current.version != mask.version:
        out.flag("stale", f"{label} has a newer mask (v{current.version}; pinned v{mask.version})")
    if out.data["mask"]["warnings"]:
        out.issues.append(
            {"level": "warn", "message": f"mask v{mask.version} of {label} has isolation warnings"}
        )

    rid = b.get("colour_result")
    if rid is None:
        if template.needs_colour:
            out.flag("missing", f"colour of {label} is not measured yet (§ 3)")
        return
    r = session.get(AnalysisResult, int(rid))
    if r is None or r.photo_id != photo.id or r.status != "ok" or r.values is None:
        out.flag("broken", f"colour result {rid} of {label} no longer exists")
        return
    v: dict[str, Any] = dict(r.values)
    clusters = v["clusters"]
    out.data["colour"] = {
        "result_id": r.id,
        "version": r.version,
        "k": v["k"],
        "n_pixels": v["n_pixels"],
        "clusters": [
            {"hex": c["hex"], "share": c["share"], "name": c["name"], "lab": c["lab"]}
            for c in clusters
        ],
        "samples": [row[:3] for row in v["samples"]["rows"]],
    }
    csrc = f"{r.analyzer} v{r.version} · result {r.id}"
    out.token("k", str(v["k"]), "measured", csrc)
    out.token("pixels", f"{v['n_pixels']:,}", "measured", csrc)
    for i, c in enumerate(clusters, start=1):
        out.token(f"hex.{i}", c["hex"], "measured", csrc)
        out.token(f"share.{i}", _pct(c["share"]), "measured", csrc)
        out.token(f"colour.{i}", c["name"], "measured", f"{csrc} · nearest CSS name")
    out.sources.append(
        {
            "kind": "result",
            "label": csrc,
            "analyzer": r.analyzer,
            "version": r.version,
            "result_id": r.id,
            "mask_version": mask.version,
            "params_hash": r.params_hash,
            "input_hash": r.input_hash,
            "created_at": r.created_at.isoformat(),
        }
    )
    latest = photo.current_result(COLOUR)
    if latest is not None and latest.id != r.id and latest.status == "ok":
        out.flag("stale", f"{label} has a newer colour measurement (result {latest.id})")
    _resolve_print(session, template, b, photo, label, mask.version, out)


def _fmt(x: float | None, nd: int, suffix: str = "") -> str:
    return "—" if x is None else f"{x:,.{nd}f}{suffix}"


def _result_source(r: AnalysisResult, mask_version: int) -> dict[str, Any]:
    return {
        "kind": "result",
        "label": f"{r.analyzer} v{r.version} · result {r.id}",
        "analyzer": r.analyzer,
        "version": r.version,
        "result_id": r.id,
        "mask_version": mask_version,
        "params_hash": r.params_hash,
        "input_hash": r.input_hash,
        "created_at": r.created_at.isoformat(),
    }


def _pinned(
    session: Session, photo: Photo, rid: Any, analyzer: str, label: str, out: Resolved
) -> AnalysisResult | None:
    r = session.get(AnalysisResult, int(rid))
    if r is None or r.photo_id != photo.id or r.analyzer != analyzer or r.status != "ok":
        out.flag("broken", f"{analyzer} result {rid} of {label} no longer exists")
        return None
    latest = photo.current_result(analyzer)
    if latest is not None and latest.id != r.id and latest.status == "ok":
        out.flag("stale", f"{label} has a newer {analyzer} measurement (result {latest.id})")
    return r


def _resolve_print(
    session: Session,
    template: Template,
    b: dict[str, Any],
    photo: Photo,
    label: str,
    mask_version: int,
    out: Resolved,
) -> None:
    """Print structure and texture: required by the pattern template, optional elsewhere."""
    base = f"/api/items/{photo.item_id}/results"
    sid, tid = b.get("print_result"), b.get("texture_result")
    if sid is None or tid is None:
        if template.needs_print:
            out.flag("missing", f"the print of {label} is not measured yet (§ 4)")
        return
    s = _pinned(session, photo, sid, STRUCTURE, label, out)
    t = _pinned(session, photo, tid, TEXTURE, label, out)
    if s is None or t is None or s.values is None or t.values is None:
        return
    sv: dict[str, Any] = dict(s.values)
    tv: dict[str, Any] = dict(t.values)
    motifs, edges, contrast = sv["motifs"], sv["edges"], sv["contrast"]
    darkest = contrast.get("ground_darkest_print")
    fft = tv["fft"]
    out.data["print"] = {
        "result_id": s.id,
        "version": s.version,
        "edges": f"{base}/{s.id}/files/edges",
        "print_layer": f"{base}/{s.id}/files/print_layer",
        "print_share": sv["print_share"],
        "motif_count": motifs["count"],
        "motif_density": motifs["density_per_10k"],
        "motif_area_median": motifs["area_median_px"],
        "motif_diameter": motifs["diameter_median_px"],
        "edge_density": edges["density"],
        "contrast_rms": contrast["rms"],
        "michelson": contrast["michelson"],
        "ground_darkest_delta_e": None if darkest is None else darkest["delta_e00"],
        "motifs": motifs["rows"][:MOTIFS_IN_SCENE],
    }
    out.data["texture"] = {
        "result_id": t.id,
        "version": t.version,
        "entropy_bits": tv["entropy_bits"],
        "glcm_contrast": tv["glcm"]["mean"]["contrast"],
        "glcm_homogeneity": tv["glcm"]["mean"]["homogeneity"],
        "high_freq_rms": fft.get("high_freq_rms"),
        "high_freq_share": fft["high_freq_share"],
        "period_px": fft["period_px"],
        "peak_prominence": fft["peak_prominence"],
        "patch": fft["patch"],
        "spectrum": f"{base}/{t.id}/files/spectrum" if "spectrum" in t.artefacts else None,
    }
    ssrc = f"{s.analyzer} v{s.version} · result {s.id}"
    tsrc = f"{t.analyzer} v{t.version} · result {t.id}"
    out.token("motifs", f"{motifs['count']:,}", "measured", ssrc)
    out.token(
        "motif_density", _fmt(motifs["density_per_10k"], 2), "measured", f"{ssrc} · per 10,000 px"
    )
    out.token(
        "motif_size", _fmt(motifs["area_median_px"], 0, " px"), "measured", f"{ssrc} · median area"
    )
    out.token("motif_diameter", _fmt(motifs["diameter_median_px"], 0, " px"), "measured", ssrc)
    out.token("edge_density", _pct(edges["density"]), "measured", ssrc)
    out.token("contrast", _fmt(contrast["rms"], 2), "measured", f"{ssrc} · RMS contrast of L*")
    out.token("michelson", _fmt(contrast["michelson"], 2), "measured", ssrc)
    if darkest is not None:
        out.token(
            "delta_e",
            _fmt(darkest["delta_e00"], 1),
            "measured",
            f"{ssrc} · ΔE00 ground ↔ darkest print",
        )
    out.token("entropy", _fmt(tv["entropy_bits"], 2, " bits"), "measured", tsrc)
    out.token("glcm_contrast", _fmt(tv["glcm"]["mean"]["contrast"], 2), "measured", tsrc)
    if fft.get("high_freq_rms") is not None:
        out.token(
            "hf_energy",
            _fmt(fft["high_freq_rms"], 2, " L*"),
            "measured",
            f"{tsrc} · RMS above 0.1 cycles/px",
        )
    if fft["high_freq_share"] is not None:
        out.token(
            "hf_share", _pct(fft["high_freq_share"]), "measured", f"{tsrc} · above 0.1 cycles/px"
        )
    if fft["period_px"] is not None:
        out.token("period", _fmt(fft["period_px"], 1, " px"), "measured", f"{tsrc} · FFT peak")
    out.sources.append(_result_source(s, mask_version))
    out.sources.append(_result_source(t, mask_version))


def _crop(
    samples: list[list[float]], width: int, height: int, margin: float = 0.06
) -> dict[str, float]:
    """Bounding box of the colour samples (all inside the mask), with a margin: the part of
    the frame the specimen occupies. The whole frame when there are no samples."""
    if not samples:
        return {"x": 0, "y": 0, "width": width, "height": height}
    xs = [r[0] for r in samples]
    ys = [r[1] for r in samples]
    m = margin * max(max(xs) - min(xs), max(ys) - min(ys))
    x0, y0 = max(0.0, min(xs) - m), max(0.0, min(ys) - m)
    x1, y1 = min(float(width), max(xs) + m), min(float(height), max(ys) + m)
    return {"x": x0, "y": y0, "width": max(1.0, x1 - x0), "height": max(1.0, y1 - y0)}


def _ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _resolve_compare(
    session: Session, template: Template, b: dict[str, Any], out: Resolved
) -> None:
    """Two to four specimens from one similarity snapshot: palettes, flows, distances."""
    pinned_items = b.get("items")
    if not isinstance(pinned_items, list) or not pinned_items:
        out.flag("broken", "this comparison names no specimens")
        return
    labels = [f"No. {int(x['item']):03d}" for x in pinned_items]
    items: list[Item] = []
    for x, label in zip(pinned_items, labels, strict=True):
        item = session.get(Item, int(x["item"]))
        if item is None:
            out.flag("broken", f"{label} has been deleted")
            return
        items.append(item)
    sid = b.get("snapshot")
    if sid is None:
        missing = [
            label
            for x, label in zip(pinned_items, labels, strict=True)
            if x.get("print_result") is None or x.get("texture_result") is None
        ]
        reason = (
            f"the print of {', '.join(missing)} is not measured yet (§ 4)"
            if missing
            else f"similarity needs at least {sim.MIN_N} specimens with print measured"
        )
        out.flag("missing", reason)
        return
    snap = session.get(CollectionSnapshot, int(sid))
    if snap is None:
        out.flag("broken", f"similarity snapshot {sid} no longer exists")
        return
    v: dict[str, Any] = dict(snap.values)
    ids: list[int] = v["item_ids"]
    idx = []
    for x, label in zip(pinned_items, labels, strict=True):
        if int(x["item"]) not in ids:
            out.flag("broken", f"{label} is not in similarity snapshot {snap.id}")
            return
        idx.append(ids.index(int(x["item"])))
    weights = v["weights"]
    ssrc = f"similarity v{snap.method_version} · snapshot {snap.id} · n = {len(ids)}"

    scene_items = []
    for item, x, i, label in zip(items, pinned_items, idx, labels, strict=True):
        rec = item.record
        mv = x.get("mask_version")
        colour = session.get(AnalysisResult, int(x["colour_result"]))
        cv: dict[str, Any] = dict(colour.values) if colour and colour.values is not None else {}
        samples: list[list[float]] = cv["samples"]["rows"] if cv else []
        shown = colour.photo if colour is not None else item.primary_photo
        scene_items.append(
            {
                "crop": _crop(samples, shown.working_width, shown.working_height),
                "id": item.id,
                "catalogue_number": item.catalogue_number,
                "name": rec.name if rec else None,
                "cutout": views.cutout_url(shown, None if mv is None else int(mv)),
                "width": shown.working_width,
                "height": shown.working_height,
                "palette": [
                    {"hex": p["hex"], "share": p["share"], "lab": p["lab"]}
                    for p in v["features"][i]["palette"]
                ],
            }
        )
        latest = sim.specimen_of(item)
        if isinstance(latest, str) or latest.key != _pinned_key(x):
            out.flag("stale", f"{label} has newer measurements than this comparison")
    threshold = float(v["threshold"]["value"])
    pairs = []
    for p in range(len(idx)):
        for q in range(p + 1, len(idx)):
            i, j = idx[p], idx[q]
            fa, fb = v["features"][i]["palette"], v["features"][j]["palette"]
            _, flow, cost = sim.palette_emd(
                [(c["lab"], c["share"]) for c in fa], [(c["lab"], c["share"]) for c in fb]
            )
            row = v["similarity"][i]
            rank = 1 + sum(
                1
                for m in range(len(ids))
                if m not in (i, j) and (row[m], -ids[m]) > (row[j], -ids[j])
            )
            pairs.append(
                {
                    "a": p,
                    "b": q,
                    "similarity": v["similarity"][i][j],
                    "palette_distance": v["palette_distance"][i][j],
                    "texture_distance": v["texture_distance"][i][j],
                    "rank": rank,
                    "near_duplicate": v["similarity"][i][j] >= threshold,
                    "flows": [
                        {"a": int(m), "b": int(n), "mass": float(flow[m, n])}
                        for m in range(flow.shape[0])
                        for n in range(flow.shape[1])
                        if flow[m, n] > 1e-4
                    ],
                    "shared": [
                        {**f, "hex_a": fa[f["a"]]["hex"], "hex_b": fb[f["b"]]["hex"]}
                        for f in sim.shared_colours(flow, cost)
                    ],
                }
            )
    out.data["compare"] = {
        "snapshot_id": snap.id,
        "version": snap.method_version,
        "n": len(ids),
        "weights": weights,
        "threshold": threshold,
        "threshold_rule": sim.threshold_rule_text(v["threshold"]),
        "shared_delta_e00": sim.SHARED_DELTA_E00,
        "items": scene_items,
        "pairs": pairs,
    }
    first = pairs[0]
    out.token("a", labels[0], "recorded", "catalogue number")
    out.token("b", labels[1], "recorded", "catalogue number")
    for k, label in enumerate(labels[2:], start=3):
        out.token(f"item.{k}", label, "recorded", "catalogue number")
    out.token(
        "similarity",
        f"{first['similarity']:.2f}",
        "measured",
        f"{ssrc} · {labels[0]} ↔ {labels[1]}",
    )
    out.token(
        "palette_distance",
        f"{first['palette_distance']:.1f}",
        "measured",
        f"{ssrc} · EMD in ΔE00",
    )
    out.token("texture_distance", f"{first['texture_distance']:.2f}", "measured", ssrc)
    out.token(
        "shared",
        str(len(first["shared"])),
        "measured",
        f"{ssrc} · palette colours within ΔE00 {sim.SHARED_DELTA_E00:g}",
    )
    out.token(
        "rank",
        _ordinal(first["rank"]),
        "measured",
        f"{ssrc} · {labels[1]} among {labels[0]}'s neighbours",
    )
    out.token("n", str(len(ids)), "measured", ssrc)
    out.sources.append(
        {
            "kind": "snapshot",
            "label": ssrc,
            "analyzer": "similarity",
            "version": snap.method_version,
            "result_id": snap.id,
            "input_hash": snap.fingerprint,
            "created_at": snap.created_at.isoformat(),
        }
    )
    for x, label in zip(pinned_items, labels, strict=True):
        out.sources.append(
            {
                "kind": "result",
                "label": f"{label} mask v{x.get('mask_version')}, results "
                f"{x.get('colour_result')}/{x.get('print_result')}/{x.get('texture_result')}",
                "mask_version": x.get("mask_version"),
                "result_ids": {
                    COLOUR: x.get("colour_result"),
                    STRUCTURE: x.get("print_result"),
                    TEXTURE: x.get("texture_result"),
                },
            }
        )
    now = sim.current_fingerprint(session, weights)
    if now is not None and now != snap.fingerprint:
        out.flag("stale", f"the collection has changed since snapshot {snap.id} was taken")


def _resolve_insight(session: Session, b: dict[str, Any], out: Resolved) -> None:
    """One finding from a stored experiment snapshot: value, formula, chart rows."""
    try:
        exp = exps.get(str(b.get("experiment")))
    except KeyError:
        out.flag("broken", f"unknown experiment {b.get('experiment')!r}")
        return
    snap = session.get(CollectionSnapshot, int(b.get("snapshot") or 0))
    if snap is None:
        out.flag("broken", f"experiment snapshot {b.get('snapshot')} no longer exists")
        return
    v: dict[str, Any] = dict(snap.values)
    f = next((x for x in v["findings"] if x["key"] == b.get("finding")), None)
    if f is None:
        out.flag("broken", f"snapshot {snap.id} has no finding {b.get('finding')!r}")
        return
    src = (
        f"Experiment {exp.number} v{snap.method_version} · snapshot {snap.id} · "
        f"finding {f['number']}, n = {f['n']}"
    )
    kind = "measured" if "measured" in f["kinds"] else "recorded"
    axis = next((a for a in v["profile"]["axes"] if a["finding"] == f["key"]), None)
    out.data["insight"] = {
        "experiment": {"id": exp.id, "number": exp.number, "title": exp.title},
        "snapshot_id": snap.id,
        "version": snap.method_version,
        "as_of": v["as_of"],
        "finding": f,
        "axis": axis,
    }
    out.token("title", f["title"], "recorded", f"Experiment {exp.number} · EXPERIMENTS.md")
    out.token("reading", f["reading"], "recorded", f"Experiment {exp.number} · EXPERIMENTS.md")
    out.token("number", f"{f['number']:02d}", "recorded", "finding number")
    out.token("formula", f["formula"], "recorded", "method · EXPERIMENTS.md")
    if f["status"] != "ok":
        out.flag("missing", f"{f['title']}: {f['reason']}")
    else:
        out.token("value", f["display"], kind, src)
        out.token("unit", f["unit"], "recorded", "unit of the finding")
        out.token("n", str(f["n"]), kind, src)
        for k, stat in enumerate(f["stats"], start=1):
            out.token(f"stat.{k}", stat["value"], stat["kind"], f"{src} · {stat['label']}")
        if axis is not None and axis["percentile"] is not None:
            out.token(
                "percentile",
                f"{axis['percentile']:.0f}",
                "measured",
                f"{src} · percentile against {axis['null']['draws']:,} null draws",
            )
    out.sources.append(
        {
            "kind": "snapshot",
            "label": src,
            "analyzer": f"experiment.{exp.id}",
            "version": snap.method_version,
            "result_id": snap.id,
            "input_hash": snap.fingerprint,
            "created_at": snap.created_at.isoformat(),
        }
    )
    now = exps.current_fingerprint(session, exp, {})
    if now != snap.fingerprint:
        out.flag("stale", f"the collection has changed since snapshot {snap.id} was taken")


def _resolve_outfit(session: Session, b: dict[str, Any], out: Resolved) -> None:
    """A recommended outfit (stored trace) or the owner's own choice (evaluated with the
    active rules). Styling opinion either way; nothing here is a measurement."""
    override = bool(b.get("override"))
    rec: OutfitRecommendation | None = None
    run: OutfitRun | None = None
    if override:
        raw = b.get("items")
        ids = [int(x) for x in raw] if isinstance(raw, list) else []
    else:
        rec = session.get(OutfitRecommendation, int(str(b.get("recommendation") or 0)))
        if rec is None:
            out.flag("broken", f"outfit recommendation {b.get('recommendation')} no longer exists")
            return
        run = rec.run
        ids = list(rec.item_ids)
    items = []
    for i in ids:
        item = session.get(Item, i)
        if item is None:
            out.flag("broken", f"No. {i:03d} has been deleted")
            return
        items.append(item)
    pool = outfit_svc.gather(session)
    hexes = {p.item_id: list(p.hexes) for p in pool.pieces}
    if override:
        try:
            got = outfit_svc.evaluate(session, ids)
        except ValueError as e:
            out.flag("missing", str(e))
            return
        score, valid, rejected = got["score"], got["valid"], got["rejected_by"]
        passed, trace = got["passed"], got["trace"]
        rule_set = got["rule_set"]
        engine_version = got["engine_version"]
        now = got["fingerprint"]
    else:
        assert rec is not None and run is not None
        score, valid, rejected = rec.score, True, []
        passed = list(rec.trace["passed"])  # type: ignore[call-overload]
        trace = list(rec.trace["rules"])  # type: ignore[call-overload]
        rule_set = {"id": run.rule_set_id, "version": run.rule_set.version}
        engine_version = run.engine_version
        now = outfit_svc.fingerprint(outfit_svc.active_rule_set(session), pool)
    explained = outfit_svc.explanation(pool, ids, trace)
    pieces = []
    for item in items:
        photo = item.primary_photo
        rec_ = item.record
        colour = photo.current_result(COLOUR)
        cv: dict[str, Any] = dict(colour.values) if colour and colour.values is not None else {}
        samples: list[list[float]] = cv["samples"]["rows"] if cv.get("samples") else []
        pieces.append(
            {
                "crop": _crop(samples, photo.working_width, photo.working_height),
                "width": photo.working_width,
                "height": photo.working_height,
                "id": item.id,
                "catalogue_number": item.catalogue_number,
                "name": rec_.name if rec_ else None,
                "type": rec_.type if rec_ else None,
                "category": rec_.category if rec_ else None,
                "print_family": rec_.print_family if rec_ else None,
                "hexes": hexes.get(item.id, []),
                "cutout": views.cutout_url(photo),
            }
        )
    out.data["outfit"] = {
        "override": override,
        "recommendation_id": rec.id if rec else None,
        "run_id": run.id if run else None,
        "rank": rec.rank if rec else None,
        "score": score,
        "valid": valid,
        "rejected_by": rejected,
        "passed": passed,
        "trace": trace,
        "explanation": explained,
        "rule_set": rule_set,
        "engine_version": engine_version,
        "pieces": pieces,
    }
    src = f"outfit engine v{engine_version} · rules v{rule_set['version']}" + (
        f" · run {run.id} · recommendation {rec.id}" if run and rec else " · your choice"
    )
    reasons = " ".join(line["text"] for line in explained) or "No preference passed."
    out.token(
        "title",
        f"Outfit {rec.rank:02d}" if rec else "Your choice",
        "opinion" if rec else "recorded",
        src if rec else "picked by the owner",
    )
    out.token("rank", f"{rec.rank:02d}" if rec else "—", "opinion", src)
    out.token("score", f"{score:.2f}", "opinion", f"{src} · share of preference weight")
    out.token("reasons", reasons, "opinion", f"{src} · written from the rules it passed")
    out.token("rules", str(len(passed)), "opinion", src)
    out.token("n", str(len(ids)), "recorded", "pieces in the outfit")
    for k, item in enumerate(items, start=1):
        rec_ = item.record
        out.token(
            f"piece.{k}",
            (rec_.name if rec_ and rec_.name else f"No. {item.catalogue_number:03d}"),
            "recorded",
            "owner's record",
        )
    out.sources.append(
        {
            "kind": "outfit",
            "label": src,
            "analyzer": "styling.rules",
            "version": engine_version,
            "result_id": rec.id if rec else None,
            "input_hash": run.fingerprint if run else now,
            "created_at": run.created_at.isoformat() if run else None,
        }
    )
    if override and not valid:
        out.issues.append(
            {
                "level": "warn",
                "message": "your choice breaks "
                + ", ".join(rejected)
                + "; the rules would not recommend it",
            }
        )
    if now != b.get("fingerprint"):
        out.flag("stale", "the rules or the collection have changed since this outfit was set")


# --- your footage and video timing ---------------------------------------------------------


def media_urls(media: StudioMedia) -> dict[str, str]:
    base = f"/api/studio/media/{media.id}"
    urls = {"poster": f"{base}/poster"}
    if media.kind == "video":
        urls["proxy"] = f"{base}/proxy"
    if media.kind == "photo":
        urls["photo"] = f"{base}/photo"
    if media.has_audio:
        urls["audio"] = f"{base}/audio"
    return urls


def clip_window(scene: Scene) -> tuple[int, int] | None:
    """The part of a scene's clip it plays, in ms: (in, out). None without a clip."""
    m = scene.media
    if m is None or m.kind != "video" or not m.duration_ms:
        return None
    end = min(scene.trim_out_ms or m.duration_ms, m.duration_ms)
    start = min(max(0, scene.trim_in_ms), max(0, end - 100))
    return start, end


def _resolve_media(scene: Scene, template: Template, out: Resolved) -> None:
    m = scene.media
    if m is None:
        if template.needs_media:
            out.flag(
                "missing",
                "Your footage here: choose a clip or photo of yours for this scene (Media)",
            )
        return
    word = "clip" if m.kind == "video" else "photo"
    out.data["media"] = {
        "id": m.id,
        "kind": m.kind,
        "width": m.width,
        "height": m.height,
        "duration_ms": m.duration_ms,
        "has_audio": m.has_audio,
        "urls": media_urls(m),
    }
    # Your footage shows nothing measured; the label says whose it is, never the file name.
    out.sources.append({"kind": "media", "label": f"Your {word}"})
    window = clip_window(scene)
    if window is not None:
        played = window[1] - window[0]
        if played < scene.duration_ms:
            out.issues.append(
                {
                    "level": "warn",
                    "message": f"the clip plays {played / 1000:.1f} s after trimming, the scene "
                    f"lasts {scene.duration_ms / 1000:.1f} s: its last frame is held",
                }
            )


def scene_frames(scene: Scene) -> int:
    return round(scene.duration_ms * FPS / 1000)


def timeline(board: Storyboard) -> dict[str, Any]:
    """When each scene starts, in frames at 30 fps. A transition overlaps the end of the
    scene before it, so it shortens the board: total = sum of scenes - sum of transitions."""
    rows: list[dict[str, Any]] = []
    end = 0
    prev_frames = 0
    for i, s in enumerate(sorted(board.scenes, key=lambda x: x.position)):
        frames = scene_frames(s)
        t = 0
        if i > 0 and s.transition != "cut":
            t = min(TRANSITION_FRAMES, prev_frames // 2, frames // 2)
        start = end - t
        rows.append(
            {"scene_id": s.id, "start_frame": start, "frames": frames, "transition_frames": t}
        )
        end = start + frames
        prev_frames = frames
    lo, hi = LENGTH_RANGE_S
    total_ms = round(end * 1000 / FPS)
    note = None
    if rows and not lo * 1000 <= total_ms <= hi * 1000:
        note = (
            f"the board runs {total_ms / 1000:.1f} s; short videos in this series run {lo}–{hi} s"
        )
    return {
        "fps": FPS,
        "total_frames": end,
        "total_ms": total_ms,
        "range_s": [lo, hi],
        "length_note": note,
        "scenes": rows,
    }


# --- the default Experiment 001 storyboard --------------------------------------------------

_AWAITING = {
    "specimen": "No specimen is colour-measured yet (§ 4). Once one is, use "
    "“Update to the current measurements”.",
    "print": "No specimen has its print measured yet (§ 5). Once one does, use "
    "“Update to the current measurements”.",
    "outfit": "The styling rules recommend no outfits yet (§ 7). Once they do, use "
    "“Update to the current measurements”.",
}


def _first_measured(session: Session, need_print: bool) -> Item | None:
    for item in sorted(session.scalars(select(Item)).unique().all(), key=lambda i: i.id):
        b = current_bindings(session, TEMPLATES["pattern"], item)
        if b["colour_result"] is not None and (not need_print or b["print_result"] is not None):
            return item
    return None


def _default_bindings(session: Session, template: Template) -> dict[str, Any]:
    if template.needs_outfit:
        try:
            return outfit_bindings(session, None, None)
        except StudioError:
            return {"awaiting": "outfit"}
    if template.needs_item:
        need_print = template.needs_print
        item = _first_measured(session, need_print)
        if item is None:
            return {"awaiting": "print" if need_print else "specimen"}
        return current_bindings(session, template, item)
    return current_bindings(session, template, None)


# (template, transition into it, duration ms): R8.19's order.
DEFAULT_E001 = [
    ("footage", "cut", 3000),  # opening hook: your footage here
    ("title", "dissolve", 4000),  # collection intro
    ("footage", "cut", 4000),  # data collection: your footage here
    ("specimen", "cut", 4000),  # computational analysis
    ("colour", "cut", 6000),  # colour extraction
    ("pattern", "cut", 6000),  # pattern findings
    ("outfit", "cut", 5000),  # outfit application
    ("closing", "dissolve", 3000),  # closing title card
]


def default_board(session: Session, experiment: str) -> Storyboard:
    """The Experiment 001 storyboard, built from what is measured now. Scenes whose data
    does not exist yet are kept as placeholders that block export until they resolve."""
    exp = EXPERIMENTS.get(experiment)
    if exp is None:
        raise StudioError(f"unknown experiment {experiment!r}")
    board = Storyboard(
        experiment_id=exp.id, title=f"Experiment {exp.number} · {exp.title}", safe_zones={}
    )
    session.add(board)
    session.flush()
    for pos, (name, transition, ms) in enumerate(DEFAULT_E001):
        template = TEMPLATES[name]
        scene = Scene(
            storyboard_id=board.id,
            position=pos,
            template=name,
            text=dict(template.default_text),
            bindings=_default_bindings(session, template),
            duration_ms=ms,
            transition=transition,
        )
        session.add(scene)
    session.commit()
    session.refresh(board)
    return board


def duplicate(session: Session, board: Storyboard) -> Storyboard:
    """A copy to try another cut: same scenes, same pinned bindings, same media."""
    copy = Storyboard(
        experiment_id=board.experiment_id,
        title=f"{board.title} (copy)"[:200],
        format=board.format,
        ground=board.ground,
        safe_zones=dict(board.safe_zones),
        voiceover_id=board.voiceover_id,
        voiceover_offset_ms=board.voiceover_offset_ms,
        voiceover_volume=board.voiceover_volume,
    )
    session.add(copy)
    session.flush()
    for s in sorted(board.scenes, key=lambda x: x.position):
        dup = Scene(
            storyboard_id=copy.id,
            position=s.position,
            template=s.template,
            text=dict(s.text),
            bindings=dict(s.bindings),
            duration_ms=s.duration_ms,
            entrance=s.entrance,
            transition=s.transition,
            media_id=s.media_id,
            trim_in_ms=s.trim_in_ms,
            trim_out_ms=s.trim_out_ms,
            mute=s.mute,
        )
        session.add(dup)
    session.commit()
    session.refresh(copy)
    return copy
