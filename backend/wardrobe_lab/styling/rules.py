"""Styling rule types and the YAML loader (REQUIREMENTS R7.1, ARCHITECTURE "Styling rules").

A rule set is a readable YAML file. It can only pick and parameterise the fixed, tested
check types below; it cannot run code. Validation errors carry the YAML line they
refer to, so the rules editor can point at them.

Check types:

- ``count``: how many pieces match a filter (``min`` and/or ``max``).
- ``colour_distance``: CIEDE2000 between the colours of two pieces (``between``) or
  between pieces and a fixed colour (``to``). ``colour: ground`` uses each piece's
  largest colour cluster; ``colour: any`` uses its closest colour with at least
  ``min_share`` of the piece.
- ``metric_difference``: the absolute difference of a measured metric between two
  pieces (the Print Intensity Index or one of the texture scalars).
- ``combination``: filters that must each be matched (``require``) and pairs of
  filters that must not appear together (``forbid``).
- ``complete_outfit``: a dress or jumpsuit, or a top and a bottom (a jacket or coat is
  never the top). From recorded categories (``styling.garments``); it does not apply when
  a garment's category names no role.

A rule may have ``when``: a count that must hold for the rule to apply at all. A
preference whose ``when`` does not hold neither adds to an outfit's score nor counts
against it.

Pair checks pass when ``any`` pair meets the bound (default) or ``all`` pairs do; with no
pair to compare they do not apply.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from wardrobe_lab.styling.garments import Role
from wardrobe_lab.vocab import ItemType, PrintFamily

SCHEMA_VERSION = 1
METRICS: dict[str, tuple[str, str]] = {
    "print_intensity": ("Print Intensity Index", "SD"),
    "edge_density": ("Edge density", "edge px ÷ item px"),
    "motif_density": ("Motif density", "motifs per 10,000 px"),
    "print_scale": ("Print scale", "ln(1 + motif diameter px)"),
    "contrast_rms": ("RMS contrast", "sd(L*) ÷ 100"),
    "entropy_bits": ("L* entropy", "bits"),
    "glcm_contrast": ("GLCM contrast", "levels²"),
    "glcm_homogeneity": ("GLCM homogeneity", ""),
    "high_freq_rms": ("High-frequency energy", "RMS L*"),
    "high_freq_share": ("High-frequency share", "share"),
}
HEX = re.compile(r"^#[0-9a-fA-F]{6}$")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _listify(v: Any) -> Any:
    if v is None or isinstance(v, list):
        return v
    return [v]


class Filter(_Strict):
    """Which pieces a check looks at. Every field given must match; values in a list are
    alternatives. An empty filter matches every piece. All fields are recorded values."""

    print: bool | None = None
    type: list[ItemType] | None = None
    category: list[str] | None = None
    # Whole words of the category: "shorts" matches "shorts" and "denim shorts".
    category_word: list[str] | None = None
    # Where a garment sits on the body, from its category (styling.garments).
    garment: list[Role] | None = None
    print_family: list[PrintFamily] | None = None

    _lists = field_validator(
        "type", "category", "category_word", "garment", "print_family", mode="before"
    )(_listify)

    @field_validator("category", "category_word")
    @classmethod
    def _lower(cls, v: list[str] | None) -> list[str] | None:
        return None if v is None else [c.strip().lower() for c in v]

    def describe(self) -> str:
        parts = []
        if self.print is not None:
            parts.append("print" if self.print else "not print")
        if self.type:
            parts.append(" or ".join(t.value for t in self.type))
        if self.category:
            parts.append(" or ".join(self.category))
        if self.category_word:
            parts.append(" or ".join(f"any {w}" for w in self.category_word))
        if self.garment:
            parts.append(" or ".join(self.garment))
        if self.print_family:
            parts.append(" or ".join(f.value for f in self.print_family))
        return ", ".join(parts) or "any piece"


class _Bounded(_Strict):
    min: float | None = None
    max: float | None = None

    @model_validator(mode="after")
    def _bounds(self) -> _Bounded:
        if self.min is None and self.max is None:
            raise ValueError("give min, max or both")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min is above max")
        return self

    def meets(self, x: float) -> bool:
        return (self.min is None or x >= self.min) and (self.max is None or x <= self.max)

    def bound_text(self, unit: str = "") -> str:
        u = f" {unit}" if unit else ""
        if self.min is not None and self.max is not None:
            return f"{self.min:g}–{self.max:g}{u}"
        if self.max is not None:
            return f"≤ {self.max:g}{u}"
        return f"≥ {self.min:g}{u}"


class Count(_Bounded):
    where: Filter = Field(default_factory=Filter)


class ColourDistance(_Bounded):
    between: tuple[Filter, Filter] | None = None
    to: str | None = None
    where: Filter = Field(default_factory=Filter)
    colour: Literal["ground", "any"] = "ground"
    min_share: float = Field(0.1, gt=0, le=1)
    require: Literal["any", "all"] = "any"

    @field_validator("to")
    @classmethod
    def _hex(cls, v: str | None) -> str | None:
        if v is not None and not HEX.match(v):
            raise ValueError("to must be a colour like #000000")
        return None if v is None else v.upper()

    @model_validator(mode="after")
    def _one_target(self) -> ColourDistance:
        if (self.between is None) == (self.to is None):
            raise ValueError("give either between (two filters) or to (a colour)")
        return self


class MetricDifference(_Bounded):
    metric: str
    between: tuple[Filter, Filter]
    require: Literal["any", "all"] = "any"

    @field_validator("metric")
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in METRICS:
            raise ValueError(f"unknown metric {v!r}; use one of {', '.join(METRICS)}")
        return v


class Combination(_Strict):
    require: list[Filter] = Field(default_factory=list)
    forbid: list[tuple[Filter, Filter]] = Field(default_factory=list)

    @model_validator(mode="after")
    def _something(self) -> Combination:
        if not self.require and not self.forbid:
            raise ValueError("give require, forbid or both")
        return self


class CompleteOutfit(_Strict):
    """A dress or jumpsuit, or a top and a bottom. No parameters."""


class Check(_Strict):
    """Exactly one check type."""

    count: Count | None = None
    colour_distance: ColourDistance | None = None
    metric_difference: MetricDifference | None = None
    combination: Combination | None = None
    complete_outfit: CompleteOutfit | None = None

    @model_validator(mode="after")
    def _exactly_one(self) -> Check:
        given = [k for k in type(self).model_fields if getattr(self, k) is not None]
        if len(given) != 1:
            raise ValueError(
                "each check is exactly one of count, colour_distance, metric_difference, "
                "combination, complete_outfit"
            )
        return self

    @property
    def type(self) -> str:
        return next(k for k in type(self).model_fields if getattr(self, k) is not None)

    @property
    def body(self) -> Count | ColourDistance | MetricDifference | Combination | CompleteOutfit:
        b = getattr(self, self.type)
        assert b is not None
        return b  # type: ignore[no-any-return]


class Rule(_Strict):
    id: str = Field(pattern=r"^[a-z0-9][a-z0-9-]*$", max_length=60)
    kind: Literal["constraint", "preference"]
    description: str = Field(min_length=1, max_length=300)
    # The exact thresholds in measurement terms, shown only under Technical details; the
    # description says the same in plain words.
    technical: str | None = Field(None, max_length=300)
    checks: list[Check] = Field(min_length=1)
    weight: float | None = Field(None, gt=0, le=10)
    unless: str | None = None
    when: Count | None = None  # the rule applies only to outfits where this count holds

    @model_validator(mode="after")
    def _kind_fields(self) -> Rule:
        if self.kind == "preference":
            if self.weight is None:
                raise ValueError("a preference needs a weight above 0")
            if self.unless is not None:
                raise ValueError("only a constraint can have unless")
        elif self.weight is not None:
            raise ValueError("a constraint has no weight: it filters, it does not score")
        return self


class Size(_Strict):
    min: int = Field(2, ge=2, le=4)
    max: int = Field(4, ge=2, le=4)

    @model_validator(mode="after")
    def _order(self) -> Size:
        if self.min > self.max:
            raise ValueError("min is above max")
        return self


class RuleSet(_Strict):
    version: Literal[1]
    size: Size = Field(default_factory=Size)
    show: int = Field(12, ge=1, le=50)
    rules: list[Rule] = Field(min_length=1)

    @model_validator(mode="after")
    def _references(self) -> RuleSet:
        ids = [r.id for r in self.rules]
        dupes = sorted({i for i in ids if ids.count(i) > 1})
        if dupes:
            raise ValueError(f"rule ids must be unique: {', '.join(dupes)}")
        kinds = {r.id: r.kind for r in self.rules}
        for r in self.rules:
            if r.unless is None:
                continue
            if r.unless not in kinds:
                raise ValueError(f"{r.id}: unless names no rule {r.unless!r}")
            if kinds[r.unless] != "preference":
                raise ValueError(f"{r.id}: unless must name a preference")
        return self

    @property
    def preferences(self) -> list[Rule]:
        return [r for r in self.rules if r.kind == "preference"]

    @property
    def constraints(self) -> list[Rule]:
        return [r for r in self.rules if r.kind == "constraint"]


# --- loading --------------------------------------------------------------------------


class RuleError(BaseModel):
    line: int | None
    path: str
    message: str


class RulesInvalid(ValueError):
    def __init__(self, errors: list[RuleError]):
        super().__init__("; ".join(f"{e.path}: {e.message}" for e in errors))
        self.errors = errors


def _locate(node: yaml.Node | None, path: Sequence[int | str]) -> int | None:
    """The 1-based line of the YAML node at `path`, or of the deepest node found."""
    if node is None:
        return None
    line = node.start_mark.line + 1
    for key in path:
        child: yaml.Node | None = None
        if isinstance(node, yaml.MappingNode):
            for k, v in node.value:
                if isinstance(k, yaml.ScalarNode) and k.value == str(key):
                    child = v
                    line = k.start_mark.line + 1
                    break
        elif (
            isinstance(node, yaml.SequenceNode)
            and isinstance(key, int)
            and 0 <= key < len(node.value)
        ):
            child = node.value[key]
            line = child.start_mark.line + 1
        if child is None:
            break
        node = child
    return line


def _path(loc: Sequence[int | str]) -> str:
    out = ""
    for p in loc:
        out += f"[{p}]" if isinstance(p, int) else (f".{p}" if out else str(p))
    return out or "(top)"


def parse(text: str) -> RuleSet:
    """Parse and validate a rule set. Raises RulesInvalid with located errors."""
    try:
        node = yaml.compose(text, Loader=yaml.SafeLoader)
        raw = yaml.safe_load(text)
    except yaml.YAMLError as e:
        mark = getattr(e, "problem_mark", None)
        problem = getattr(e, "problem", None) or str(e)
        raise RulesInvalid(
            [RuleError(line=mark.line + 1 if mark else None, path="(yaml)", message=problem)]
        ) from None
    if not isinstance(raw, dict):
        raise RulesInvalid([RuleError(line=1, path="(top)", message="expected a mapping")])
    try:
        return RuleSet.model_validate(raw)
    except ValidationError as e:
        errors = []
        for err in e.errors():
            # Union/tuple internals add numeric or type segments; keep the readable path.
            loc = [p for p in err["loc"] if not (isinstance(p, str) and "[" in p)]
            msg = str(err["msg"]).removeprefix("Value error, ")
            errors.append(RuleError(line=_locate(node, loc), path=_path(loc), message=msg))
        raise RulesInvalid(errors) from None
