"""The outfit engine: candidate generation, rule evaluation, scores and traces.

Pure functions of a rule set and a list of pieces (recorded fields plus measured colours
and metrics). Nothing here reads the database, so a run can be repeated exactly.

1. Candidates are every combination of `size.min`…`size.max` pieces.
2. Constraints filter. A constraint check that can only get worse as pieces are added
   (a `count` with only a `max`, a `combination` `forbid` pair) prunes every larger
   candidate containing the violating pieces, unless the constraint has an `unless`.
   Pruned candidates are counted, not evaluated.
3. Preferences score: score = Σ weight of passed preferences ÷ Σ weight of the
   preferences that apply to the outfit, so 0 ≤ score ≤ 1. A preference whose `when`
   does not hold neither adds nor subtracts; one that only has no pair to compare
   still counts in the total, as before.
4. Outfits are ranked by score, then fewer pieces, then catalogue numbers.

The output is a styling opinion. Every value a rule used is in the trace, marked
measured (colour distances, metrics) or recorded (types, categories, print families).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from functools import cached_property
from typing import Any, Literal

import numpy as np
from numpy.typing import NDArray

from wardrobe_lab.analysis.colour_space import delta_e00, lab_from_srgb, srgb_from_hex
from wardrobe_lab.styling.garments import category_words, role
from wardrobe_lab.styling.rules import (
    METRICS,
    Check,
    ColourDistance,
    Combination,
    CompleteOutfit,
    Count,
    Filter,
    MetricDifference,
    Rule,
    RuleSet,
)

# 1.1.0: garment roles, complete_outfit, `when`, and scores over the preferences that apply.
ENGINE_VERSION = "1.1.0"
Status = Literal["pass", "fail", "n/a", "unknown"]
MEASURED = "measured"
RECORDED = "recorded"


@dataclass(frozen=True)
class Piece:
    item_id: int
    name: str | None
    type: str | None
    category: str | None
    print_family: str | None  # None: not recorded (counts as print, as in Experiment 001)
    palette: tuple[tuple[tuple[float, float, float], float], ...]  # largest (ground) first
    hexes: tuple[str, ...] = ()
    metrics: Mapping[str, float | None] = field(default_factory=dict)

    @property
    def is_print(self) -> bool:
        return self.print_family != "none"

    @property
    def label(self) -> str:
        return f"No. {self.item_id:03d}"

    @property
    def role(self) -> str | None:
        return role(self.type, self.category)


Body = Count | ColourDistance | MetricDifference | Combination | CompleteOutfit


def _r(x: float, nd: int = 4) -> float:
    return round(float(x), nd)


class Context:
    """Per-run caches: filters and colour distances are computed once per piece pair."""

    def __init__(self, pieces: Sequence[Piece]):
        self.pieces = list(pieces)
        self.n = len(self.pieces)
        self._filters: dict[int, list[bool]] = {}
        self._bodies: dict[int, Body] = {}
        self._keep: list[object] = []
        self._any: dict[float, NDArray[np.float64]] = {}
        self._targets: dict[tuple[str, str, float], NDArray[np.float64]] = {}

    def matches(self, f: Filter) -> list[bool]:
        # Keyed by identity: a rule set's filters live for the whole run.
        got = self._filters.get(id(f))
        if got is None:
            got = [_match(f, p) for p in self.pieces]
            self._filters[id(f)] = got
            self._keep.append(f)
        return got

    def body(self, check: Check) -> Body:
        got = self._bodies.get(id(check))
        if got is None:
            got = self._bodies[id(check)] = check.body
            self._keep.append(check)
        return got

    @cached_property
    def ground(self) -> NDArray[np.float64]:
        g = np.array([p.palette[0][0] for p in self.pieces], dtype=np.float64).reshape(-1, 3)
        return delta_e00(g[:, None, :], g[None, :, :])

    def any_colour(self, min_share: float) -> NDArray[np.float64]:
        got = self._any.get(min_share)
        if got is None:
            got = np.full((self.n, self.n), np.nan)
            cols = [_colours(p, min_share) for p in self.pieces]
            for i in range(self.n):
                for j in range(i, self.n):
                    if len(cols[i]) and len(cols[j]):
                        d = float(np.min(delta_e00(cols[i][:, None, :], cols[j][None, :, :])))
                        got[i, j] = got[j, i] = d
            self._any[min_share] = got
        return got

    def to_target(self, hex_code: str, colour: str, min_share: float) -> NDArray[np.float64]:
        key = (hex_code, colour, min_share)
        got = self._targets.get(key)
        if got is None:
            t = lab_from_srgb(np.array(srgb_from_hex(hex_code), dtype=np.float64))
            out = []
            for p in self.pieces:
                cols = (
                    np.array([p.palette[0][0]], dtype=np.float64)
                    if colour == "ground"
                    else _colours(p, min_share)
                )
                out.append(float(np.min(delta_e00(cols, t[None, :]))) if len(cols) else math.nan)
            got = np.array(out, dtype=np.float64)
            self._targets[key] = got
        return got


def _colours(p: Piece, min_share: float) -> NDArray[np.float64]:
    cols = [lab for lab, share in p.palette if share >= min_share]
    return np.array(cols, dtype=np.float64).reshape(-1, 3)


def _match(f: Filter, p: Piece) -> bool:
    if f.print is not None and p.is_print != f.print:
        return False
    if f.type is not None and p.type not in {t.value for t in f.type}:
        return False
    if f.category is not None and (p.category or "").strip().lower() not in f.category:
        return False
    if f.category_word is not None and not set(category_words(p.category)) & set(f.category_word):
        return False
    if f.garment is not None and p.role not in f.garment:
        return False
    return f.print_family is None or p.print_family in {x.value for x in f.print_family}


# --- checks ---------------------------------------------------------------------------


@dataclass
class CheckResult:
    type: str
    status: Status
    summary: str
    values: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "status": self.status,
            "summary": self.summary,
            "values": self.values,
        }


def _ids(ctx: Context, idx: Sequence[int]) -> list[int]:
    return [ctx.pieces[i].item_id for i in idx]


def _pairs(ctx: Context, idx: Sequence[int], a: Filter, b: Filter) -> list[tuple[int, int]]:
    """Unordered pairs of different pieces, one matching `a` and the other `b`, each
    oriented (a-piece, b-piece)."""
    ma, mb = ctx.matches(a), ctx.matches(b)
    out = []
    for k, p in enumerate(idx):
        for q in idx[k + 1 :]:
            if ma[p] and mb[q]:
                out.append((p, q))
            elif ma[q] and mb[p]:
                out.append((q, p))
    return out


def _decide(meets: list[bool | None], require: str, empty: Status = "n/a") -> Status:
    """Combine per-pair results (None: unknown) under `any` or `all`."""
    if not meets:
        return empty
    known = [m for m in meets if m is not None]
    if require == "all":
        if any(m is False for m in known):
            return "fail"
        return "pass" if len(known) == len(meets) else "unknown"
    if any(known):
        return "pass"
    return "unknown" if len(known) < len(meets) else "fail"


def check_count(ctx: Context, c: Count, idx: Sequence[int]) -> CheckResult:
    m = ctx.matches(c.where)
    hit = [i for i in idx if m[i]]
    ok = c.meets(len(hit))
    return CheckResult(
        "count",
        "pass" if ok else "fail",
        f"{len(hit)} × {c.where.describe()} (needs {c.bound_text()})",
        [
            {
                "label": c.where.describe(),
                "items": _ids(ctx, hit),
                "value": len(hit),
                "unit": "pieces",
                "kind": RECORDED,
                "meets": ok,
            }
        ],
    )


def check_colour(ctx: Context, c: ColourDistance, idx: Sequence[int]) -> CheckResult:
    which = (
        "ground colours" if c.colour == "ground" else f"closest colours (share ≥ {c.min_share:g})"
    )
    values: list[dict[str, Any]] = []
    meets: list[bool | None] = []
    if c.to is not None:
        d = ctx.to_target(c.to, c.colour, c.min_share)
        m = ctx.matches(c.where)
        for i in idx:
            if not m[i]:
                continue
            x = d[i]
            ok = None if math.isnan(x) else c.meets(float(x))
            meets.append(ok)
            values.append(
                {
                    "label": f"{ctx.pieces[i].label} ↔ {c.to}",
                    "items": [ctx.pieces[i].item_id],
                    "value": None if math.isnan(x) else _r(x, 2),
                    "unit": "ΔE00",
                    "kind": MEASURED,
                    "meets": ok,
                }
            )
        one = (
            "ground colour" if c.colour == "ground" else f"closest colour (share ≥ {c.min_share:g})"
        )
        what = f"ΔE00 to {c.to} from the {one} of {c.where.describe()}"
    else:
        assert c.between is not None
        mat = ctx.ground if c.colour == "ground" else ctx.any_colour(c.min_share)
        for p, q in _pairs(ctx, idx, *c.between):
            x = mat[p, q]
            ok = None if math.isnan(x) else c.meets(float(x))
            meets.append(ok)
            values.append(
                {
                    "label": f"{ctx.pieces[p].label} ↔ {ctx.pieces[q].label}",
                    "items": [ctx.pieces[p].item_id, ctx.pieces[q].item_id],
                    "value": None if math.isnan(x) else _r(x, 2),
                    "unit": "ΔE00",
                    "kind": MEASURED,
                    "meets": ok,
                }
            )
        a, b = c.between
        what = f"ΔE00 between {which}: {a.describe()} ↔ {b.describe()}"
    status = _decide(meets, c.require)
    tail = "no pieces to compare" if not meets else f"{c.require} {c.bound_text('ΔE00')}"
    return CheckResult("colour_distance", status, f"{what} ({tail})", values)


def check_metric(ctx: Context, c: MetricDifference, idx: Sequence[int]) -> CheckResult:
    label, unit = METRICS[c.metric]
    values: list[dict[str, Any]] = []
    meets: list[bool | None] = []
    for p, q in _pairs(ctx, idx, *c.between):
        x, y = ctx.pieces[p].metrics.get(c.metric), ctx.pieces[q].metrics.get(c.metric)
        diff = None if x is None or y is None else abs(x - y)
        ok = None if diff is None else c.meets(diff)
        meets.append(ok)
        values.append(
            {
                "label": f"{ctx.pieces[p].label} ↔ {ctx.pieces[q].label}",
                "items": [ctx.pieces[p].item_id, ctx.pieces[q].item_id],
                "value": None if diff is None else _r(diff, 3),
                "unit": unit,
                "kind": MEASURED,
                "meets": ok,
                "operands": [None if x is None else _r(x, 3), None if y is None else _r(y, 3)],
            }
        )
    a, b = c.between
    tail = "no pieces to compare" if not meets else f"{c.require} {c.bound_text(unit)}"
    return CheckResult(
        "metric_difference",
        _decide(meets, c.require),
        f"|Δ {label}|: {a.describe()} ↔ {b.describe()} ({tail})",
        values,
    )


def check_combination(ctx: Context, c: Combination, idx: Sequence[int]) -> CheckResult:
    values: list[dict[str, Any]] = []
    ok = True
    for f in c.require:
        m = ctx.matches(f)
        hit = [i for i in idx if m[i]]
        values.append(
            {
                "label": f"needs {f.describe()}",
                "items": _ids(ctx, hit),
                "value": len(hit),
                "unit": "pieces",
                "kind": RECORDED,
                "meets": bool(hit),
            }
        )
        ok = ok and bool(hit)
    for a, b in c.forbid:
        clash = _pairs(ctx, idx, a, b)
        if clash:
            values.append(
                {
                    "label": f"{a.describe()} with {b.describe()}",
                    "items": _ids(ctx, [clash[0][0], clash[0][1]]),
                    "value": len(clash),
                    "unit": "pairs",
                    "kind": RECORDED,
                    "meets": False,
                }
            )
            ok = False
    needs = ", ".join(f.describe() for f in c.require)
    summary = (f"needs {needs}" if needs else "") + (
        f"{'; ' if needs else ''}{len(c.forbid)} forbidden pairing(s)" if c.forbid else ""
    )
    return CheckResult("combination", "pass" if ok else "fail", summary, values)


def _complete(ctx: Context, idx: Sequence[int]) -> Status:
    roles = [ctx.pieces[i].role for i in idx if ctx.pieces[i].type == "garment"]
    if "one-piece" in roles or ("bottom" in roles and ({"top", "knit"} & set(roles))):
        return "pass"
    # A garment whose category names no role might be the missing top or bottom.
    return "n/a" if None in roles else "fail"


def check_complete(ctx: Context, idx: Sequence[int]) -> CheckResult:
    garments = [i for i in idx if ctx.pieces[i].type == "garment"]
    status = _complete(ctx, idx)
    return CheckResult(
        "complete_outfit",
        status,
        "a dress or jumpsuit, or a top and a bottom (a jacket or coat is not a top)"
        + (" · a garment's category names no role" if status == "n/a" else ""),
        [
            {
                "label": f"{ctx.pieces[i].label}: {ctx.pieces[i].role or 'no role recorded'}",
                "items": [ctx.pieces[i].item_id],
                "value": None,
                "unit": "role",
                "kind": RECORDED,
                "meets": None if status == "n/a" else status == "pass",
            }
            for i in garments
        ],
    )


def fast_status(ctx: Context, check: Check, idx: Sequence[int]) -> Status:
    """The same decision as `run_check`, without building the trace (used while ranking)."""
    body = ctx.body(check)
    if isinstance(body, Count):
        m = ctx.matches(body.where)
        return "pass" if body.meets(sum(1 for i in idx if m[i])) else "fail"
    if isinstance(body, CompleteOutfit):
        return _complete(ctx, idx)
    if isinstance(body, Combination):
        for f in body.require:
            m = ctx.matches(f)
            if not any(m[i] for i in idx):
                return "fail"
        return "fail" if any(_pairs(ctx, idx, a, b) for a, b in body.forbid) else "pass"
    meets: list[bool | None] = []
    if isinstance(body, ColourDistance) and body.to is not None:
        d = ctx.to_target(body.to, body.colour, body.min_share)
        m = ctx.matches(body.where)
        for i in idx:
            if m[i]:
                meets.append(None if math.isnan(d[i]) else body.meets(float(d[i])))
    elif isinstance(body, ColourDistance):
        assert body.between is not None
        mat = ctx.ground if body.colour == "ground" else ctx.any_colour(body.min_share)
        for p, q in _pairs(ctx, idx, *body.between):
            x = mat[p, q]
            meets.append(None if math.isnan(x) else body.meets(float(x)))
    else:
        for p, q in _pairs(ctx, idx, *body.between):
            x, y = ctx.pieces[p].metrics.get(body.metric), ctx.pieces[q].metrics.get(body.metric)
            meets.append(None if x is None or y is None else body.meets(abs(x - y)))
    return _decide(meets, body.require)


def run_check(ctx: Context, check: Check, idx: Sequence[int]) -> CheckResult:
    body = ctx.body(check)
    if isinstance(body, Count):
        return check_count(ctx, body, idx)
    if isinstance(body, ColourDistance):
        return check_colour(ctx, body, idx)
    if isinstance(body, MetricDifference):
        return check_metric(ctx, body, idx)
    if isinstance(body, CompleteOutfit):
        return check_complete(ctx, idx)
    return check_combination(ctx, body, idx)


def rule_status(results: Sequence[CheckResult | Status]) -> Status:
    statuses = [r if isinstance(r, str) else r.status for r in results]
    for s in ("fail", "n/a", "unknown"):
        if s in statuses:
            return s
    return "pass"


# --- outfits --------------------------------------------------------------------------


@dataclass
class Evaluation:
    idx: tuple[int, ...]
    score: float
    valid: bool
    rejected_by: list[str]
    trace: list[dict[str, Any]]
    passed: list[str]


def _monotone_violation(ctx: Context, rule: Rule, idx: Sequence[int]) -> bool:
    """True if a check of `rule` already fails in a way more pieces cannot fix."""
    if rule.when is not None:
        return False  # more pieces can change whether the rule applies at all
    for check in rule.checks:
        body = ctx.body(check)
        if isinstance(body, Count) and body.min is None:
            m = ctx.matches(body.where)
            if body.max is not None and sum(1 for i in idx if m[i]) > body.max:
                return True
        if isinstance(body, Combination) and any(_pairs(ctx, idx, a, b) for a, b in body.forbid):
            return True
    return False


def _quick_reject(rs: RuleSet, ctx: Context, idx: Sequence[int]) -> str | None:
    """The first constraint without `unless` that rejects `idx`, checked cheaply."""
    for r in rs.constraints:
        if r.unless is None and _status(ctx, r, idx) in ("fail", "unknown"):
            return r.id
    return None


def applies(ctx: Context, rule: Rule, idx: Sequence[int]) -> bool:
    if rule.when is None:
        return True
    m = ctx.matches(rule.when.where)
    return rule.when.meets(sum(1 for i in idx if m[i]))


def _status(ctx: Context, rule: Rule, idx: Sequence[int]) -> Status:
    if not applies(ctx, rule, idx):
        return "n/a"
    return rule_status([fast_status(ctx, c, idx) for c in rule.checks])


def _applicable_weight(rs: RuleSet, ctx: Context, idx: Sequence[int]) -> float:
    return sum(r.weight or 0.0 for r in rs.preferences if applies(ctx, r, idx))


def _fast_score(rs: RuleSet, ctx: Context, idx: Sequence[int]) -> Evaluation:
    status = {r.id: _status(ctx, r, idx) for r in rs.rules}
    rejected = [
        r.id
        for r in rs.constraints
        if status[r.id] in ("fail", "unknown")
        and not (r.unless is not None and status[r.unless] == "pass")
    ]
    total = _applicable_weight(rs, ctx, idx)
    passed = [r.id for r in rs.preferences if status[r.id] == "pass"]
    score = sum(r.weight or 0.0 for r in rs.preferences if r.id in passed) / total if total else 0.0
    return Evaluation(tuple(idx), _r(score, 6), not rejected, rejected, [], passed)


def evaluate(rs: RuleSet, ctx: Context, idx: Sequence[int], detail: bool = True) -> Evaluation:
    if not detail:
        culprit = _quick_reject(rs, ctx, idx)
        if culprit is not None:
            return Evaluation(tuple(idx), 0.0, False, [culprit], [], [])
        return _fast_score(rs, ctx, idx)
    on = {r.id: applies(ctx, r, idx) for r in rs.rules}
    checks = {
        r.id: [run_check(ctx, c, idx) for c in r.checks] if on[r.id] else [] for r in rs.rules
    }
    status: dict[str, Status] = {
        rid: rule_status(res) if on[rid] else "n/a" for rid, res in checks.items()
    }
    total = _applicable_weight(rs, ctx, idx)
    rejected: list[str] = []
    trace: list[dict[str, Any]] = []
    score = 0.0
    passed: list[str] = []
    for r in rs.rules:
        s = status[r.id]
        contribution = 0.0
        excused_by = None
        if r.kind == "constraint":
            if s in ("fail", "unknown"):
                if r.unless is not None and status[r.unless] == "pass":
                    outcome, excused_by = "excused", r.unless
                else:
                    outcome = "rejected"
                    rejected.append(r.id)
            else:
                outcome = "passed" if s == "pass" else "does not apply"
        else:
            if s == "pass":
                contribution = (r.weight or 0.0) / total if total else 0.0
                score += contribution
                passed.append(r.id)
            outcome = {"pass": "passed", "fail": "failed", "n/a": "does not apply"}.get(
                s, "unknown"
            )
        if detail:
            trace.append(
                {
                    "rule": r.id,
                    "kind": r.kind,
                    "description": r.description,
                    "technical": r.technical,
                    "status": s,
                    "outcome": outcome,
                    "excused_by": excused_by,
                    "weight": r.weight,
                    "contribution": _r(contribution, 4),
                    "checks": [c.as_dict() for c in checks[r.id]],
                }
            )
    return Evaluation(tuple(idx), _r(score, 6), not rejected, rejected, trace, passed)


def _subtree(size: int, remaining: int, lo: int, hi: int) -> int:
    """Candidates of size lo…hi that contain a given partial of `size` pieces and only
    pieces from the `remaining` after it."""
    return sum(math.comb(remaining, j) for j in range(0, hi - size + 1) if size + j >= lo)


def recommend(rs: RuleSet, pieces: Sequence[Piece]) -> dict[str, Any]:
    pieces = sorted(pieces, key=lambda p: p.item_id)
    ctx = Context(pieces)
    lo, hi = rs.size.min, rs.size.max
    prunable = [r for r in rs.constraints if r.unless is None]
    stats: dict[str, Any] = {
        "pieces": ctx.n,
        "candidates": sum(math.comb(ctx.n, k) for k in range(lo, hi + 1)),
        "pruned": 0,
        "evaluated": 0,
        "rejected": 0,
        "valid": 0,
        "rejected_by": {r.id: 0 for r in rs.constraints},
    }
    valid: list[tuple[float, int, tuple[int, ...]]] = []

    def walk(start: int, partial: tuple[int, ...]) -> None:
        for i in range(start, ctx.n):
            p = (*partial, i)
            culprit = next((r for r in prunable if _monotone_violation(ctx, r, p)), None)
            if culprit is not None:
                skipped = _subtree(len(p), ctx.n - 1 - i, lo, hi)
                stats["pruned"] += skipped
                stats["rejected_by"][culprit.id] += skipped
                continue
            if len(p) >= lo:
                ev = evaluate(rs, ctx, p, detail=False)
                stats["evaluated"] += 1
                if ev.valid:
                    stats["valid"] += 1
                    valid.append((-ev.score, len(p), tuple(ctx.pieces[j].item_id for j in p)))
                else:
                    stats["rejected"] += 1
                    stats["rejected_by"][ev.rejected_by[0]] += 1
            if len(p) < hi:
                walk(i + 1, p)

    walk(0, ())
    valid.sort()
    index = {p.item_id: k for k, p in enumerate(ctx.pieces)}
    outfits = []
    for rank, (_, _, ids) in enumerate(valid[: rs.show], start=1):
        ev = evaluate(rs, ctx, [index[i] for i in ids])
        outfits.append(
            {
                "rank": rank,
                "item_ids": list(ids),
                "score": ev.score,
                "passed": ev.passed,
                "trace": ev.trace,
            }
        )
    return {"engine_version": ENGINE_VERSION, "stats": stats, "outfits": outfits}


def evaluate_set(rs: RuleSet, pieces: Sequence[Piece], item_ids: Sequence[int]) -> dict[str, Any]:
    """Evaluate one chosen set of pieces (a manual override) with the same rules."""
    pieces = sorted(pieces, key=lambda p: p.item_id)
    ctx = Context(pieces)
    index = {p.item_id: k for k, p in enumerate(ctx.pieces)}
    missing = [i for i in item_ids if i not in index]
    if missing:
        raise ValueError(
            "not in the outfit pool (needs a recorded type and measured colours and print): "
            + ", ".join(f"No. {i:03d}" for i in missing)
        )
    ev = evaluate(rs, ctx, sorted(index[i] for i in item_ids))
    return {
        "engine_version": ENGINE_VERSION,
        "item_ids": sorted(item_ids),
        "score": ev.score,
        "valid": ev.valid,
        "rejected_by": ev.rejected_by,
        "passed": ev.passed,
        "trace": ev.trace,
    }
