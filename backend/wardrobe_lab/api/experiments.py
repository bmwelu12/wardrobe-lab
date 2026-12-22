"""Experiment routes: the registered experiments and their findings on the collection."""

from __future__ import annotations

from datetime import date
from typing import Annotated, Any

from fastapi import APIRouter, HTTPException, Query, status
from sqlalchemy import select

from wardrobe_lab.api.deps import SessionDep
from wardrobe_lab.api.schemas import (
    BasisMix,
    ExperimentItem,
    ExperimentStatus,
    ExperimentSummary,
    FindingsOut,
)
from wardrobe_lab.experiments import REGISTRY, ExperimentDef
from wardrobe_lab.services import experiments, sessions
from wardrobe_lab.storage.models import Item

router = APIRouter(tags=["experiments"])


def summary(exp: ExperimentDef) -> ExperimentSummary:
    return ExperimentSummary(
        id=exp.id,
        number=exp.number,
        title=exp.title,
        question=exp.question,
        version=exp.version,
        required_analyzers=list(exp.required_analyzers),
    )


def experiment_or_404(exp_id: str) -> ExperimentDef:
    try:
        return experiments.get(exp_id)
    except KeyError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"no experiment {exp_id!r}") from None


@router.get("/experiments", response_model=list[ExperimentSummary])
def list_experiments() -> list[ExperimentSummary]:
    return [summary(e) for e in sorted(REGISTRY.values(), key=lambda e: e.number)]


@router.get("/experiments/{exp_id}/status", response_model=ExperimentStatus)
def experiment_status(session: SessionDep, exp_id: str) -> ExperimentStatus:
    """Where the findings stand; reads only, computes nothing."""
    return ExperimentStatus.model_validate(experiments.status(session, experiment_or_404(exp_id)))


@router.get("/experiments/{exp_id}/findings", response_model=FindingsOut)
def findings(
    session: SessionDep,
    exp_id: str,
    as_of: Annotated[
        date | None, Query(description="reference date for time-based metrics (default today)")
    ] = None,
) -> FindingsOut:
    """Every finding of the experiment on the collection as it is now. Computed once per
    set of inputs and stored as a snapshot; repeated requests reuse it."""
    exp = experiment_or_404(exp_id)
    snap = experiments.run(session, exp, {"as_of": as_of} if as_of else {})
    v: dict[str, Any] = dict(snap.values)
    items = sorted(session.scalars(select(Item)).unique().all(), key=lambda i: i.id)
    out_items = []
    for item in items:
        mask = item.current_mask
        rec = item.record
        out_items.append(
            ExperimentItem(
                id=item.id,
                catalogue_number=item.catalogue_number,
                name=rec.name if rec else None,
                print_family=rec.print_family if rec else None,
                cutout=(
                    f"/api/items/{item.id}/masks/{mask.version}/files/cutout"
                    if mask is not None and mask.status == "ok"
                    else None
                ),
            )
        )
    return FindingsOut(
        experiment=summary(exp),
        snapshot_id=snap.id,
        fingerprint=snap.fingerprint,
        created_at=snap.created_at,
        duration_ms=snap.duration_ms,
        as_of=date.fromisoformat(v["as_of"]),
        params=v["params"],
        n_items=v["n_items"],
        n_specimens=v["n_specimens"],
        findings=v["findings"],
        profile=v["profile"],
        items=out_items,
        excluded=v["excluded"],
        basis=BasisMix.model_validate(sessions.basis_mix(session, list(snap.inputs or []))),
    )
