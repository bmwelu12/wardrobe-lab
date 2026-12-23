"""Styling rules and outfit recommendations (statement kind: opinion)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from wardrobe_lab.api.deps import SessionDep
from wardrobe_lab.api.schemas import (
    EvaluateIn,
    EvaluationOut,
    Feedback,
    FeedbackIn,
    FeedbackOut,
    OutfitOut,
    OutfitPiece,
    OutfitsOut,
    PoolSummary,
    PreviewOut,
    RuleErrorOut,
    RuleSetOut,
    RulesIn,
    RuleSummary,
)
from wardrobe_lab.services import outfits as svc
from wardrobe_lab.services import views
from wardrobe_lab.storage.models import Item, StylingRuleSet
from wardrobe_lab.styling import default_yaml
from wardrobe_lab.styling.rules import RulesInvalid, parse

router = APIRouter(tags=["styling"])


def rule_set_out(rs: StylingRuleSet) -> RuleSetOut:
    parsed = parse(rs.yaml)
    return RuleSetOut(
        id=rs.id,
        version=rs.version,
        yaml=rs.yaml,
        is_default=rs.yaml == default_yaml(),
        created_at=rs.created_at,
        size={"min": parsed.size.min, "max": parsed.size.max},
        show=parsed.show,
        rules=[
            RuleSummary(
                id=r.id,
                kind=r.kind,
                description=r.description,
                weight=r.weight,
                unless=r.unless,
                checks=[c.type for c in r.checks],
            )
            for r in parsed.rules
        ],
    )


def invalid(e: RulesInvalid) -> HTTPException:
    return HTTPException(
        status.HTTP_422_UNPROCESSABLE_CONTENT,
        {"message": "the rules do not validate", "errors": [x.model_dump() for x in e.errors]},
    )


@router.get("/styling/rules", response_model=RuleSetOut)
def get_rules(session: SessionDep) -> RuleSetOut:
    return rule_set_out(svc.active_rule_set(session))


@router.get("/styling/rules/default", response_model=RulesIn)
def get_default_rules() -> RulesIn:
    return RulesIn(yaml=default_yaml())


@router.put("/styling/rules", response_model=RuleSetOut)
def put_rules(session: SessionDep, body: RulesIn) -> RuleSetOut:
    """Validate and save the rules as a new version; it becomes the active set."""
    try:
        return rule_set_out(svc.save_rules(session, body.yaml))
    except RulesInvalid as e:
        raise invalid(e) from None


def pieces_out(session: Session, ids: set[int], pool: svc.Pool) -> list[OutfitPiece]:
    by_id = {p.item_id: p for p in pool.pieces}
    out = []
    for item in sorted(
        session.scalars(select(Item).where(Item.id.in_(ids))).unique().all(), key=lambda i: i.id
    ):
        rec = item.record
        p = by_id.get(item.id)
        out.append(
            OutfitPiece(
                id=item.id,
                catalogue_number=item.catalogue_number,
                name=rec.name if rec else None,
                type=rec.type if rec else None,
                category=rec.category if rec else None,
                print_family=rec.print_family if rec else None,
                hexes=list(p.hexes) if p else [],
                cutout=views.cutout_url(item.primary_photo),
            )
        )
    return out


def pool_summary(pool: svc.Pool) -> PoolSummary:
    by_type: dict[str, int] = {}
    for p in pool.pieces:
        by_type[str(p.type)] = by_type.get(str(p.type), 0) + 1
    prints = sum(1 for p in pool.pieces if p.is_print)
    return PoolSummary(
        pieces=len(pool.pieces),
        by_type=by_type,
        prints=prints,
        partners=len(pool.pieces) - prints,
    )


def _feedback(latest: dict[str, Any], item_ids: list[int]) -> Feedback | None:
    got = latest.get(svc.items_key(item_ids))
    return None if got is None else Feedback(verdict=got[0], created_at=got[1])


@router.get("/outfits", response_model=OutfitsOut)
def get_outfits(session: SessionDep) -> OutfitsOut:
    """Outfits from the active rules on the collection as it is now (stored per set of
    inputs and reused). Every outfit is a styling opinion, with its trace."""
    run = svc.run(session)
    pool = svc.gather(session)
    latest = svc.latest_feedback(session)
    ids = {i for r in run.recommendations for i in r.item_ids}
    return OutfitsOut(
        run_id=run.id,
        fingerprint=run.fingerprint,
        engine_version=run.engine_version,
        rule_set={"id": run.rule_set_id, "version": run.rule_set.version},
        created_at=run.created_at,
        duration_ms=run.duration_ms,
        stats=run.stats,
        outfits=[
            OutfitOut(
                id=r.id,
                rank=r.rank,
                item_ids=r.item_ids,
                score=r.score,
                passed=r.trace["passed"],
                trace=r.trace["rules"],
                explanation=svc.explanation(pool, r.item_ids, r.trace["rules"]),  # type: ignore[arg-type]
                feedback=_feedback(latest, r.item_ids),
            )
            for r in run.recommendations
        ],
        pieces=pieces_out(session, ids, pool),
        excluded=run.excluded,
        pool=pool_summary(pool),
    )


@router.post("/styling/rules/preview", response_model=PreviewOut)
def preview(session: SessionDep, body: RulesIn) -> PreviewOut:
    """Outfits from unsaved rules, for the editor's live preview. Nothing is stored."""
    try:
        _, result, pool = svc.preview(session, body.yaml)
    except RulesInvalid as e:
        return PreviewOut(
            valid=False, errors=[RuleErrorOut(**x.model_dump()) for x in e.errors], result=None
        )
    latest = svc.latest_feedback(session)
    ids = {i for o in result["outfits"] for i in o["item_ids"]}
    return PreviewOut(
        valid=True,
        errors=[],
        result=OutfitsOut(
            run_id=None,
            fingerprint=None,
            engine_version=result["engine_version"],
            rule_set={"id": None, "version": None},
            created_at=None,
            duration_ms=None,
            stats=result["stats"],
            outfits=[
                OutfitOut(
                    id=None,
                    rank=o["rank"],
                    item_ids=o["item_ids"],
                    score=o["score"],
                    passed=o["passed"],
                    trace=o["trace"],
                    explanation=svc.explanation(pool, o["item_ids"], o["trace"]),
                    feedback=_feedback(latest, o["item_ids"]),
                )
                for o in result["outfits"]
            ],
            pieces=pieces_out(session, ids, pool),
            excluded=pool.excluded,
            pool=pool_summary(pool),
        ),
    )


@router.post("/outfits/evaluate", response_model=EvaluationOut)
def evaluate(session: SessionDep, body: EvaluateIn) -> EvaluationOut:
    """The active rules applied to pieces you chose (a manual override)."""
    try:
        return EvaluationOut(**svc.evaluate(session, body.item_ids))
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from None


@router.post("/outfits/feedback", response_model=FeedbackOut, status_code=201)
def feedback(session: SessionDep, body: FeedbackIn) -> FeedbackOut:
    """Record that an outfit was worn or rejected (or clear it). Recorded data only:
    it never changes a measurement, a rule or a score."""
    try:
        fb = svc.add_feedback(session, body.item_ids, body.verdict, body.recommendation_id)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from None
    return FeedbackOut(
        id=fb.id,
        item_ids=[int(x) for x in fb.items_key.split(",")],
        verdict=fb.verdict,
        recommendation_id=fb.recommendation_id,
        created_at=fb.created_at,
    )
