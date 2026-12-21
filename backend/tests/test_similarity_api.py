"""Similarity through the API: snapshots, neighbours, compare, thresholds."""

from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from tests.fixtures import scenes as S
from tests.test_masks_api import upload_scene
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app


def cropped(scene: S.Scene, bottom: int = 860, side: int = 12) -> S.Scene:
    """The same photograph cropped slightly, cutting into the item: the frame ends at
    `bottom`, above the coat's hem (row 900), and loses `side` px left and right."""
    w = scene.pixels.shape[1]
    pix = scene.pixels[:bottom, side : w - side]
    truth = scene.truth[:bottom, side : w - side]
    return S.Scene(scene.name + " (cropped)", np.ascontiguousarray(pix), truth)


@pytest.fixture(scope="module")
def lab(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, dict[str, int]]]:
    settings = Settings(data_dir=Path(tmp_path_factory.mktemp("sim")) / "data")
    with TestClient(create_app(settings)) as client:
        ids: dict[str, int] = {}
        for i, scene in enumerate(S.scenes()):
            ids[scene.name] = upload_scene(client, scene, f"{i}.png")["id"]
        ids["crop"] = upload_scene(client, cropped(S.scenes()[0]), "crop.png")["id"]
        yield client, ids


def test_too_few_specimens_is_not_ready(client: TestClient) -> None:
    upload_scene(client, S.scenes()[0])
    res = client.get("/api/similarity").json()
    assert res["ready"] is False and res["n"] == 1 and res["min_n"] == 3
    assert res["items"] == [] and res["weights"] == {"palette": 0.6, "texture": 0.4}
    assert client.get("/api/items/1/neighbours").status_code == 409


def test_matrix_and_snapshot_reuse(lab: tuple[TestClient, dict[str, int]]) -> None:
    client, ids = lab
    res = client.get("/api/similarity").json()
    assert res["ready"] and res["kind"] == "measured" and res["n"] == len(ids)
    sim = np.array(res["similarity"])
    assert np.allclose(np.diag(sim), 1) and np.allclose(sim, sim.T)
    assert sorted(res["order"]) == list(range(len(ids)))
    assert len(res["map"]["x"]) == len(ids) and 0 < res["map"]["explained"][0] <= 1
    assert [f["key"] for f in res["features"]][:2] == ["edge_density", "motif_density"]
    assert res["items"][0]["cutout"].endswith("/files/cutout")
    assert res["items"][0]["palette"][0]["hex"].startswith("#")
    # Same inputs, same snapshot; new weights, new snapshot.
    again = client.get("/api/similarity").json()
    assert again["snapshot_id"] == res["snapshot_id"]
    other = client.get("/api/similarity?palette=1&texture=1").json()
    assert other["snapshot_id"] != res["snapshot_id"] and other["weights"]["texture"] == 1


def test_cropped_copy_is_the_nearest_neighbour(lab: tuple[TestClient, dict[str, int]]) -> None:
    client, ids = lab
    coat = ids["leopard coat"]
    for weights in ("", "?palette=1&texture=0", "?palette=0&texture=1"):
        res = client.get(f"/api/items/{coat}/neighbours{weights}").json()
        assert res["neighbours"][0]["item"]["item_id"] == ids["crop"], weights
    res = client.get(f"/api/items/{coat}/neighbours").json()
    assert [n["rank"] for n in res["neighbours"]] == [1, 2, 3, 4, 5]
    sims = [n["similarity"] for n in res["neighbours"]]
    assert sims == sorted(sims, reverse=True)
    # The cropped copy beats every other specimen for its original too.
    back = client.get(f"/api/items/{ids['crop']}/neighbours?k=1").json()
    assert back["neighbours"][0]["item"]["item_id"] == coat


def test_threshold_flags(lab: tuple[TestClient, dict[str, int]]) -> None:
    client, ids = lab
    auto = client.get("/api/similarity").json()
    assert auto["threshold"]["rule"] == "auto"
    t = auto["threshold"]
    assert t["fence"] == pytest.approx(t["q3"] + 1.5 * t["iqr"])
    # Six specimens: the fence is above 1, so the 95th percentile is the threshold.
    assert t["fence"] >= 1 and t["auto_rule"] == "p95" and t["auto"] == t["p95"] < 1
    assert "95th percentile" in t["auto_rule_text"]
    # ...and the near-duplicate the fixture contains, the cropped copy, is flagged.
    pairs = {(p["a"], p["b"]) for p in auto["near_duplicates"]}
    coat, crop = sorted((ids["leopard coat"], ids["crop"]))
    assert (coat, crop) in pairs
    n = len(ids)
    assert (
        len(client.get("/api/similarity?threshold=0").json()["near_duplicates"]) == n * (n - 1) // 2
    )
    assert client.get("/api/similarity?threshold=1").json()["near_duplicates"] == []
    owner = client.get("/api/similarity?threshold=0.8").json()
    assert owner["threshold"]["rule"] == "owner" and owner["threshold"]["value"] == 0.8
    assert all(p["similarity"] >= 0.8 for p in owner["near_duplicates"])
    assert owner["snapshot_id"] == auto["snapshot_id"]  # thresholds do not re-compute


def test_compare(lab: tuple[TestClient, dict[str, int]]) -> None:
    client, ids = lab
    a, b = ids["leopard coat"], ids["leopard coat on grey"]
    res = client.get(f"/api/similarity/compare?a={a}&b={b}").json()
    assert res["a"]["item_id"] == a and res["b"]["item_id"] == b
    assert sum(f["mass"] for f in res["flows"]) == pytest.approx(1, abs=1e-3)
    assert res["shared"] and all(s["delta_e00"] <= res["shared_delta_e00"] for s in res["shared"])
    assert len(res["texture"]) == 8
    expected = 1 - (0.6 * res["palette_norm"] + 0.4 * res["texture_norm"])
    assert res["similarity"] == pytest.approx(expected, abs=1e-3)
    plain = client.get(f"/api/similarity/compare?a={a}&b={ids['black scarf, no shadow']}").json()
    assert plain["similarity"] < res["similarity"]
    assert plain["palette_distance"] > res["palette_distance"]
    assert client.get(f"/api/similarity/compare?a={a}&b={a}").status_code == 422
    assert client.get(f"/api/similarity/compare?a={a}&b=999").status_code == 404


def test_bad_weights(lab: tuple[TestClient, dict[str, int]]) -> None:
    client, _ = lab
    assert client.get("/api/similarity?palette=0&texture=0").status_code == 422
    assert client.get("/api/similarity?palette=-1").status_code == 422
