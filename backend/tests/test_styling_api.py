"""Styling rules and outfits through the API, on synthetic photographs measured end to end."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tests.fixtures import scenes as S
from tests.test_masks_api import upload_scene
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app
from wardrobe_lab.styling import default_yaml

# The scenes are synthetic photographs (leopard, zebra, leopard, leopard, plain black);
# the records say what each piece is.
RECORDS = [
    {"type": "garment", "category": "dress", "print_family": "leopard"},
    {"type": "accessory", "category": "scarf", "print_family": "zebra"},
    {"type": "bag", "category": "tote", "print_family": "leopard"},
    {"type": "garment", "category": "coat", "print_family": "leopard"},
    {"type": "garment", "category": "knitwear", "print_family": "none"},
]


@pytest.fixture(scope="module")
def lab(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, list[int]]]:
    settings = Settings(data_dir=Path(tmp_path_factory.mktemp("m9")) / "data")
    with TestClient(create_app(settings)) as client:
        ids = [upload_scene(client, sc, f"{i}.png")["id"] for i, sc in enumerate(S.scenes())]
        yield client, ids


def outfits(client: TestClient) -> dict:
    res = client.get("/api/outfits")
    assert res.status_code == 200, res.text
    return res.json()


def test_outfits_need_recorded_types(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    res = outfits(client)
    assert res["kind"] == "opinion" and res["outfits"] == []
    assert res["stats"]["pieces"] == 0
    assert [x["reason"] for x in res["excluded"]] == ["type not recorded"] * len(ids)


def test_outfits_from_records_and_measurements(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    for item_id, rec in zip(ids, RECORDS, strict=True):
        assert client.patch(f"/api/items/{item_id}", json=rec).status_code == 200
    res = outfits(client)
    assert res["stats"]["pieces"] == 5 and res["excluded"] == []
    assert res["rule_set"]["version"] == 1 and res["engine_version"] == "1.1.0"
    assert res["outfits"], res["stats"]
    first = res["outfits"][0]
    assert first["kind"] == "opinion" and first["rank"] == 1 and 0 <= first["score"] <= 1
    assert {t["rule"] for t in first["trace"]} >= {"features-a-print", "echo-the-ground"}
    # Every outfit is complete (here: the dress) and has a print (the default constraints).
    by_id = {p["id"]: p for p in res["pieces"]}
    for o in res["outfits"]:
        assert ids[0] in o["item_ids"]
        assert any(by_id[i]["print_family"] != "none" for i in o["item_ids"])
        # The explanation is written from this outfit's own pieces and passed rules.
        for line in o["explanation"]:
            assert line["text"] and set(line["items"]) <= set(o["item_ids"])
            assert line["rule"] in o["passed"] or line["rule"] in {
                t["rule"] for t in o["trace"] if t["outcome"] in ("passed", "excused")
            }
    assert all(p["cutout"].endswith("/files/cutout") and p["hexes"] for p in res["pieces"])
    # Measured values in the trace are marked measured; recorded counts, recorded.
    values = [v for t in first["trace"] for c in t["checks"] for v in c["values"]]
    assert {v["kind"] for v in values} <= {"measured", "recorded"}
    # The run is stored and reused while nothing changes.
    assert outfits(client)["run_id"] == res["run_id"]


def test_rules_edit_validate_and_version(lab: tuple[TestClient, list[int]]) -> None:
    client, _ = lab
    rules = client.get("/api/styling/rules").json()
    assert rules["kind"] == "opinion" and rules["version"] == 1 and rules["is_default"]
    assert rules["rules"][0]["id"] == "a-complete-outfit"
    assert client.get("/api/styling/rules/default").json()["yaml"] == default_yaml()
    before = outfits(client)

    bad = client.put("/api/styling/rules", json={"yaml": rules["yaml"].replace("max: 1 }", "}")})
    assert bad.status_code == 422
    errs = bad.json()["detail"]["errors"]
    assert errs and all(e["line"] for e in errs)
    assert client.get("/api/styling/rules").json()["version"] == 1

    preview = client.post("/api/styling/rules/preview", json={"yaml": "version: 1\nrules: ["})
    assert preview.status_code == 200 and preview.json()["valid"] is False

    # Show more outfits: a different rule set, previewed first, then saved.
    text = rules["yaml"].replace("show: 12", "show: 30")
    preview = client.post("/api/styling/rules/preview", json={"yaml": text}).json()
    assert preview["valid"] and preview["result"]["run_id"] is None
    assert len(preview["result"]["outfits"]) >= len(before["outfits"])

    saved = client.put("/api/styling/rules", json={"yaml": text}).json()
    assert saved["version"] == 2 and not saved["is_default"] and saved["show"] == 30
    assert client.put("/api/styling/rules", json={"yaml": text}).json()["version"] == 2
    after = outfits(client)
    assert after["run_id"] != before["run_id"] and after["rule_set"]["version"] == 2
    assert [o["item_ids"] for o in after["outfits"]] == [
        o["item_ids"] for o in preview["result"]["outfits"]
    ]


def test_evaluate_a_chosen_set(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    res = client.post("/api/outfits/evaluate", json={"item_ids": [ids[4], ids[0]]})
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["kind"] == "opinion" and body["item_ids"] == sorted([ids[0], ids[4]])
    assert body["valid"] and body["rule_set"]["version"] == 2
    res = client.post("/api/outfits/evaluate", json={"item_ids": [ids[4], ids[1]]})
    assert res.json()["rejected_by"] == ["a-complete-outfit"]  # a knit and a scarf
    assert client.post("/api/outfits/evaluate", json={"item_ids": [ids[0], 999]}).status_code == 422
    assert client.post("/api/outfits/evaluate", json={"item_ids": [ids[0]]}).status_code == 422


def test_feedback_is_recorded_apart(lab: tuple[TestClient, list[int]]) -> None:
    client, _ = lab
    res = outfits(client)
    o = res["outfits"][0]
    fb = client.post(
        "/api/outfits/feedback",
        json={"item_ids": o["item_ids"], "verdict": "worn", "recommendation_id": o["id"]},
    )
    assert fb.status_code == 201 and fb.json()["kind"] == "recorded"
    again = outfits(client)
    assert again["run_id"] == res["run_id"]  # feedback never re-runs or re-scores
    assert again["outfits"][0]["feedback"]["verdict"] == "worn"
    assert again["outfits"][0]["score"] == o["score"]
    client.post("/api/outfits/feedback", json={"item_ids": o["item_ids"], "verdict": "cleared"})
    assert outfits(client)["outfits"][0]["feedback"] is None
    other = res["outfits"][1]["item_ids"]
    wrong = client.post(
        "/api/outfits/feedback",
        json={"item_ids": other, "verdict": "rejected", "recommendation_id": o["id"]},
    )
    assert wrong.status_code == 422


def test_outfit_scenes_in_the_studio(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    board = client.post("/api/studio/storyboards", json={"title": "Outfits"}).json()
    url = f"/api/studio/storyboards/{board['id']}/scenes"
    top = outfits(client)["outfits"][0]

    res = client.post(url, json={"template": "outfit"})
    assert res.status_code == 201, res.text
    s = res.json()["scenes"][-1]
    assert s["status"] == "ok", s["issues"]
    d = s["data"]["outfit"]
    assert not d["override"] and d["recommendation_id"] == top["id"] and d["rank"] == 1
    assert [p["id"] for p in d["pieces"]] == top["item_ids"]
    assert s["tokens"]["score"]["kind"] == "opinion"
    assert s["tokens"]["score"]["value"] == f"{top['score']:.2f}"
    assert s["sources"][0]["kind"] == "outfit"

    # Your choice: evaluated with the active rules, kept even if they would reject it.
    res = client.post(url, json={"template": "outfit", "item_ids": [ids[1], ids[4]]})
    mine = res.json()["scenes"][-1]
    assert mine["data"]["outfit"]["override"] and not mine["data"]["outfit"]["valid"]
    assert mine["status"] == "ok" and mine["issues"][0]["level"] == "warn"
    assert "a-complete-outfit" in mine["issues"][0]["message"]
    assert s["tokens"]["reasons"]["value"] == " ".join(x["text"] for x in top["explanation"])
    bad = client.post(url, json={"template": "outfit", "item_ids": [ids[0], 999]})
    assert bad.status_code == 422

    # New rules: both scenes go stale until updated.
    rules = client.get("/api/styling/rules").json()["yaml"]
    client.put("/api/styling/rules", json={"yaml": rules.replace("weight: 0.6", "weight: 0.7")})
    after = client.get(f"/api/studio/storyboards/{board['id']}").json()["scenes"]
    assert [x["status"] for x in after] == ["stale", "stale"]
    fresh = client.post(f"/api/studio/scenes/{s['id']}/update-bindings").json()
    assert fresh["status"] == "ok" and fresh["data"]["outfit"]["rule_set"]["version"] == 3
    fresh = client.post(f"/api/studio/scenes/{mine['id']}/update-bindings").json()
    assert fresh["status"] == "ok" and fresh["data"]["outfit"]["override"]


def test_saving_an_earlier_text_reactivates_that_version(lab: tuple[TestClient, list[int]]) -> None:
    client, _ = lab
    versions = {client.get("/api/styling/rules").json()["version"]}
    back = client.put("/api/styling/rules", json={"yaml": default_yaml()}).json()
    assert back["version"] == 1 and back["is_default"]
    assert client.get("/api/styling/rules").json()["version"] == 1
    assert versions != {1}


def test_untouched_default_rules_follow_the_shipped_default(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from wardrobe_lab.services import outfits
    from wardrobe_lab.storage.models import StylingRuleSet

    old = default_yaml().replace("show: 12", "show: 11")
    old_sha = outfits._sha(old)
    monkeypatch.setattr(outfits, "EARLIER_DEFAULTS", frozenset({old_sha}))
    with TestClient(create_app(Settings(data_dir=tmp_path / "data"))) as client:
        session = client.app.state.session_factory()  # type: ignore[attr-defined]
        session.add(StylingRuleSet(version=1, yaml=old, sha256=old_sha, is_active=True))
        session.commit()
        got = client.get("/api/styling/rules").json()
        assert got["yaml"] == default_yaml() and got["version"] == 2
        # Edited rules (more than one version stored) are never replaced.
        client.put("/api/styling/rules", json={"yaml": old})
        assert client.get("/api/styling/rules").json()["yaml"] == old
