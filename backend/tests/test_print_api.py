"""Print results through the pipeline and API: dependency on colour, collection index."""

import io

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tests.fixtures import scenes as S
from tests.test_masks_api import upload_scene
from wardrobe_lab.services.collection import Row, index


def get_print(client: TestClient, item_id: int) -> dict:
    res = client.get(f"/api/items/{item_id}/print")
    assert res.status_code == 200, res.text
    return res.json()


def test_upload_measures_print_after_colour(client: TestClient) -> None:
    created = upload_scene(client, S.scenes()[0])  # leopard coat
    assert created["analysis"]["print"]["state"] == "waiting"
    item = client.get(f"/api/items/{created['id']}").json()
    summary = item["analysis"]["print"]
    assert summary["state"] == "ok" and summary["kind"] == "measured"
    assert summary["motif_count"] > 20 and 0 < summary["edge_density"] < 1
    assert summary["entropy_bits"] > 1

    res = get_print(client, created["id"])
    colour_id = item["analysis"]["colour"]["result_id"]
    s, t = res["structure"], res["texture"]
    assert s["provenance"]["analyzer"] == "print.structure" and s["inputs"] == {
        "colour.kmeans_lab": colour_id
    }
    assert t["provenance"]["analyzer"] == "texture.glcm_fft" and t["inputs"] == {}
    assert s["values"]["ground"]["hex"] == item["analysis"]["colour"]["palette"][0]["hex"]
    for name in ("edges", "print_layer", "spectrum"):
        img = Image.open(io.BytesIO(client.get(res["files"][name]).content))
        assert img.mode == "L"
    edges = np.asarray(Image.open(io.BytesIO(client.get(res["files"]["edges"]).content)))
    assert set(np.unique(edges)) <= {0, 255}


def test_changing_k_re_measures_the_print(client: TestClient) -> None:
    created = upload_scene(client, S.scenes()[0])
    before = get_print(client, created["id"])
    owner = client.post(f"/api/items/{created['id']}/colour", json={"k": 2}).json()
    after = get_print(client, created["id"])
    assert after["structure"]["inputs"] == {"colour.kmeans_lab": owner["id"]}
    assert after["structure"]["id"] != before["structure"]["id"]
    # Texture does not depend on colour: the stored result is kept.
    assert after["texture"]["id"] == before["texture"]["id"]
    # Back to automatic k reuses the first print result.
    client.post(f"/api/items/{created['id']}/colour", json={"k": None})
    assert get_print(client, created["id"])["structure"]["id"] == before["structure"]["id"]


def test_single_colour_item_has_no_motifs(client: TestClient) -> None:
    created = upload_scene(client, S.scenes()[4])  # plain black scarf
    s = get_print(client, created["id"])["structure"]["values"]
    assert s["motifs"]["count"] == 0 and s["contrast"]["ground_darkest_print"] is None
    assert s["edges"]["density"] < 0.01


def test_print_is_404_before_measurement(client: TestClient) -> None:
    assert client.get("/api/items/999/print").status_code == 404


def test_collection_index(client: TestClient) -> None:
    for i, scene in enumerate(S.scenes()[:3]):
        upload_scene(client, scene, f"{i}.png")
    res = client.get("/api/collection/print").json()
    assert res["n"] == 3 and res["kind"] == "measured"
    assert all(w == 1.0 for w in res["weights"].values())
    ranks = sorted(r["rank"] for r in res["rows"])
    assert ranks == [1, 2, 3]
    assert sum(r["index"] for r in res["rows"]) == pytest.approx(0, abs=1e-9)  # z-scores
    assert "z = (x − mean) ÷ sd" in res["formula"]

    only_edges = client.get(
        "/api/collection/print",
        params=[("weights", f"{k}:0") for k in res["weights"] if k != "edge_density"],
    ).json()
    by_edges = sorted(only_edges["rows"], key=lambda r: -r["values"]["edge_density"])
    assert [r["rank"] for r in by_edges] == [1, 2, 3]
    assert only_edges["formula"].startswith("PII = (1·z(edge_density)) ÷ 1")

    assert client.get("/api/collection/print", params={"weights": "nope:1"}).status_code == 422
    assert (
        client.get("/api/collection/print", params={"weights": "edge_density:x"}).status_code == 422
    )


def test_index_needs_three_complete_specimens_and_handles_ties() -> None:
    keys = (
        "edge_density",
        "motif_density",
        "contrast_rms",
        "entropy_bits",
        "glcm_contrast",
        "high_freq_share",
    )
    rows = [Row(1, dict.fromkeys(keys, 1.0)), Row(2, dict.fromkeys(keys, 3.0))]
    assert all(r["index"] is None for r in index(rows, {})["rows"])
    rows.append(Row(3, dict.fromkeys(keys, 2.0)))
    rows.append(Row(4, {**dict.fromkeys(keys, 2.0), "entropy_bits": None}))
    out = index(rows, {})
    by = {r["item_id"]: r for r in out["rows"]}
    sd = np.std([1.0, 3.0, 2.0, 2.0])  # population sd over the specimens measured
    assert by[2]["z"]["edge_density"] == pytest.approx(1.0 / sd)
    # Hand-computed: five metrics over [1, 3, 2, 2] give z = 1/√0.5; entropy over [1, 3, 2]
    # (specimen 4 lacks it) gives z = 1/√(2/3). The index is their mean.
    assert by[2]["index"] == pytest.approx((5 / np.sqrt(0.5) + 1 / np.sqrt(2 / 3)) / 6)
    assert by[4]["index"] is None and out["n"] == 3
    # Dropping the incomplete metric's weight brings specimen 4 back.
    assert index(rows, {"entropy_bits": 0})["rows"][3]["index"] == pytest.approx(0.0)
    # A metric with no spread contributes z = 0.
    flat = [Row(i, dict.fromkeys(keys, 5.0)) for i in range(3)]
    assert all(r["index"] == 0.0 for r in index(flat, {})["rows"])
    with pytest.raises(ValueError):
        index(rows, dict.fromkeys(keys, 0.0))
    with pytest.raises(ValueError):
        index(rows, {"edge_density": -1})
