"""The rules YAML loader: the default set validates; mistakes are reported with lines."""

import pytest

from wardrobe_lab.styling import default_yaml
from wardrobe_lab.styling.rules import RulesInvalid, parse


def errors(text: str) -> list[tuple[int | None, str, str]]:
    with pytest.raises(RulesInvalid) as e:
        parse(text)
    return [(x.line, x.path, x.message) for x in e.value.errors]


def test_default_rules_validate() -> None:
    rs = parse(default_yaml())
    assert [r.id for r in rs.rules] == [
        "features-a-print",
        "one-statement-print",
        "one-of-each-accessory",
        "a-garment-to-build-on",
        "one-jacket",
        "one-pair-of-trousers",
        "one-pair-of-shorts",
        "no-shorts-with-sneakers",
        "tonal-print-pairing",
        "echo-the-ground",
        "oxblood-accent",
    ]
    assert (rs.size.min, rs.size.max, rs.show) == (2, 4, 12)
    assert sum(r.weight or 0 for r in rs.preferences) == pytest.approx(2.2)
    # Plain words where people read them; measurement terms only under Technical details.
    for r in rs.rules:
        assert "ΔE" not in r.description and " SD " not in f" {r.description} ", r.id


BASE = """version: 1
rules:
  - id: a
    kind: preference
    description: x
    weight: 1
    checks:
      - count: {where: {type: shoe}, min: 1}
"""


def test_yaml_syntax_error_has_a_line() -> None:
    [(line, path, _)] = errors("version: 1\nrules: [\n  - id: a\n")
    assert path == "(yaml)" and line is not None


def test_unknown_values_point_at_their_line() -> None:
    errs = errors(BASE.replace("type: shoe", "type: sandal"))
    assert errs[0][0] == 8 and "rules[0].checks[0].count.where.type" in errs[0][1]
    errs = errors(BASE.replace("count: {where: {type: shoe}, min: 1}", "count: {where: {}}"))
    assert errs[0][0] == 8 and "give min, max or both" in errs[0][2]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        (("    weight: 1\n", ""), "a preference needs a weight"),
        (("kind: preference", "kind: constraint"), "a constraint has no weight"),
        (("count:", "colour:"), "Extra inputs"),
        (("min: 1}", "min: 3, max: 1}"), "min is above max"),
        (("id: a", "id: Bad Id"), "String should match pattern"),
    ],
)
def test_rule_mistakes(change: tuple[str, str], message: str) -> None:
    text = BASE.replace(*change)
    assert any(message in m for _, _, m in errors(text)), errors(text)


def test_references_and_check_shapes() -> None:
    dup = BASE + BASE.split("rules:\n")[1]
    assert any("unique" in m for _, _, m in errors(dup))
    bad_unless = BASE.replace("kind: preference", "kind: constraint").replace(
        "weight: 1", "unless: nowhere"
    )
    assert any("unless names no rule" in m for _, _, m in errors(bad_unless))
    metric = BASE.replace(
        "count: {where: {type: shoe}, min: 1}",
        "metric_difference: {metric: sparkle, between: [{}, {}], min: 1}",
    )
    assert any("unknown metric" in m for _, _, m in errors(metric))
    colour = BASE.replace(
        "count: {where: {type: shoe}, min: 1}", "colour_distance: {to: red, max: 1}"
    )
    assert any("#6B1E24" in m for _, _, m in errors(colour))
    both = BASE.replace(
        "count: {where: {type: shoe}, min: 1}",
        "colour_distance: {to: '#000000', between: [{}, {}], max: 1}",
    )
    assert any("either between" in m for _, _, m in errors(both))
    assert any("expected a mapping" in m for _, _, m in errors("- just a list"))
    assert any("version" in p for _, p, _ in errors(BASE.replace("version: 1", "version: 2")))
