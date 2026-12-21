"""Command line: `python -m wardrobe_lab.cli <command>` (or `wardrobe-lab-cli`).

  reproduce       re-run every stored analysis from the originals and compare; exits 1 if
                  anything differs (services/reproduce.py)
  export-methods  JSON of every method and its parameters, and for each storyboard
                  (episode) the exact results, versions and parameters it shows
  remeasure       re-run results made by older method versions, keeping the old ones,
                  and report every value and finding before → after
                  (services/remeasure.py)

All read the data folder of the Settings (WARDROBE_LAB_DATA_DIR or --data-dir).
reproduce and export-methods write nothing to it; remeasure adds new results and
snapshots, and saves its report in <data>/reports/.
"""

from __future__ import annotations

import argparse
import json
import platform
import sys
from dataclasses import asdict
from datetime import UTC, datetime
from importlib import metadata
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from wardrobe_lab import __version__
from wardrobe_lab.analysis.methods import methods
from wardrobe_lab.config import Settings
from wardrobe_lab.storage.db import database_url, make_engine, migrate, session_factory
from wardrobe_lab.storage.files import FileStore
from wardrobe_lab.storage.models import (
    AnalysisResult,
    CollectionSnapshot,
    ItemMask,
    OutfitRecommendation,
    Storyboard,
    StylingRuleSet,
)

LIBRARIES = ("numpy", "opencv-python-headless", "pillow", "scikit-learn", "scipy", "sqlalchemy")


def _open(settings: Settings) -> tuple[Session, FileStore]:
    url = database_url(settings.data_dir)
    if not (settings.data_dir / "lab.sqlite3").exists():
        raise SystemExit(f"No Wardrobe Lab data in {settings.data_dir}")
    migrate(url)
    return session_factory(make_engine(url))(), FileStore(settings.data_dir)


def software() -> dict[str, Any]:
    libs = {}
    for name in LIBRARIES:
        try:
            libs[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return {"wardrobe_lab": __version__, "python": platform.python_version(), "libraries": libs}


# --- export-methods -------------------------------------------------------------------


def _result_params(r: AnalysisResult) -> dict[str, Any]:
    return {
        "result_id": r.id,
        "version": r.version,
        "params": r.params,
        "overrides": r.overrides,
        "inputs": (r.summary or {}).get("inputs"),
    }


def _source_detail(session: Session, src: dict[str, Any], item_id: Any) -> dict[str, Any]:
    """A provenance entry from the Studio resolver, with the full parameters behind it."""
    out = dict(src)
    rid = src.get("result_id")
    kind = src.get("kind")
    if kind == "mask" and item_id is not None:
        m = session.scalar(
            select(ItemMask).where(
                ItemMask.item_id == int(item_id), ItemMask.version == src.get("mask_version")
            )
        )
        if m is not None:
            out.update(
                item=m.item_id, params=m.params, created_by=m.created_by, corrections=m.corrections
            )
    elif kind == "result" and rid is not None:
        r = session.get(AnalysisResult, int(rid))
        if r is not None:
            out.update(_result_params(r))
    elif kind == "result" and src.get("result_ids"):
        out["results"] = {
            name: _result_params(r)
            for name, i in src["result_ids"].items()
            if i is not None and (r := session.get(AnalysisResult, int(i))) is not None
        }
    elif kind == "snapshot" and rid is not None:
        s = session.get(CollectionSnapshot, int(rid))
        if s is not None:
            out.update(method=s.method, version=s.method_version, params=s.params)
    elif kind == "outfit" and rid is not None:
        rec = session.get(OutfitRecommendation, int(rid))
        if rec is not None:
            rules = session.get(StylingRuleSet, rec.run.rule_set_id)
            out["rules"] = (
                None
                if rules is None
                else {"version": rules.version, "sha256": rules.sha256, "yaml": rules.yaml}
            )
    return out


def episode(session: Session, board: Storyboard) -> dict[str, Any]:
    from wardrobe_lab.services import studio

    scenes = []
    used: dict[tuple[str, str], None] = {}
    for sc in sorted(board.scenes, key=lambda s: s.position):
        res = studio.resolve(session, sc)
        sources = [_source_detail(session, s, sc.bindings.get("item")) for s in res.sources]
        for s in sources:
            if s.get("analyzer") and s.get("version"):
                used[(str(s["analyzer"]), str(s["version"]))] = None
        scenes.append(
            {
                "position": sc.position + 1,
                "template": sc.template,
                "status": res.status,
                "duration_ms": sc.duration_ms,
                "transition": sc.transition,
                "sources": sources,
            }
        )
    return {
        "storyboard": board.id,
        "title": board.title,
        "experiment": board.experiment_id,
        "version": board.version,
        "format": board.format,
        "methods_used": [{"name": n, "version": v} for n, v in used],
        "scenes": scenes,
    }


def export_methods(session: Session, settings: Settings, board_id: int | None) -> dict[str, Any]:
    boards = session.scalars(select(Storyboard).order_by(Storyboard.id)).unique().all()
    if board_id is not None:
        boards = [b for b in boards if b.id == board_id]
        if not boards:
            raise SystemExit(f"No storyboard {board_id}")
    return {
        "exported_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "software": software(),
        "settings": {
            "working_long_side": settings.working_long_side,
            "random_seed": settings.random_seed,
        },
        "methods": [asdict(m) for m in methods(settings.working_long_side)],
        "episodes": [episode(session, b) for b in boards],
    }


# --- main -----------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="wardrobe-lab-cli", description=__doc__.split("\n")[0])
    p.add_argument("--data-dir", type=Path, help="data folder (default: settings)")
    sub = p.add_subparsers(dest="command", required=True)
    r = sub.add_parser("reproduce", help="re-run every stored analysis and compare")
    r.add_argument("--all", action="store_true", help="every stored version, not only current")
    r.add_argument("--item", type=int, action="append", help="only these items (repeatable)")
    r.add_argument("--rtol", type=float, default=0.0, help="relative float tolerance")
    r.add_argument("--atol", type=float, default=0.0, help="absolute float tolerance")
    r.add_argument("--json", type=Path, help="also write the report as JSON here")
    r.add_argument("-v", "--verbose", action="store_true", help="list matching checks too")
    e = sub.add_parser("export-methods", help="JSON of methods and of each episode's sources")
    e.add_argument("--storyboard", type=int, help="only this storyboard")
    e.add_argument("--out", type=Path, help="write here instead of standard output")
    m = sub.add_parser("remeasure", help="re-run outdated results and report before → after")
    m.add_argument("--item", type=int, action="append", help="only these items (repeatable)")
    m.add_argument("--dry-run", action="store_true", help="list what is outdated; change nothing")
    args = p.parse_args(argv)

    settings = Settings(data_dir=args.data_dir) if args.data_dir else Settings()
    session, store = _open(settings)
    with session:
        if args.command == "reproduce":
            from wardrobe_lab.services.reproduce import reproduce

            report = reproduce(
                session,
                store,
                working_long_side=settings.working_long_side,
                item_ids=args.item,
                all_versions=args.all,
                rtol=args.rtol,
                atol=args.atol,
            )
            session.rollback()  # read-only: nothing to keep
            print(report.text(verbose=args.verbose))
            if args.json:
                args.json.write_text(json.dumps(report.as_dict(), indent=2))
            return 0 if report.ok else 1
        if args.command == "remeasure":
            from wardrobe_lab.services import remeasure

            rep = remeasure.remeasure(session, store, item_ids=args.item, dry_run=args.dry_run)
            if args.dry_run:
                session.rollback()
                print(rep.text())
                return 0
            md, js = remeasure.write(rep, settings.data_dir / "reports")
            print(rep.text())
            print(f"Report saved: {md} and {js.name}")
            return 1 if rep.errors else 0
        data = export_methods(session, settings, args.storyboard)
        session.rollback()
        text = json.dumps(data, indent=2, ensure_ascii=False, default=str)
        if args.out:
            args.out.write_text(text + "\n")
            print(f"Wrote {args.out} ({len(data['episodes'])} episodes)")
        else:
            print(text)
        return 0


if __name__ == "__main__":
    sys.exit(main())
