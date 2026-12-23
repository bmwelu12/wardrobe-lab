"""The guided Discover step: colour palette, base and accent colours, animal prints, shorts."""

import io
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tests.fixtures import scenes as S
from tests.test_masks_api import upload_scene
from wardrobe_lab.analysis.colour_space import srgb_to_lab
from wardrobe_lab.api.guide import colour_sections, inscribed_square, is_shorts
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app
from wardrobe_lab.services.similarity import Specimen


def lab_of(hx: str) -> tuple[float, float, float]:
    rgb = tuple(int(hx[i : i + 2], 16) for i in (1, 3, 5))
    v = srgb_to_lab(np.array([[rgb]], np.uint8))[0, 0]
    return (float(v[0]), float(v[1]), float(v[2]))


def spec(item_id: int, colours: list[tuple[str, float]]) -> Specimen:
    return Specimen(
        item_id=item_id,
        colour_result=item_id,
        print_result=item_id,
        texture_result=item_id,
        palette=[(lab_of(h), s) for h, s in colours],
        texture={},
        hexes=tuple(h for h, _ in colours),
    )


TAN, BLACK, RED, IVORY = "#C49A6E", "#171210", "#8E1B22", "#F0ECE4"


def test_every_piece_weighs_the_same_and_base_is_the_largest_colour() -> None:
    # Shares of piece 1 add up to 0.5 (as if half its pixels were measured): normalised away.
    specs = [
        spec(1, [(TAN, 0.45), (BLACK, 0.05)]),
        spec(2, [(BLACK, 0.8), (IVORY, 0.2)]),
        spec(3, [(RED, 1.0)]),
    ]
    palette, roles, tech = colour_sections(specs, {}, 3)
    assert palette.available and palette.n == 3 and tech.k >= 2
    assert sum(c.share for c in palette.colours) == pytest.approx(1)
    hexes = {h for s in specs for h in s.hexes}
    assert all(c.hex in hexes for c in palette.colours)  # extracted colours, not averages
    assert roles.base_share == pytest.approx((0.9 + 0.8 + 1.0) / 3)
    assert roles.accent_share == pytest.approx((0.1 + 0.2) / 3)
    # Swatches are colours that play that role in some piece; shares add up to the role's.
    assert {c.hex for c in roles.base} <= {TAN, BLACK, RED}
    assert {c.hex for c in roles.accent} <= {BLACK, IVORY}
    assert sum(c.share for c in roles.base) == pytest.approx(roles.base_share)
    assert sum(c.share for c in roles.accent) == pytest.approx(roles.accent_share)
    piece1 = roles.pieces[0].colours
    assert [(c.hex, c.role, round(c.share, 2)) for c in piece1] == [
        (TAN, "base", 0.9),
        (BLACK, "accent", 0.1),
    ]

    # The owner corrects piece 2: ivory is a base colour too.
    _, fixed, _ = colour_sections(specs, {2: {IVORY: "base", "#000000": "accent"}}, 3)
    assert fixed.base_share == pytest.approx((0.9 + 1.0 + 1.0) / 3)
    assert fixed.corrections == 1 and fixed.stale_corrections == 1
    assert fixed.pieces[1].colours[1].corrected

    few, few_roles, _ = colour_sections(specs[:2], {}, 3)
    assert not few.available and few.colours == [] and few_roles.base == []
    assert few.reason == "needs at least 3 measured pieces; 2 so far"


def test_the_print_crop_lies_inside_the_cut_out() -> None:
    mask = np.zeros((200, 300), np.uint8)
    mask[40:160, 50:250] = 1
    x, y, side = inscribed_square(mask)  # type: ignore[misc]
    assert mask[y : y + side, x : x + side].all() and side >= 60
    assert inscribed_square(np.zeros((50, 50), np.uint8)) is None


def test_shorts_are_read_from_the_category() -> None:
    assert is_shorts("shorts") and is_shorts("Denim shorts") and is_shorts("bermuda-shorts")
    assert not is_shorts("short coat") and not is_shorts(None) and not is_shorts("skirt")


@pytest.fixture(scope="module")
def lab(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, list[int]]]:
    settings = Settings(data_dir=Path(tmp_path_factory.mktemp("guide")) / "data")
    with TestClient(create_app(settings)) as client:
        ids = [upload_scene(client, sc, f"{i}.png")["id"] for i, sc in enumerate(S.scenes())]
        yield client, ids


def test_colour_shows_before_any_record_and_prints_wait(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    d = client.get("/api/guide/discover").json()
    assert d["needs_details"] == ids and d["measured"] == len(ids)
    assert d["palette"]["available"] and d["roles"]["available"]
    assert d["prints"] == {
        "kind": "recorded",
        "available": False,
        "reason": "needs at least 3 printed pieces; 0 so far",
        "n": 0,
        "families": [],
    }
    assert d["shorts"]["available"] is False


def test_prints_and_shorts_count_each_piece_once(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    fams = ["leopard", "leopard", "fawn", "zebra", "none"]
    cats = ["coat", "shorts", "denim shorts", "scarf", "knitwear"]
    for i, fam, cat in zip(ids, fams, cats, strict=True):
        res = client.patch(f"/api/items/{i}", json={"print_family": fam, "category": cat})
        assert res.status_code == 200, res.text
    d = client.get("/api/guide/discover").json()
    p = d["prints"]
    assert p["available"] and p["n"] == 4
    assert [(r["family"], r["count"], r["share"]) for r in p["families"]] == [
        ("leopard", 2, 0.5),
        ("fawn", 1, 0.25),
        ("zebra", 1, 0.25),
    ]
    sh = d["shorts"]
    assert sh["available"] and sh["n"] == 2 and sh["measured"] == 2
    assert [p["item_id"] for p in sh["pieces"]] == ids[1:3]
    assert all(p["colours"] for p in sh["pieces"])
    assert sh["colours"] == [] and sh["colours_reason"].startswith("needs at least 3")
    assert sorted((r["family"], r["count"]) for r in sh["families"]) == [
        ("fawn", 1),
        ("leopard", 1),
    ]

    piece = next(x for x in d["pieces"] if x["id"] == ids[0])
    img = client.get(piece["swatch"])
    assert img.status_code == 200 and img.headers["content-type"] == "image/jpeg"
    assert Image.open(io.BytesIO(img.content)).size == (320, 320)


def test_a_colour_role_can_be_corrected_and_reset(lab: tuple[TestClient, list[int]]) -> None:
    client, _ids = lab
    d = client.get("/api/guide/discover").json()
    piece = next(p for p in d["roles"]["pieces"] if len(p["colours"]) > 1)
    accent = next(c for c in piece["colours"] if c["role"] == "accent")
    url = f"/api/guide/colour-roles/{piece['item_id']}"
    assert client.put(url, json={"hex": accent["hex"], "role": "base"}).status_code == 204
    after = client.get("/api/guide/discover").json()["roles"]
    again = next(p for p in after["pieces"] if p["item_id"] == piece["item_id"])
    fixed = next(c for c in again["colours"] if c["hex"] == accent["hex"])
    assert fixed["role"] == "base" and fixed["corrected"] and after["corrections"] == 1
    assert after["base_share"] == pytest.approx(
        d["roles"]["base_share"] + accent["share"] / d["roles"]["n"]
    )
    assert client.put(url, json={"hex": "#010203", "role": "base"}).status_code == 422
    assert client.put(url, json={"hex": accent["hex"], "role": None}).status_code == 204
    reset = client.get("/api/guide/discover").json()["roles"]
    assert reset["corrections"] == 0 and reset["base_share"] == pytest.approx(
        d["roles"]["base_share"]
    )


def test_colours_are_named_with_the_nearest_css_colour_in_words() -> None:
    from wardrobe_lab.api.guide import ColourSwatch, colour_name

    assert colour_name("#4C382B") == "Saddle brown"
    assert colour_name("#141414") == "Black"
    assert colour_name("#556B2F") == "Dark olive green"  # exactly the CSS colour
    assert ColourSwatch(hex="#C49A6C", share=1.0, items=[1]).name == "Tan"
