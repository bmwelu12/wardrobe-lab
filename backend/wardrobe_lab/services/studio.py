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

from dataclasses import dataclass, field
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from wardrobe_lab.experiments import REGISTRY as EXPERIMENTS
from wardrobe_lab.storage.models import AnalysisResult, Item, Scene, Storyboard

Status = Literal["ok", "stale", "missing", "broken"]
COLOUR = "colour.kmeans_lab"


@dataclass(frozen=True)
class Template:
    name: str
    label: str
    needs_item: bool
    needs_colour: bool
    default_text: dict[str, str]
    animated: bool = False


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
        mask = i.current_mask
        r = i.current_result(COLOUR)
        if mask is not None and r is not None and r.mask_id == mask.id and r.status == "ok":
            measured += 1
    return len(items), measured


# --- pinning ------------------------------------------------------------------------


def current_bindings(session: Session, template: Template, item: Item | None) -> dict[str, Any]:
    if template.name == "title":
        specimens, measured = _counts(session)
        return {"experiment": "e001", "specimens": specimens, "colour_measured": measured}
    if not template.needs_item:
        return {}
    if item is None:
        raise StudioError(f"the {template.label.lower()} needs a specimen")
    mask = item.current_mask
    bindings: dict[str, Any] = {"item": item.id, "mask_version": None, "colour_result": None}
    if mask is not None and mask.status == "ok":
        bindings["mask_version"] = mask.version
        r = item.current_result(COLOUR)
        if r is not None and r.mask_id == mask.id and r.status == "ok":
            bindings["colour_result"] = r.id
    return bindings


def add_scene(
    session: Session, board: Storyboard, template_name: str, item_id: int | None
) -> Scene:
    template = TEMPLATES.get(template_name)
    if template is None:
        raise StudioError(f"unknown template {template_name!r}")
    item = session.get(Item, item_id) if item_id is not None else None
    if item_id is not None and item is None:
        raise StudioError(f"no specimen with id {item_id}")
    scene = Scene(
        storyboard_id=board.id,
        position=max((s.position for s in board.scenes), default=-1) + 1,
        template=template.name,
        text=dict(template.default_text),
        bindings=current_bindings(session, template, item),
        duration_ms=6000 if template.animated else 4000,
    )
    session.add(scene)
    board.scenes.append(scene)
    session.commit()
    return scene


def update_bindings(session: Session, scene: Scene) -> Scene:
    template = TEMPLATES[scene.template]
    item_id = scene.bindings.get("item")
    item = session.get(Item, int(str(item_id))) if item_id is not None else None
    if template.needs_item and item is None:
        raise StudioError("the specimen this scene shows no longer exists")
    scene.bindings = current_bindings(session, template, item)
    session.commit()
    return scene


# --- resolution ---------------------------------------------------------------------


def resolve(session: Session, scene: Scene) -> Resolved:
    out = Resolved()
    template = TEMPLATES.get(scene.template)
    if template is None:
        out.flag("broken", f"unknown template {scene.template!r}")
        return out
    b = scene.bindings
    if template.name == "title":
        _resolve_title(session, b, out)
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

    mv = b.get("mask_version")
    if mv is None:
        out.flag("missing", f"{label} is not isolated yet (§ 2)")
        return
    mask = next((m for m in item.masks if m.version == int(mv)), None)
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
        "cutout": f"{base}/masks/{mask.version}/files/cutout",
        "working": f"{base}/files/working",
        "width": item.working_width,
        "height": item.working_height,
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
    current = item.current_mask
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
    if r is None or r.item_id != item.id or r.status != "ok" or r.values is None:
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
    latest = item.current_result(COLOUR)
    if latest is not None and latest.id != r.id and latest.status == "ok":
        out.flag("stale", f"{label} has a newer colour measurement (result {latest.id})")
