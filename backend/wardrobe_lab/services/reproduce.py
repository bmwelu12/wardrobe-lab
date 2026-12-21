"""Re-run every stored analysis from the original files and compare (`make reproduce`).

Read-only: nothing is written to the database or the file store. Each check runs one
step on the inputs that step originally used and compares its output with what was
stored:

- normalise: the original photograph → the working image (pixels);
- isolation: the working image (+ the owner's corrections and base mask) → the mask;
- analyzers: working image + mask (+ the stored upstream results) → values, summary
  and artefact images;
- collection snapshots (similarity, experiments) and outfit runs: recomputed from the
  current results when their fingerprint still matches the collection; older snapshots,
  made from inputs that have since been replaced, are listed as skipped.

A step whose method version changed since the result was stored is skipped, not failed:
a version bump is how a method declares that its output changed (AGENTS.md, rule 5).
Comparison is exact by default; `rtol`/`atol` allow a float tolerance.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

import wardrobe_lab.services.pipeline  # noqa: F401  (registers the analyzers)
from wardrobe_lab.analysis import base, correction
from wardrobe_lab.analysis import segmentation as seg
from wardrobe_lab.analysis.normalise import NORMALISE_VERSION, ImageRejected, normalise
from wardrobe_lab.experiments import REGISTRY as EXPERIMENTS
from wardrobe_lab.services import outfits, sessions
from wardrobe_lab.services import similarity as sim
from wardrobe_lab.services.isolation import load_mask, load_working
from wardrobe_lab.services.pipeline import input_hash
from wardrobe_lab.storage.files import FileStore
from wardrobe_lab.storage.models import (
    AnalysisResult,
    CollectionSnapshot,
    Item,
    ItemCorrection,
    ItemMask,
    OutfitRun,
    Photo,
    SessionCard,
    StylingRuleSet,
)
from wardrobe_lab.styling import engine as eng
from wardrobe_lab.styling.rules import parse

Outcome = Literal["same", "differs", "skipped", "error"]
MAX_DIFFS = 8


@dataclass
class Check:
    step: str  # normalise, isolation, an analyzer name, similarity, e001, styling.rules
    subject: str  # "item 3", "item 3 · mask v2", "snapshot 4", "outfit run 2"
    outcome: Outcome
    detail: str = ""
    diffs: list[str] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "step": self.step,
            "subject": self.subject,
            "outcome": self.outcome,
            "detail": self.detail,
            "diffs": self.diffs,
        }


@dataclass
class Report:
    checks: list[Check] = field(default_factory=list)
    rtol: float = 0.0
    atol: float = 0.0

    def add(self, check: Check) -> None:
        self.checks.append(check)

    def count(self, outcome: Outcome) -> int:
        return sum(1 for c in self.checks if c.outcome == outcome)

    @property
    def ok(self) -> bool:
        return self.count("differs") == 0 and self.count("error") == 0

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "tolerance": {"rtol": self.rtol, "atol": self.atol},
            "counts": {o: self.count(o) for o in ("same", "differs", "skipped", "error")},
            "checks": [c.as_dict() for c in self.checks],
        }

    def text(self, verbose: bool = False) -> str:
        lines = []
        for c in self.checks:
            if c.outcome == "same" and not verbose:
                continue
            mark = {"same": "=", "differs": "≠", "skipped": "·", "error": "!"}[c.outcome]
            tail = f" — {c.detail}" if c.detail else ""
            lines.append(f"{mark} {c.step:<20} {c.subject:<28} {c.outcome}{tail}")
            lines.extend(f"      {d}" for d in c.diffs)
        n = {o: self.count(o) for o in ("same", "differs", "skipped", "error")}
        tol = (
            "exact" if self.rtol == 0 and self.atol == 0 else f"rtol {self.rtol}, atol {self.atol}"
        )
        lines.append(
            f"{len(self.checks)} checks ({tol}): {n['same']} same, {n['differs']} differ, "
            f"{n['skipped']} skipped, {n['error']} errors."
        )
        lines.append("Reproduced." if self.ok else "NOT reproduced: see the lines marked ≠ or !.")
        return "\n".join(lines)


# --- comparison -----------------------------------------------------------------------


def plain(x: Any) -> Any:
    """What a value looks like after a round trip through the JSON column."""
    return json.loads(json.dumps(x, default=_default))


def _default(o: Any) -> Any:
    if isinstance(o, np.generic):
        return o.item()
    if isinstance(o, np.ndarray):
        return o.tolist()
    raise TypeError(f"not JSON: {type(o).__name__}")


def diff(a: Any, b: Any, *, rtol: float = 0.0, atol: float = 0.0, path: str = "") -> list[str]:
    """Paths where `a` (stored) and `b` (re-run) differ. NaN equals NaN."""
    out: list[str] = []
    _diff(a, b, rtol, atol, path or "$", out)
    return out


def _diff(a: Any, b: Any, rtol: float, atol: float, path: str, out: list[str]) -> None:
    if len(out) >= MAX_DIFFS:
        return
    if isinstance(a, bool) or isinstance(b, bool):
        if a is not b:
            out.append(f"{path}: stored {a!r}, re-run {b!r}")
        return
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        fa, fb = float(a), float(b)
        if math.isnan(fa) and math.isnan(fb):
            return
        if fa == fb or math.isclose(fa, fb, rel_tol=rtol, abs_tol=atol):
            return
        out.append(f"{path}: stored {a!r}, re-run {b!r} (Δ {fb - fa:+.3g})")
        return
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b), key=str):
            if k not in a:
                out.append(f"{path}.{k}: only in the re-run")
            elif k not in b:
                out.append(f"{path}.{k}: only in the stored result")
            else:
                _diff(a[k], b[k], rtol, atol, f"{path}.{k}", out)
            if len(out) >= MAX_DIFFS:
                return
        return
    if isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            out.append(f"{path}: stored {len(a)} entries, re-run {len(b)}")
            return
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            _diff(x, y, rtol, atol, f"{path}[{i}]", out)
            if len(out) >= MAX_DIFFS:
                return
        return
    if a != b:
        out.append(f"{path}: stored {_short(a)}, re-run {_short(b)}")


def _short(x: Any) -> str:
    s = repr(x)
    return s if len(s) <= 60 else s[:57] + "…"


def pixel_diff(name: str, stored: NDArray[Any], rerun: NDArray[Any]) -> list[str]:
    if stored.shape != rerun.shape:
        return [f"{name}: stored {stored.shape}, re-run {rerun.shape}"]
    bad = np.any(stored != rerun, axis=-1) if stored.ndim == 3 else stored != rerun
    n = int(np.count_nonzero(bad))
    if n == 0:
        return []
    return [f"{name}: {n:,} of {bad.size:,} pixels differ"]


def _read_png(path: Path) -> NDArray[np.uint8]:
    with Image.open(path) as im:
        return np.asarray(im.copy())


# --- steps ----------------------------------------------------------------------------


def _subject(photo: Photo) -> str:
    """Phase 1 photographs share their item's id and keep the old subject text."""
    if photo.id == photo.item_id and photo.folder == "":
        return f"item {photo.item_id}"
    return f"item {photo.item_id} · photo {photo.id}"


def _check_normalise(store: FileStore, photo: Photo, long_side: int) -> Check:
    subject = _subject(photo)
    if photo.normalise_version != NORMALISE_VERSION:
        return Check(
            "normalise",
            subject,
            "skipped",
            f"stored by normalise v{photo.normalise_version}, code is v{NORMALISE_VERSION}",
        )
    original = store.original_path(photo)
    if original is None or not original.exists():
        return Check("normalise", subject, "error", "the original photograph is missing")
    try:
        norm = normalise(original.read_bytes(), long_side=long_side)
    except ImageRejected as exc:
        return Check("normalise", subject, "error", f"the original no longer opens: {exc}")
    working, _ = load_working(store, photo)
    diffs = pixel_diff("working image", working, norm.pixels)
    return Check("normalise", subject, "differs" if diffs else "same", diffs=diffs)


def _seg_params(raw: Mapping[str, Any] | None) -> seg.Params:
    known = {f for f in seg.Params.__dataclass_fields__}
    return seg.Params(**{k: v for k, v in (raw or {}).items() if k in known})


def _check_mask(store: FileStore, photo: Photo, mask: ItemMask) -> Check:
    subject = f"{_subject(photo)} · mask v{mask.version}"
    if mask.method != seg.NAME or mask.method_version != seg.VERSION:
        return Check(
            "isolation",
            subject,
            "skipped",
            f"stored by {mask.method} v{mask.method_version}, code is {seg.NAME} v{seg.VERSION}",
        )
    pixels, sha = load_working(store, photo)
    if mask.input_sha256 and mask.input_sha256 != sha:
        return Check("isolation", subject, "differs", "the working image changed since")
    params = _seg_params(mask.params)
    if mask.created_by == "auto":
        result = seg.auto_segment(pixels, params)
    else:
        c: dict[str, Any] = dict(mask.corrections or {})
        rect = seg.Rect(**c["rect"]) if c.get("rect") else None
        strokes = [
            seg.Stroke(s["mode"], int(s["width"]), [tuple(p) for p in s["points"]])
            for s in c.get("strokes", [])
        ]
        base_mask = None
        if mask.base_version is not None:
            b = next((m for m in photo.masks if m.version == mask.base_version), None)
            if b is not None and b.status == "ok":
                base_mask = load_mask(store, photo, b.version)
        result = seg.refine_segment(pixels, base_mask, rect, strokes, params)
    diffs: list[str] = []
    if result.status != mask.status:
        diffs.append(f"status: stored {mask.status}, re-run {result.status}")
    elif mask.status == "ok" and result.mask is not None:
        diffs += pixel_diff("mask", load_mask(store, photo, mask.version), result.mask)
        from wardrobe_lab.services.isolation import quality_json

        diffs += diff(mask.quality, plain(quality_json(result.quality)), path="quality")
    elif (mask.failure_reason or "") != (result.failure_reason or ""):
        diffs.append(
            f"failure reason: stored {mask.failure_reason!r}, re-run {result.failure_reason!r}"
        )
    return Check("isolation", subject, "differs" if diffs else "same", diffs=diffs)


def _check_result(
    session: Session, store: FileStore, photo: Photo, r: AnalysisResult, rtol: float, atol: float
) -> Check:
    subject = f"{_subject(photo)} · result {r.id}"
    analyzer = base.REGISTRY.get(r.analyzer)
    if analyzer is None:
        return Check(r.analyzer, subject, "skipped", "this analyzer is no longer registered")
    if r.version != analyzer.version:
        return Check(
            r.analyzer,
            subject,
            "skipped",
            f"stored by v{r.version}, code is v{analyzer.version}",
        )
    mask = session.get(ItemMask, r.mask_id)
    if mask is None or mask.status != "ok":
        return Check(r.analyzer, subject, "error", "its mask is missing")
    corr = r.correction
    if corr is None:
        pixels, _ = load_working(store, photo)
    else:
        if not store.corrected_path(photo, corr.card_id).exists():
            return Check(r.analyzer, subject, "error", "its corrected image is missing")
        pixels, sha = sessions.load_corrected(store, corr)
        if sha != corr.sha256:
            return Check(r.analyzer, subject, "differs", "its corrected image changed since")
    mask_arr = load_mask(store, photo, mask.version)
    if mask.is_current and r.input_hash and r.input_hash != input_hash(store, photo, corr):
        return Check(r.analyzer, subject, "differs", "the working image or mask changed since")
    upstream: dict[str, base.Upstream] = {}
    inputs: dict[str, Any] = dict((r.summary or {}).get("inputs") or {})  # type: ignore[call-overload]
    for dep, rid in inputs.items():
        u = session.get(AnalysisResult, int(rid))
        if u is None or u.values is None:
            return Check(r.analyzer, subject, "error", f"its {dep} input (result {rid}) is missing")
        upstream[dep] = base.Upstream(u.id, u.version, u.values)
    if r.status == "failed" and not upstream and analyzer.requires:
        # Stored as failed because an input was missing: nothing was run then either.
        return Check(r.analyzer, subject, "same", "failed for a missing input; not re-run")
    measured = analyzer.run(base.ItemContext(pixels, mask_arr, upstream), dict(r.params or {}))
    diffs: list[str] = []
    if measured.status != r.status:
        diffs.append(f"status: stored {r.status}, re-run {measured.status}")
    if (measured.failure_reason or "") != (r.failure_reason or ""):
        diffs.append(
            f"failure reason: stored {r.failure_reason!r}, re-run {measured.failure_reason!r}"
        )
    diffs += diff(r.values, plain(measured.values), rtol=rtol, atol=atol, path="values")
    if measured.values is not None:
        summary = plain(analyzer.summarise(measured.values))
        stored_summary = {k: v for k, v in (r.summary or {}).items() if k != "inputs"}
        diffs += diff(stored_summary, summary, rtol=rtol, atol=atol, path="summary")
    stored_names = sorted(r.artefacts or [])
    if stored_names != sorted(measured.artefacts):
        diffs.append(f"artefacts: stored {stored_names}, re-run {sorted(measured.artefacts)}")
    else:
        for name in stored_names:
            path = store.artefact_path(photo.item_id, r.id, name)
            if not path.exists():
                diffs.append(f"artefact {name}: file missing")
                continue
            diffs += pixel_diff(f"artefact {name}", _read_png(path), measured.artefacts[name])
    return Check(r.analyzer, subject, "differs" if diffs else "same", diffs=diffs[:MAX_DIFFS])


def _check_card(store: FileStore, card: SessionCard, rtol: float, atol: float) -> Check:
    """Re-run the grey-card check on the stored card image with the stored parameters."""
    subject = f"session {card.session_id} · card v{card.version}"
    if card.method_version != correction.VERSION:
        return Check(
            card.method,
            subject,
            "skipped",
            f"stored by v{card.method_version}, code is v{correction.VERSION}",
        )
    path = store.card_path(card.session_id, card.version)
    if not path.exists():
        return Check(card.method, subject, "error", "its card image is missing")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != card.working_sha256:
        return Check(card.method, subject, "differs", "the card image changed since")
    pixels = _read_png(path)
    rect = correction.Rect(**card.rect)
    diffs: list[str] = []
    try:
        values: dict[str, Any] | None = correction.check_card(pixels, rect, dict(card.params))
        reason = None
    except correction.CardRefused as exc:
        values, reason = None, str(exc)
    status = "ok" if values is not None else "refused"
    if status != card.status:
        diffs.append(f"status: stored {card.status}, re-run {status}")
    if (reason or "") != (card.refusal_reason or ""):
        diffs.append(f"refusal: stored {card.refusal_reason!r}, re-run {reason!r}")
    if values is not None and card.values is not None:
        values = {k: v for k, v in values.items() if k != "params"}
        diffs += diff(card.values, plain(values), rtol=rtol, atol=atol, path="values")
    return Check(card.method, subject, "differs" if diffs else "same", diffs=diffs[:MAX_DIFFS])


def _check_correction(store: FileStore, photo: Photo, corr: ItemCorrection) -> Check:
    """Apply the card's gains to the working image again and compare with the stored
    corrected image, pixel for pixel."""
    subject = f"{_subject(photo)} · corrected with card {corr.card_id}"
    path = store.corrected_path(photo, corr.card_id)
    if not path.exists():
        return Check(correction.NAME, subject, "error", "its corrected image is missing")
    working, _ = load_working(store, photo)
    fixed, _ = correction.apply(working, corr.card.gains)
    diffs = pixel_diff("corrected image", _read_png(path), fixed)
    return Check(correction.NAME, subject, "differs" if diffs else "same", diffs=diffs)


def _check_similarity(
    session: Session, snap: CollectionSnapshot, rtol: float, atol: float
) -> Check:
    subject = f"snapshot {snap.id}"
    if snap.method_version != sim.SIMILARITY_VERSION:
        return Check(
            "similarity",
            subject,
            "skipped",
            f"stored by v{snap.method_version}, code is v{sim.SIMILARITY_VERSION}",
        )
    weights: dict[str, float] = dict((snap.params or {}).get("weights") or {})  # type: ignore[call-overload]
    specimens, _ = sim.gather(session)
    if len(specimens) < sim.MIN_N or sim.fingerprint(specimens, weights) != snap.fingerprint:
        return Check("similarity", subject, "skipped", "made from earlier results; not current")
    values = plain(sim.compute(specimens, weights))
    diffs = diff(snap.values, values, rtol=rtol, atol=atol, path="values")
    return Check("similarity", subject, "differs" if diffs else "same", diffs=diffs)


def _check_experiment(
    session: Session, snap: CollectionSnapshot, rtol: float, atol: float
) -> Check:
    subject = f"snapshot {snap.id}"
    exp = EXPERIMENTS.get(snap.method)
    if exp is None or exp.collect is None or exp.compute is None:
        return Check(snap.method, subject, "skipped", "this experiment is no longer registered")
    if snap.method_version != exp.version:
        return Check(
            snap.method,
            subject,
            "skipped",
            f"stored by v{snap.method_version}, code is v{exp.version}",
        )
    collected = exp.collect(session, dict(snap.params or {}))
    if collected.fingerprint != snap.fingerprint:
        return Check(snap.method, subject, "skipped", "made from earlier results; not current")
    values = plain(exp.compute(collected))
    diffs = diff(snap.values, values, rtol=rtol, atol=atol, path="values")
    return Check(snap.method, subject, "differs" if diffs else "same", diffs=diffs)


def _check_outfits(session: Session, run: OutfitRun, rtol: float, atol: float) -> Check:
    subject = f"outfit run {run.id}"
    if run.engine_version != eng.ENGINE_VERSION:
        return Check(
            "styling.rules",
            subject,
            "skipped",
            f"stored by v{run.engine_version}, code is v{eng.ENGINE_VERSION}",
        )
    rule_set = session.get(StylingRuleSet, run.rule_set_id)
    if rule_set is None:
        return Check("styling.rules", subject, "error", "its rule set is missing")
    pool = outfits.gather(session)
    if outfits.fingerprint(rule_set, pool) != run.fingerprint:
        return Check("styling.rules", subject, "skipped", "made from earlier results; not current")
    result = eng.recommend(parse(rule_set.yaml), pool.pieces)
    stored = {
        "stats": run.stats,
        "outfits": [
            {"rank": o.rank, "item_ids": o.item_ids, "score": o.score, "trace": o.trace}
            for o in sorted(run.recommendations, key=lambda o: o.rank)
        ],
    }
    rerun = plain(
        {
            "stats": result["stats"],
            "outfits": [
                {
                    "rank": o["rank"],
                    "item_ids": o["item_ids"],
                    "score": o["score"],
                    "trace": {"passed": o["passed"], "rules": o["trace"]},
                }
                for o in result["outfits"]
            ],
        }
    )
    diffs = diff(plain(stored), rerun, rtol=rtol, atol=atol)
    return Check("styling.rules", subject, "differs" if diffs else "same", diffs=diffs)


def _guard(step: str, subject: str, fn: Any, *args: Any) -> Check:
    try:
        return fn(*args)  # type: ignore[no-any-return]
    except Exception as exc:  # a crash in one check must not hide the others
        return Check(step, subject, "error", f"{type(exc).__name__}: {exc}")


# --- entry point ----------------------------------------------------------------------


def reproduce(
    session: Session,
    store: FileStore,
    *,
    working_long_side: int,
    item_ids: Iterable[int] | None = None,
    all_versions: bool = False,
    rtol: float = 0.0,
    atol: float = 0.0,
) -> Report:
    """Re-run and compare. By default the current mask and current results of every item;
    `all_versions` checks every stored mask and result."""
    report = Report(rtol=rtol, atol=atol)
    stmt = select(Item).order_by(Item.id)
    if item_ids is not None:
        stmt = stmt.where(Item.id.in_(list(item_ids)))
    items = list(session.scalars(stmt).unique().all())
    for photo in (p for item in items for p in item.photos):
        s = _subject(photo)
        report.add(_guard("normalise", s, _check_normalise, store, photo, working_long_side))
        masks = sorted(photo.masks, key=lambda m: m.version)
        if not all_versions:
            masks = [m for m in masks if m.is_current]
        for m in masks:
            report.add(
                _guard("isolation", f"{s} · mask v{m.version}", _check_mask, store, photo, m)
            )
        results = sorted(photo.results, key=lambda r: r.id)
        if not all_versions:
            results = [r for r in results if r.is_current]
        corrections = sorted({r.correction_id for r in results if r.correction_id is not None})
        for cid in corrections:
            corr = session.get(ItemCorrection, cid)
            if corr is not None:
                report.add(
                    _guard(
                        correction.NAME, f"{s} · correction", _check_correction, store, photo, corr
                    )
                )
        for r in results:
            report.add(
                _guard(
                    r.analyzer,
                    f"{s} · result {r.id}",
                    _check_result,
                    session,
                    store,
                    photo,
                    r,
                    rtol,
                    atol,
                )
            )
    if item_ids is None:
        cards = session.scalars(select(SessionCard).order_by(SessionCard.id)).all()
        for card in cards:
            if all_versions or card.is_current:
                report.add(
                    _guard(
                        correction.NAME,
                        f"session {card.session_id} · card v{card.version}",
                        _check_card,
                        store,
                        card,
                        rtol,
                        atol,
                    )
                )
        snaps = session.scalars(select(CollectionSnapshot).order_by(CollectionSnapshot.id)).all()
        for snap in snaps:
            subject = f"snapshot {snap.id}"
            if snap.kind == sim.KIND:
                report.add(
                    _guard("similarity", subject, _check_similarity, session, snap, rtol, atol)
                )
            else:
                report.add(
                    _guard(snap.method, subject, _check_experiment, session, snap, rtol, atol)
                )
        for run in session.scalars(select(OutfitRun).order_by(OutfitRun.id)).all():
            report.add(
                _guard(
                    "styling.rules",
                    f"outfit run {run.id}",
                    _check_outfits,
                    session,
                    run,
                    rtol,
                    atol,
                )
            )
    return report
