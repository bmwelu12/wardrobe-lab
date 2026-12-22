"""Re-measure results made by older method versions, and report what changed.

`remeasure` is how a method change (a version bump) reaches stored data. It never
overwrites anything:

1. Find every photograph whose current result of a registered analyzer is from an older
   version (on the photograph's current mask).
2. Re-run those analyzers, and every analyzer that depends on them, in dependency order
   (`pipeline.analyse_photo`). The new results become current; the old ones stay stored,
   so a Studio scene pinned to them shows *stale* until you update it.
3. Recompute the collection snapshots from the new results: similarity at the default
   weights, and each experiment with the parameters of its latest stored run.
4. Report, for every re-run result, the summary values before → after, and for the
   collection, the near-duplicate threshold and pairs and every finding before → after.
   "Before" is the latest stored snapshot of the same kind (default weights for
   similarity), whatever version made it.

A dry run lists what is outdated and writes nothing.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from wardrobe_lab.analysis import base
from wardrobe_lab.experiments import REGISTRY as EXPERIMENTS
from wardrobe_lab.services import experiments, pipeline
from wardrobe_lab.services import similarity as sim
from wardrobe_lab.storage.files import FileStore
from wardrobe_lab.storage.models import AnalysisResult, CollectionSnapshot, Photo


@dataclass
class Outdated:
    item_id: int
    catalogue_number: int
    name: str | None
    analyzers: list[str]  # outdated analyzers, in dependency order
    versions: dict[str, str]  # analyzer → stored version
    photo_id: int | None = None
    photo_kind: str | None = None


@dataclass
class ResultChange:
    item_id: int
    analyzer: str
    photo_id: int | None
    before_id: int | None
    before_version: str | None
    after_id: int | None
    after_version: str | None
    status: str
    values: list[dict[str, Any]] = field(default_factory=list)  # key, before, after


@dataclass
class Report:
    started_at: str
    dry_run: bool
    outdated: list[Outdated] = field(default_factory=list)
    results: list[ResultChange] = field(default_factory=list)
    errors: list[dict[str, Any]] = field(default_factory=list)
    similarity: dict[str, Any] | None = None
    findings: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "started_at": self.started_at,
            "dry_run": self.dry_run,
            "methods": {a.name: a.version for a in base.ordered()}
            | {
                "similarity": sim.SIMILARITY_VERSION,
                "features": sim.FEATURES_VERSION,
                # A collection whose specimens have one photograph each keeps this version:
                # its features are identical (services/similarity.features_version).
                "features (one photograph per specimen)": sim.SINGLE_PHOTO_FEATURES_VERSION,
            },
            "outdated": [o.__dict__ for o in self.outdated],
            "results": [r.__dict__ for r in self.results],
            "errors": self.errors,
            "similarity": self.similarity,
            "findings": self.findings,
        }

    def text(self) -> str:
        return render_text(self.as_dict())


def find_outdated(session: Session, item_ids: Sequence[int] | None = None) -> list[Outdated]:
    """Photographs whose current result of some registered analyzer is from an older
    version."""
    stmt = select(Photo).order_by(Photo.item_id, Photo.id)
    if item_ids:
        stmt = stmt.where(Photo.item_id.in_(list(item_ids)))
    out: list[Outdated] = []
    for photo in session.scalars(stmt).unique().all():
        item = photo.item
        mask = photo.current_mask
        if mask is None or mask.status != "ok":
            continue
        names: list[str] = []
        versions: dict[str, str] = {}
        for analyzer in base.ordered():
            r = photo.current_result(analyzer.name)
            if r is not None and r.mask_id == mask.id and r.version != analyzer.version:
                names.append(analyzer.name)
                versions[analyzer.name] = r.version
        if names:
            out.append(
                Outdated(
                    item.id,
                    item.catalogue_number,
                    item.record.name,
                    names,
                    versions,
                    photo.id,
                    photo.kind,
                )
            )
    return out


def _numbers(summary: Mapping[str, Any] | None) -> dict[str, Any]:
    return {k: v for k, v in (summary or {}).items() if k != "inputs"}


def _value_changes(before: AnalysisResult | None, after: AnalysisResult) -> list[dict[str, Any]]:
    a = _numbers(before.summary if before is not None else None)
    b = _numbers(after.summary)
    return [
        {"key": k, "before": a.get(k), "after": b.get(k)}
        for k in sorted(set(a) | set(b))
        if not isinstance(a.get(k), (dict, list)) and not isinstance(b.get(k), (dict, list))
    ]


def _latest(session: Session, kind: str, method: str | None = None) -> list[CollectionSnapshot]:
    stmt = select(CollectionSnapshot).where(CollectionSnapshot.kind == kind)
    if method is not None:
        stmt = stmt.where(CollectionSnapshot.method == method)
    return list(
        session.scalars(
            stmt.order_by(CollectionSnapshot.created_at.desc(), CollectionSnapshot.id.desc())
        ).all()
    )


def _default_weights(snap: CollectionSnapshot) -> bool:
    w = dict((snap.params or {}).get("weights") or {})  # type: ignore[call-overload]
    return {k: float(v) for k, v in w.items()} == {
        k: float(v) for k, v in sim.DEFAULT_WEIGHTS.items()
    }


def _similarity_view(snap: CollectionSnapshot | None) -> dict[str, Any] | None:
    if snap is None:
        return None
    v: dict[str, Any] = dict(snap.values)
    t = v["threshold"]
    return {
        "snapshot_id": snap.id,
        "version": snap.method_version,
        "n": len(v["item_ids"]),
        "threshold": t["value"],
        "threshold_rule": t.get("rule", "fence"),
        "threshold_text": sim.threshold_rule_text(t),
        "near_duplicates": [[p["a"], p["b"]] for p in sim.near_duplicates(v, t["value"])],
    }


def _findings_view(snap: CollectionSnapshot | None) -> dict[str, dict[str, Any]]:
    if snap is None:
        return {}
    v: dict[str, Any] = dict(snap.values)
    return {
        f["key"]: {
            "title": f["title"],
            "status": f["status"],
            "value": f["value"],
            "display": f["display"],
            "n": f["n"],
        }
        for f in v.get("findings", [])
    }


def remeasure(
    session: Session,
    store: FileStore,
    *,
    item_ids: Sequence[int] | None = None,
    dry_run: bool = False,
) -> Report:
    report = Report(started_at=datetime.now(UTC).isoformat(timespec="seconds"), dry_run=dry_run)
    report.outdated = find_outdated(session, item_ids)

    sim_before = next((s for s in _latest(session, sim.KIND) if _default_weights(s)), None)
    exp_before = {
        exp_id: next(iter(_latest(session, experiments.KIND, exp_id)), None)
        for exp_id in EXPERIMENTS
    }
    if dry_run:
        report.similarity = {"before": _similarity_view(sim_before), "after": None}
        return report

    # 1–2. Re-run outdated results and their dependents.
    for o in report.outdated:
        photo = session.get(Photo, o.photo_id)
        assert photo is not None
        before = {name: photo.current_result(name) for name in base.with_dependents(o.analyzers)}
        try:
            after = pipeline.analyse_photo(session, store, photo, names=o.analyzers)
        except pipeline.AnalysisError as exc:
            report.errors.append({"item_id": o.item_id, "photo_id": o.photo_id, "error": str(exc)})
            continue
        for r in after:
            b = before.get(r.analyzer)
            if b is not None and b.id == r.id:
                continue  # reused as it was: nothing changed
            report.results.append(
                ResultChange(
                    item_id=o.item_id,
                    analyzer=r.analyzer,
                    photo_id=o.photo_id,
                    before_id=None if b is None else b.id,
                    before_version=None if b is None else b.version,
                    after_id=r.id,
                    after_version=r.version,
                    status=r.status,
                    values=_value_changes(b, r),
                )
            )

    # 3. Collection snapshots from the new results.
    sim_after: CollectionSnapshot | None = None
    specimens, _ = sim.gather(session)
    if len(specimens) >= sim.MIN_N:
        sim_after = sim.snapshot(session, sim.DEFAULT_WEIGHTS)
    report.similarity = {
        "before": _similarity_view(sim_before),
        "after": _similarity_view(sim_after),
    }

    for exp_id, prev in exp_before.items():
        if prev is None:
            continue  # never run: nothing to compare with
        exp = experiments.get(exp_id)
        params = (
            {"as_of": (prev.params or {}).get("as_of")} if (prev.params or {}).get("as_of") else {}
        )
        now = experiments.run(session, exp, params)
        old, new = _findings_view(prev), _findings_view(now)
        for key in list(new) + [k for k in old if k not in new]:
            o_, n_ = old.get(key), new.get(key)
            report.findings.append(
                {
                    "experiment": exp_id,
                    "key": key,
                    "title": (n_ or o_ or {}).get("title", key),
                    "before": o_,
                    "after": n_,
                    "before_snapshot": prev.id,
                    "before_version": prev.method_version,
                    "after_snapshot": now.id,
                    "after_version": now.method_version,
                    "changed": (o_ or {}).get("display") != (n_ or {}).get("display"),
                }
            )
    return report


# --- report text ---------------------------------------------------------------------


def _fmt(x: Any) -> str:
    if x is None:
        return "—"
    if isinstance(x, float):
        return f"{x:.4g}"
    return str(x)


def render_text(d: Mapping[str, Any]) -> str:
    lines = [
        "# Remeasure report" + (" (dry run: nothing changed)" if d["dry_run"] else ""),
        "",
        f"Run at {d['started_at']}. Current methods: "
        + ", ".join(f"{k} {v}" for k, v in d["methods"].items())
        + ".",
        "Old results and snapshots are kept; Studio scenes pinned to them now show stale.",
        "",
        "## Outdated results",
    ]
    if not d["outdated"]:
        lines.append("None: every current result is from the current method version.")
    for o in d["outdated"]:
        what = ", ".join(f"{a} v{o['versions'][a]}" for a in o["analyzers"])
        where = f" ({o['photo_kind']} photo {o['photo_id']})" if o.get("photo_id") else ""
        lines.append(f"- No. {o['catalogue_number']:03d}{where} {o['name'] or ''}: {what}".rstrip())
    if d["dry_run"]:
        return "\n".join(lines) + "\n"

    lines += ["", "## Results, before → after"]
    if not d["results"]:
        lines.append("Nothing was re-run.")
    for r in d["results"]:
        head = (
            f"- item {r['item_id']} · photo {r.get('photo_id')} · {r['analyzer']}: "
            f"v{r['before_version']} "
            f"(result {r['before_id']}) → v{r['after_version']} (result {r['after_id']})"
        )
        lines.append(head + ("" if r["status"] == "ok" else f" · {r['status']}"))
        for v in r["values"]:
            if v["before"] != v["after"]:
                lines.append(f"    {v['key']}: {_fmt(v['before'])} → {_fmt(v['after'])}")
    for e in d["errors"]:
        lines.append(f"- item {e['item_id']}: not re-run: {e['error']}")

    s = d.get("similarity") or {}
    lines += ["", "## Similarity (default weights)"]
    for label in ("before", "after"):
        v = s.get(label)
        if v is None:
            lines.append(f"- {label}: no snapshot")
            continue
        pairs = ", ".join(f"{a}–{b}" for a, b in v["near_duplicates"]) or "none"
        lines.append(
            f"- {label}: snapshot {v['snapshot_id']} (v{v['version']}, n = {v['n']}); "
            f"threshold {v['threshold_text']}; near-duplicates: {pairs}"
        )

    lines += ["", "## Findings, before → after"]
    if not d["findings"]:
        lines.append("No stored findings to compare.")
    for f in d["findings"]:
        b, a = f["before"] or {}, f["after"] or {}
        mark = "changed" if f["changed"] else "same"
        lines.append(
            f"- {f['experiment']} · {f['title']}: {b.get('display', '—')} → "
            f"{a.get('display', '—')} ({mark})"
        )
    lines += [
        "",
        "Outfit recommendations are made when you open Outfits; they will use the new "
        "results from then on.",
    ]
    return "\n".join(lines) + "\n"


def write(report: Report, folder: Path) -> tuple[Path, Path]:
    """Save the report as Markdown and JSON in `folder` (inside the private data folder)."""
    folder.mkdir(parents=True, exist_ok=True)
    stamp = report.started_at.replace(":", "").replace("-", "").replace("+0000", "Z")
    md = folder / f"remeasure-{stamp}.md"
    js = folder / f"remeasure-{stamp}.json"
    md.write_text(report.text(), encoding="utf-8")
    js.write_text(json.dumps(report.as_dict(), indent=2, default=str), encoding="utf-8")
    return md, js
