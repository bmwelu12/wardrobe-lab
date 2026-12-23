"""Outfit recommendations: rule-set versions, the outfit pool, stored runs and feedback.

The pool is every specimen with a recorded type and measured colours and print (the
features similarity uses). The Print Intensity Index is the M6 index with equal
weights over the print pieces only (partners have none), as in Experiment 001.

A run is stored with a fingerprint of the rule set, the engine version and, per
measured specimen, its records and result ids; it is reused while they all match.
Feedback (worn / rejected) is recorded data: it is stored apart and never changes a
measurement, a rule or a score.
"""

from __future__ import annotations

import hashlib
import json
import time
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from wardrobe_lab.services import collection
from wardrobe_lab.services import similarity as sim
from wardrobe_lab.storage import stored_once
from wardrobe_lab.storage.models import (
    Item,
    OutfitFeedback,
    OutfitRecommendation,
    OutfitRun,
    StylingRuleSet,
)
from wardrobe_lab.styling import default_yaml
from wardrobe_lab.styling import engine as eng
from wardrobe_lab.styling.explain import explain
from wardrobe_lab.styling.rules import RuleSet, parse

VERDICTS = ("worn", "rejected", "cleared")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# --- rule sets ------------------------------------------------------------------------


# The shipped default rules of earlier releases (SHA-256 of the YAML text). An active rule
# set still equal to one of them was never edited, so it follows the shipped default.
EARLIER_DEFAULTS = frozenset(
    {
        # 0.9.0–0.15.1; 0.16.0 adds "one-jacket" and lets shorts and skirts go with anything.
        "8405129c02e6cf0d78aa4c1089287512febd601fb0ef511a1594458dcdfbba46",
        # 0.16.0; 0.16.1 adds trousers, shorts and sneakers rules and plain descriptions.
        "f4cf3219d9c8f28b6bcb1d2a4b4aaad6b411b39febd410de93e1d07faec5ae84",
        # 0.16.1; 0.16.2 adds complete outfits, layering and print accents, and drops the
        # oxblood-accent preference (its colour came from the site's palette, not the owner).
        "438dff7e7e27382a386e3cd7b01163c1eddb73fabcd932148bc476f44a3ebda2",
    }
)


def _untouched_default(session: Session, active: StylingRuleSet) -> bool:
    """Every rule set ever stored is an earlier shipped default: the owner never edited one."""
    shas = set(session.scalars(select(StylingRuleSet.sha256)))
    return active.sha256 in EARLIER_DEFAULTS and shas <= EARLIER_DEFAULTS


def active_rule_set(session: Session) -> StylingRuleSet:
    """The active rule set; the shipped default becomes version 1 on first use."""

    def find() -> StylingRuleSet | None:
        return session.scalar(select(StylingRuleSet).where(StylingRuleSet.is_active.is_(True)))

    with stored_once.COMPUTE:
        found = find()
        if found is not None and _untouched_default(session, found):
            # The rules were never edited: they follow the current shipped default, saved as a
            # new version (the earlier one stays in the history and can be made active again).
            text = default_yaml()
            found.is_active = False
            rs = StylingRuleSet(
                version=found.version + 1, yaml=text, sha256=_sha(text), is_active=True
            )
            session.add(rs)
            session.commit()
            return rs
        if found is not None:
            return found
        text = default_yaml()
        parse(text)
        rs = StylingRuleSet(version=1, yaml=text, sha256=_sha(text), is_active=True)
        return stored_once.insert_or_existing(session, rs, find)


def save_rules(session: Session, text: str) -> StylingRuleSet:
    """Validate and store a new version (RulesInvalid if it does not validate). Text that
    matches a saved version exactly makes that version active again instead."""
    with stored_once.COMPUTE:
        return _save_rules(session, text)


def _save_rules(session: Session, text: str) -> StylingRuleSet:
    parse(text)
    current = active_rule_set(session)
    sha = _sha(text)
    if current.sha256 == sha:
        return current
    earlier = session.scalar(
        select(StylingRuleSet).where(StylingRuleSet.sha256 == sha).order_by(StylingRuleSet.id)
    )
    session.execute(update(StylingRuleSet).values(is_active=False))
    if earlier is not None and earlier.yaml == text:
        earlier.is_active = True
        session.commit()
        return earlier
    latest = session.scalar(select(func.max(StylingRuleSet.version))) or 0
    rs = StylingRuleSet(version=latest + 1, yaml=text, sha256=sha, is_active=True)
    session.add(rs)
    session.commit()
    return rs


# --- pool -----------------------------------------------------------------------------


@dataclass
class Pool:
    pieces: list[eng.Piece]
    excluded: list[dict[str, Any]]
    inputs: list[dict[str, Any]]  # every measured specimen: records and result ids


def gather(session: Session) -> Pool:
    specimens, not_measured = sim.gather(session)
    items = {i.id: i for i in session.scalars(select(Item)).unique().all()}

    def family(item_id: int) -> str | None:
        rec = items[item_id].record
        return rec.print_family.value if rec and rec.print_family else None

    prints = [s for s in specimens if family(s.item_id) != "none"]
    pii: dict[int, float] = {}
    if len(prints) >= collection.MIN_N:
        out = collection.index(
            [
                collection.Row(s.item_id, {k: s.texture[k] for k in collection.METRIC_KEYS})
                for s in prints
            ],
            {},
        )
        pii = {r["item_id"]: float(r["index"]) for r in out["rows"] if r["index"] is not None}
    pieces: list[eng.Piece] = []
    inputs: list[dict[str, Any]] = []
    excluded = list(not_measured)
    for s in specimens:
        rec = items[s.item_id].record
        kind = rec.type.value if rec and rec.type else None
        category = rec.category if rec else None
        inputs.append(
            {
                **s.inputs,
                "type": kind,
                "category": category,
                "print_family": family(s.item_id),
            }
        )
        if kind is None:
            excluded.append({"item_id": s.item_id, "reason": "type not recorded"})
            continue
        pieces.append(
            eng.Piece(
                item_id=s.item_id,
                name=rec.name if rec else None,
                type=kind,
                category=category,
                print_family=family(s.item_id),
                palette=s.palette,
                hexes=s.hexes,
                metrics={**s.texture, "print_intensity": pii.get(s.item_id)},
            )
        )
    return Pool(pieces, sorted(excluded, key=lambda x: x["item_id"]), inputs)


def fingerprint(rule_set: StylingRuleSet, pool: Pool) -> str:
    payload = {
        "engine": eng.ENGINE_VERSION,
        "rules": rule_set.sha256,
        "inputs": sorted(pool.inputs, key=lambda x: x["item"]),
        "excluded": pool.excluded,
    }
    return _sha(json.dumps(payload, sort_keys=True))


def current_fingerprint(session: Session) -> str:
    return fingerprint(active_rule_set(session), gather(session))


# --- runs -----------------------------------------------------------------------------


def run(session: Session) -> OutfitRun:
    """The run for the active rules and the collection as it is now (stored or reused)."""
    with stored_once.COMPUTE:
        return _run(session)


def _run(session: Session) -> OutfitRun:
    rule_set = active_rule_set(session)
    pool = gather(session)
    fp = fingerprint(rule_set, pool)

    def find() -> OutfitRun | None:
        return session.scalar(select(OutfitRun).where(OutfitRun.fingerprint == fp))

    found = find()
    if found is not None:
        return found
    t0 = time.perf_counter()
    result = eng.recommend(parse(rule_set.yaml), pool.pieces)
    out = OutfitRun(
        rule_set_id=rule_set.id,
        engine_version=result["engine_version"],
        fingerprint=fp,
        inputs=pool.inputs,
        stats=result["stats"],
        excluded=pool.excluded,
        duration_ms=int((time.perf_counter() - t0) * 1000),
    )
    for o in result["outfits"]:
        out.recommendations.append(
            OutfitRecommendation(
                rank=o["rank"],
                item_ids=o["item_ids"],
                score=o["score"],
                trace={"passed": o["passed"], "rules": o["trace"]},
            )
        )
    return stored_once.insert_or_existing(session, out, find)


def preview(session: Session, text: str) -> tuple[RuleSet, dict[str, Any], Pool]:
    """Recommendations for unsaved rules (RulesInvalid if they do not validate)."""
    rs = parse(text)
    pool = gather(session)
    return rs, eng.recommend(rs, pool.pieces), pool


def explanation(
    pool: Pool, item_ids: list[int], trace: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The outfit's explanation, written now from its trace and the pieces as they are
    recorded now (so a saved outfit reads with today's names)."""
    by_id = {p.item_id: p for p in pool.pieces}
    return [line.as_dict() for line in explain(by_id, item_ids, trace)]


def evaluate(session: Session, item_ids: list[int]) -> dict[str, Any]:
    """The active rules applied to a chosen set of pieces (ValueError if not possible)."""
    ids = sorted(set(item_ids))
    if not 2 <= len(ids) <= 4:
        raise ValueError("an outfit has 2 to 4 different pieces")
    rule_set = active_rule_set(session)
    pool = gather(session)
    result = eng.evaluate_set(parse(rule_set.yaml), pool.pieces, ids)
    return {
        **result,
        "explanation": explanation(pool, result["item_ids"], result["trace"]),
        "rule_set": {"id": rule_set.id, "version": rule_set.version},
        "fingerprint": fingerprint(rule_set, pool),
    }


# --- feedback -------------------------------------------------------------------------


def items_key(item_ids: list[int]) -> str:
    return ",".join(str(i) for i in sorted(set(item_ids)))


def add_feedback(
    session: Session, item_ids: list[int], verdict: str, recommendation_id: int | None
) -> OutfitFeedback:
    if verdict not in VERDICTS:
        raise ValueError(f"verdict must be one of {', '.join(VERDICTS)}")
    if not 2 <= len(set(item_ids)) <= 4:
        raise ValueError("an outfit has 2 to 4 different pieces")
    if recommendation_id is not None:
        rec = session.get(OutfitRecommendation, recommendation_id)
        if rec is None:
            raise ValueError(f"no recommendation {recommendation_id}")
        if items_key(rec.item_ids) != items_key(item_ids):
            raise ValueError("those pieces are not that recommendation")
    fb = OutfitFeedback(
        items_key=items_key(item_ids), recommendation_id=recommendation_id, verdict=verdict
    )
    session.add(fb)
    session.commit()
    return fb


def latest_feedback(session: Session) -> dict[str, tuple[str, datetime]]:
    """The latest verdict per set of pieces ('cleared' entries remove it)."""
    out: dict[str, tuple[str, datetime]] = {}
    for fb in session.scalars(select(OutfitFeedback).order_by(OutfitFeedback.id)):
        if fb.verdict == "cleared":
            out.pop(fb.items_key, None)
        else:
            out[fb.items_key] = (fb.verdict, fb.created_at)
    return out
