"""Experiment 001 through the API, on synthetic photographs measured end to end."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.fixtures import scenes as S
from tests.test_masks_api import upload_scene
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app


@pytest.fixture(scope="module")
def lab(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, list[int]]]:
    settings = Settings(data_dir=Path(tmp_path_factory.mktemp("e001")) / "data")
    with TestClient(create_app(settings)) as client:
        ids = [upload_scene(client, sc, f"{i}.png")["id"] for i, sc in enumerate(S.scenes())]
        yield client, ids


def findings(client: TestClient, **query: str) -> dict:
    res = client.get("/api/experiments/e001/findings", params=query)
    assert res.status_code == 200, res.text
    return res.json()


def by_key(res: dict) -> dict[str, dict]:
    return {f["key"]: f for f in res["findings"]}


def test_experiments_are_registered(client: TestClient) -> None:
    exps = client.get("/api/experiments").json()
    assert [e["id"] for e in exps] == ["e001"]
    assert exps[0]["number"] == "001" and "colour.kmeans_lab" in exps[0]["required_analyzers"]
    assert client.get("/api/experiments/e999/findings").status_code == 404


def test_findings_on_measured_photographs(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    res = findings(client, as_of="2027-01-01")
    f = by_key(res)
    assert res["n_specimens"] == len(ids) and res["n_items"] == len(ids)
    assert [x["number"] for x in res["findings"]] == list(range(1, 11))
    for key in (
        "collection_palette",
        "palette_concentration",
        "ground_spread",
        "redundancy",
        "distinctiveness",
        "intensity",
    ):
        assert f[key]["status"] == "ok", (key, f[key]["reason"])
        assert f[key]["kinds"] == ["measured"] and f[key]["n"] == len(ids)
    # Nothing recorded yet: recorded findings say why instead of showing a number.
    assert f["print_share"]["status"] == "insufficient"
    assert f["family_mix"]["value"] is None and "recorded print family" in f["family_mix"]["reason"]
    assert f["escalation"]["status"] == "insufficient"
    assert sorted(f["intensity"]["items"]) == sorted(ids)
    assert {i["id"] for i in res["items"]} == set(ids)
    assert all(i["cutout"].endswith("/files/cutout") for i in res["items"])
    assert res["profile"]["axes"][0]["key"] == "concentration"


def test_snapshot_is_reused_until_the_inputs_change(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    a = findings(client, as_of="2027-01-01")
    b = findings(client, as_of="2027-01-01")
    assert a["snapshot_id"] == b["snapshot_id"] and a["fingerprint"] == b["fingerprint"]
    # A different reference date is a different run (wear rate depends on it).
    c = findings(client, as_of="2027-02-01")
    assert c["snapshot_id"] != a["snapshot_id"]
    # Recording print families changes the inputs: new snapshot, recorded findings appear.
    families = ["leopard", "leopard", "zebra", "leopard", "snake"]
    for item_id, fam in zip(ids, families, strict=True):
        res = client.patch(
            f"/api/items/{item_id}",
            json={"print_family": fam, "acquired_on": "2025-01-01", "times_worn": 6},
        )
        assert res.status_code == 200, res.text
    d = findings(client, as_of="2027-01-01")
    assert d["snapshot_id"] != a["snapshot_id"]
    f = by_key(d)
    assert f["print_share"]["value"] == 1.0
    # 3 leopard, 1 zebra, 1 snake: H = −(0.6 ln 0.6 + 2 × 0.2 ln 0.2) = 0.950271
    assert f["family_mix"]["value"] == pytest.approx(2.5864, abs=1e-4)
    # 6 wears in 730 days (23.983573 months) = 0.250171 per month, for every piece.
    assert f["wear_rate"]["value"] == pytest.approx(0.250171, abs=1e-6)
    # A partner piece is excluded from the print metrics.
    client.patch(f"/api/items/{ids[-1]}", json={"print_family": "none"})
    e = findings(client, as_of="2027-01-01")
    assert e["n_specimens"] == len(ids) - 1
    assert {"item_id": ids[-1], "reason": "partner piece (print family: none)"} in e["excluded"]


def test_insight_scene_pins_a_finding(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    board = client.post("/api/studio/storyboards", json={"title": "E001 findings"}).json()
    url = f"/api/studio/storyboards/{board['id']}/scenes"
    assert client.post(url, json={"template": "insight"}).status_code == 422
    assert client.post(url, json={"template": "insight", "finding": "nope"}).status_code == 422
    res = client.post(url, json={"template": "insight", "finding": "palette_concentration"})
    assert res.status_code == 201, res.text
    s = res.json()["scenes"][-1]
    assert s["status"] == "ok", s["issues"]
    current = by_key(findings(client))["palette_concentration"]
    d = s["data"]["insight"]
    assert d["finding"]["value"] == current["value"]
    assert s["tokens"]["value"]["value"] == current["display"]
    assert s["tokens"]["value"]["kind"] == "measured"
    assert s["tokens"]["title"]["value"] == "Palette concentration"
    assert any(x["kind"] == "snapshot" for x in s["sources"])
    assert d["axis"]["key"] == "concentration"

    # Changing a record changes the collection: the scene goes stale until updated.
    client.patch(f"/api/items/{ids[0]}", json={"times_worn": 40})
    stale = client.get(f"/api/studio/storyboards/{board['id']}").json()["scenes"][-1]
    assert stale["status"] == "stale"
    fresh = client.post(f"/api/studio/scenes/{s['id']}/update-bindings").json()
    assert fresh["status"] == "ok" and fresh["bindings"]["snapshot"] != s["bindings"]["snapshot"]


def test_insight_scene_for_an_unavailable_finding_is_missing(client: TestClient) -> None:
    upload_scene(client, S.scenes()[0])
    board = client.post("/api/studio/storyboards", json={"title": "Too early"}).json()
    res = client.post(
        f"/api/studio/storyboards/{board['id']}/scenes",
        json={"template": "insight", "finding": "escalation"},
    )
    s = res.json()["scenes"][-1]
    assert s["status"] == "missing"
    assert "needs at least 10" in s["issues"][0]["message"]


def test_status_follows_the_collection(tmp_path: Path) -> None:
    """One source of truth for the findings: not computed → complete/incomplete after the
    findings are opened → outdated once a record changes → current again after reopening."""
    with TestClient(create_app(Settings(data_dir=tmp_path / "data"))) as client:
        st = client.get("/api/experiments/e001/status").json()
        assert st["state"] == "not_computed" and st["total_items"] == 0
        ids = [upload_scene(client, sc, f"{i}.png")["id"] for i, sc in enumerate(S.scenes()[:3])]
        assert client.get("/api/experiments/e001/status").json()["state"] == "not_computed"
        f = client.get("/api/experiments/e001/findings").json()
        st = client.get("/api/experiments/e001/status").json()
        assert st["snapshot_id"] == f["snapshot_id"]
        assert st["state"] in ("complete", "incomplete")
        assert st["total_items"] == 3 and st["specimens_measured"] == 3
        # Findings withheld for lack of data (no acquisition dates) make it incomplete.
        assert st["state"] == ("incomplete" if st["withheld"] else "complete")
        client.patch(f"/api/items/{ids[0]}", json={"print_family": "none"})
        st = client.get("/api/experiments/e001/status").json()
        assert st["state"] == "outdated" and st["snapshot_id"] == f["snapshot_id"]
        f2 = client.get("/api/experiments/e001/findings").json()
        st = client.get("/api/experiments/e001/status").json()
        assert st["state"] != "outdated" and st["snapshot_id"] == f2["snapshot_id"]
        client.delete(f"/api/items/{ids[1]}")
        assert client.get("/api/experiments/e001/status").json()["state"] == "outdated"
