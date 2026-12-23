"""The guided Discover step reads the same numbers as Experiment 001's findings."""

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tests.fixtures import scenes as S
from tests.test_masks_api import upload_scene
from wardrobe_lab.analysis.colour_space import srgb_to_lab
from wardrobe_lab.api.guide import recurring_groups
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app


def lab_of(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    v = srgb_to_lab(np.array([[rgb]], np.uint8))[0, 0]
    return (float(v[0]), float(v[1]), float(v[2]))


def test_recurring_groups_link_grounds_within_the_distance() -> None:
    tan, tan2, tan3 = lab_of((196, 154, 108)), lab_of((196, 153, 108)), lab_of((198, 156, 112))
    black, grey = lab_of((20, 18, 16)), lab_of((128, 128, 128))
    grounds = [(1, tan), (2, black), (3, tan2), (4, grey), (5, tan3), (6, lab_of((22, 19, 17)))]
    assert recurring_groups(grounds, 5.0) == [[1, 3, 5], [2, 6]]
    assert recurring_groups([(1, tan), (2, grey)], 5.0) == []
    assert recurring_groups([], 5.0) == []


@pytest.fixture(scope="module")
def lab(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, list[int]]]:
    settings = Settings(data_dir=Path(tmp_path_factory.mktemp("guide")) / "data")
    with TestClient(create_app(settings)) as client:
        ids = [upload_scene(client, sc, f"{i}.png")["id"] for i, sc in enumerate(S.scenes())]
        yield client, ids


def test_before_any_record_only_measured_highlights_show(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    d = client.get("/api/guide/discover").json()
    h = {x["key"]: x for x in d["highlights"]}
    assert d["needs_details"] == ids and d["pieces_total"] == len(ids)
    assert h["common_print"]["available"] is False
    assert "recorded print family" in h["common_print"]["reason"]
    assert h["common_print"]["families"] == [] and h["common_print"]["value"] is None


def test_highlights_match_the_findings(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    fams = ["leopard", "leopard", "leopard", "zebra", "none"]
    for i, fam in zip(ids, fams, strict=True):
        res = client.patch(f"/api/items/{i}", json={"print_family": fam, "type": "garment"})
        assert res.status_code == 200, res.text
    d = client.get("/api/guide/discover").json()
    f = {x["key"]: x for x in client.get("/api/experiments/e001/findings").json()["findings"]}
    h = {x["key"]: x for x in d["highlights"]}
    assert d["needs_details"] == [] and d["partner_pieces"] == 1 and d["print_pieces"] == 4
    assert d["measured"] == f["distinctiveness"]["n"] == 4

    cp = h["common_print"]
    assert cp["available"] and cp["kind"] == "recorded"
    assert [(x["family"], x["count"]) for x in cp["families"]] == [("leopard", 3), ("zebra", 1)]
    assert cp["value"] == 0.75 and cp["items"] == ids[:3]

    pal = h["palette"]
    rows = f["collection_palette"]["chart"]["rows"]
    assert [(c["hex"], c["share"]) for c in pal["colours"]] == [
        (r["hex"], r["value"]) for r in rows
    ]

    dist = h["distinctive"]
    order = f["distinctiveness"]["chart"]["rows"]
    assert dist["items"][0] == order[0]["item_id"]
    assert dist["value"] == pytest.approx(order[0]["value"], abs=1e-4)

    pair = h["similar_pair"]
    least = min(r["value"] for r in order)  # 1 − the closest pair's similarity
    assert pair["value"] == pytest.approx(1 - least, abs=1e-4)
    assert {r["item_id"] for r in order if r["value"] == least} <= set(pair["items"]) | {
        r["item_id"] for r in order if abs(r["value"] - least) < 1e-9
    }
    assert pair["flagged"] == (pair["value"] >= pair["reference"])

    rec = h["recurring_colour"]
    if rec["available"]:
        assert rec["reference"] == 5.0 and len(rec["items"]) >= 2
        assert set(rec["items"]) <= set(f["ground_spread"]["items"])
    else:
        assert "share a ground colour" in rec["reason"]


def test_a_piece_measured_on_a_print_section_is_named(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    ops = [{"op": "area", "x": 300, "y": 400, "width": 120, "height": 120}]
    m = client.post(f"/api/items/{ids[0]}/masks/edit", json={"ops": ops}).json()
    assert client.put(f"/api/items/{ids[0]}/masks/{m['version']}/confirmation").status_code == 200
    pieces = {p["id"]: p for p in client.get("/api/guide/discover").json()["pieces"]}
    assert pieces[ids[0]]["section"] is True
    assert not any(pieces[i]["section"] for i in ids[1:])
