import numpy as np
from fastapi.testclient import TestClient

from tests.fixtures import scenes as S
from tests.test_masks_api import png, upload_scene


def board(client: TestClient) -> dict:
    res = client.post("/api/studio/storyboards", json={"title": "Experiment 001 — stills"})
    assert res.status_code == 201, res.text
    return res.json()


def add(client: TestClient, board_id: int, template: str, item_id: int | None = None) -> dict:
    res = client.post(
        f"/api/studio/storyboards/{board_id}/scenes",
        json={"template": template, "item_id": item_id},
    )
    assert res.status_code == 201, res.text
    return res.json()["scenes"][-1]


def scene(client: TestClient, board_id: int, scene_id: int) -> dict:
    b = client.get(f"/api/studio/storyboards/{board_id}").json()
    return next(s for s in b["scenes"] if s["id"] == scene_id)


def test_templates(client: TestClient) -> None:
    names = [t["name"] for t in client.get("/api/studio/templates").json()]
    assert names == [
        "title",
        "specimen",
        "colour",
        "pattern",
        "compare",
        "insight",
        "outfit",
        "footage",
        "closing",
    ]


def test_new_board_defaults(client: TestClient) -> None:
    b = board(client)
    assert (b["format"], b["ground"], b["safe_zones"], b["scenes"]) == ("9:16", "ivory", {}, [])
    assert b["experiment_id"] == "e001"


def test_title_card_pins_counts_and_goes_stale(client: TestClient) -> None:
    upload_scene(client, S.scenes()[4], "a.png")
    b = board(client)
    s = add(client, b["id"], "title")
    assert s["status"] == "ok" and s["issues"] == []
    assert s["data"]["experiment"]["title"] == "Can you quantify an obsession?"
    assert s["data"]["counts"] == {"specimens": 1, "colour_measured": 1}
    assert s["tokens"]["number"]["value"] == "001"
    assert s["tokens"]["specimens"] == {
        "value": "1",
        "kind": "recorded",
        "source": "specimens in the archive",
    }
    assert s["text"]["title"] == "{title}"

    upload_scene(client, S.scenes()[1], "b.png")
    stale = scene(client, b["id"], s["id"])
    assert stale["status"] == "stale"
    assert "now has 2 specimens, 2 colour-measured" in stale["issues"][0]["message"]
    assert stale["issues"][0]["level"] == "warn"
    fresh = client.post(f"/api/studio/scenes/{s['id']}/update-bindings").json()
    assert fresh["status"] == "ok" and fresh["data"]["counts"]["specimens"] == 2


def test_specimen_card_reads_real_measurements(client: TestClient) -> None:
    item = upload_scene(client, S.scenes()[0])
    colour = client.get(f"/api/items/{item['id']}/colour").json()
    b = board(client)
    s = add(client, b["id"], "specimen", item["id"])
    assert s["status"] == "ok", s["issues"]
    pr = client.get(f"/api/items/{item['id']}/print").json()
    assert s["bindings"] == {
        "item": item["id"],
        "photo": item["primary_photo_id"],
        "mask_version": 1,
        "colour_result": colour["id"],
        "print_result": pr["structure"]["id"],
        "texture_result": pr["texture"]["id"],
    }
    # Print measurements are available to the card too.
    assert s["data"]["print"]["motif_count"] == pr["structure"]["values"]["motifs"]["count"]
    clusters = colour["values"]["clusters"]
    assert [c["hex"] for c in s["data"]["colour"]["clusters"]] == [c["hex"] for c in clusters]
    assert s["tokens"]["hex.1"]["value"] == clusters[0]["hex"]
    assert s["tokens"]["share.1"]["value"] == f"{clusters[0]['share'] * 100:.1f}%"
    assert s["tokens"]["share.1"]["kind"] == "measured"
    assert s["tokens"]["catalogue"]["value"] == f"No. {item['id']:03d}"
    assert s["data"]["mask"]["cutout"] == f"/api/items/{item['id']}/masks/1/files/cutout"
    result_src = next(x for x in s["sources"] if x["kind"] == "result")
    assert result_src["result_id"] == colour["id"]
    assert result_src["params_hash"] == colour["provenance"]["params_hash"]


def test_newer_mask_makes_scene_stale_until_updated(client: TestClient) -> None:
    item = upload_scene(client, S.scenes()[0])
    b = board(client)
    s = add(client, b["id"], "colour", item["id"])
    assert s["status"] == "ok" and s["data"]["colour"]["samples"]
    client.post(f"/api/items/{item['id']}/masks/auto")
    stale = scene(client, b["id"], s["id"])
    assert stale["status"] == "stale"
    assert any("newer mask (v2; pinned v1)" in i["message"] for i in stale["issues"])
    assert stale["data"]["mask"]["version"] == 1  # still shows what it was pinned to
    fresh = client.post(f"/api/studio/scenes/{s['id']}/update-bindings").json()
    assert fresh["status"] == "ok" and fresh["data"]["mask"]["version"] == 2


def test_unmeasured_item_is_missing_and_blocks(client: TestClient) -> None:
    flat = np.full((S.H, S.W, 3), 128, np.uint8)
    res = client.post("/api/items", files=[("files", ("flat.png", png(flat), "image/png"))])
    item_id = res.json()["created"][0]["id"]
    b = board(client)
    s = add(client, b["id"], "specimen", item_id)
    assert s["status"] == "missing"
    assert s["issues"] == [
        {"level": "block", "message": f"No. {item_id:03d} is not isolated yet (§ 2)"}
    ]
    assert s["data"]["colour"] is None and s["tokens"].get("k") is None


def test_deleted_item_breaks_the_scene(client: TestClient) -> None:
    item = upload_scene(client, S.scenes()[4])
    b = board(client)
    s = add(client, b["id"], "specimen", item["id"])
    client.delete(f"/api/items/{item['id']}")
    broken = scene(client, b["id"], s["id"])
    assert broken["status"] == "broken"
    assert broken["issues"][0] == {
        "level": "block",
        "message": "the specimen this scene shows has been deleted",
    }
    res = client.post(f"/api/studio/scenes/{s['id']}/update-bindings")
    assert res.status_code == 422


def test_scene_validation(client: TestClient) -> None:
    b = board(client)
    url = f"/api/studio/storyboards/{b['id']}/scenes"
    assert client.post(url, json={"template": "poster"}).status_code == 422
    res = client.post(url, json={"template": "specimen"})
    assert res.status_code == 422 and "needs a specimen" in res.json()["detail"]
    assert client.post(url, json={"template": "specimen", "item_id": 999}).status_code == 422


def test_text_edit_order_and_delete(client: TestClient) -> None:
    b = board(client)
    title = add(client, b["id"], "title")
    closing = add(client, b["id"], "closing")
    assert closing["status"] == "ok" and closing["text"]["signoff"] == "The Wardrobe Lab"

    res = client.patch(f"/api/studio/scenes/{closing['id']}", json={"text": {"headline": "Fin"}})
    assert res.status_code == 200 and res.json()["text"]["headline"] == "Fin"
    assert res.json()["text"]["signoff"] == "The Wardrobe Lab"
    bad = client.patch(f"/api/studio/scenes/{closing['id']}", json={"text": {"title": "x"}})
    assert bad.status_code == 422

    order = client.put(
        f"/api/studio/storyboards/{b['id']}/order", json={"scene_ids": [closing["id"], title["id"]]}
    ).json()
    assert [s["template"] for s in order["scenes"]] == ["closing", "title"]
    assert (
        client.put(
            f"/api/studio/storyboards/{b['id']}/order", json={"scene_ids": [title["id"]]}
        ).status_code
        == 422
    )

    assert client.delete(f"/api/studio/scenes/{closing['id']}").status_code == 204
    left = client.get(f"/api/studio/storyboards/{b['id']}").json()["scenes"]
    assert [(s["template"], s["position"]) for s in left] == [("title", 0)]


def test_board_settings_and_safe_zones(client: TestClient) -> None:
    b = board(client)
    zone = {"preset": "custom", "top": 200, "right": 140, "bottom": 480, "left": 60}
    res = client.patch(
        f"/api/studio/storyboards/{b['id']}",
        json={"format": "4:5", "ground": "espresso", "safe_zones": {"9:16": zone}},
    )
    assert res.status_code == 200
    out = res.json()
    assert (out["format"], out["ground"], out["safe_zones"]) == ("4:5", "espresso", {"9:16": zone})
    too_big = {**zone, "bottom": 1200}
    assert (
        client.patch(
            f"/api/studio/storyboards/{b['id']}", json={"safe_zones": {"9:16": too_big}}
        ).status_code
        == 422
    )
    assert (
        client.patch(f"/api/studio/storyboards/{b['id']}", json={"format": "16:9"}).status_code
        == 422
    )
    assert client.delete(f"/api/studio/storyboards/{b['id']}").status_code == 204
    assert client.get(f"/api/studio/storyboards/{b['id']}").status_code == 404


def test_pattern_scene_reads_print_and_texture(client: TestClient) -> None:
    item = upload_scene(client, S.scenes()[0])
    pr = client.get(f"/api/items/{item['id']}/print").json()
    b = board(client)
    s = add(client, b["id"], "pattern", item["id"])
    assert s["status"] == "ok", s["issues"]
    sv, tv = pr["structure"]["values"], pr["texture"]["values"]
    assert s["tokens"]["motifs"]["value"] == f"{sv['motifs']['count']:,}"
    assert s["tokens"]["edge_density"]["value"] == f"{sv['edges']['density'] * 100:.1f}%"
    assert s["tokens"]["motifs"]["source"].startswith("print.structure v1.0.0")
    assert s["tokens"]["entropy"]["source"].startswith("texture.glcm_fft v1.1.0")
    assert s["data"]["print"]["edges"].endswith(f"/results/{pr['structure']['id']}/files/edges")
    assert s["data"]["texture"]["patch"] == tv["fft"]["patch"]
    assert len(s["data"]["print"]["motifs"]) <= 400
    kinds = [x["analyzer"] for x in s["sources"] if x["kind"] == "result"]
    assert kinds == ["colour.kmeans_lab", "print.structure", "texture.glcm_fft"]

    # A new colour measurement re-measures the print, so the scene goes stale.
    client.post(f"/api/items/{item['id']}/colour", json={"k": 2})
    stale = scene(client, b["id"], s["id"])
    assert stale["status"] == "stale"
    assert any("newer print.structure measurement" in i["message"] for i in stale["issues"])
    fresh = client.post(f"/api/studio/scenes/{s['id']}/update-bindings").json()
    assert fresh["status"] == "ok" and fresh["data"]["colour"]["k"] == 2


def test_pattern_scene_needs_print(client: TestClient) -> None:
    flat = np.full((S.H, S.W, 3), 128, np.uint8)
    res = client.post("/api/items", files=[("files", ("flat.png", png(flat), "image/png"))])
    item_id = res.json()["created"][0]["id"]
    b = board(client)
    s = add(client, b["id"], "pattern", item_id)
    assert s["status"] == "missing"


def test_compare_scene_reads_the_similarity_snapshot(client: TestClient) -> None:
    ids = [upload_scene(client, sc, f"{i}.png")["id"] for i, sc in enumerate(S.scenes()[:4])]
    b = board(client)
    res = client.post(
        f"/api/studio/storyboards/{b['id']}/scenes",
        json={"template": "compare", "item_ids": [ids[0], ids[3]]},
    )
    assert res.status_code == 201, res.text
    s = res.json()["scenes"][-1]
    assert s["status"] == "ok", s["issues"]
    cmp = client.get(f"/api/similarity/compare?a={ids[0]}&b={ids[3]}").json()
    d = s["data"]["compare"]
    assert d["snapshot_id"] == cmp["snapshot_id"] and s["bindings"]["snapshot"] == d["snapshot_id"]
    assert d["pairs"][0]["similarity"] == cmp["similarity"]
    assert s["tokens"]["similarity"]["value"] == f"{cmp['similarity']:.2f}"
    assert s["tokens"]["shared"]["value"] == str(len(cmp["shared"]))
    assert s["tokens"]["a"]["value"] == f"No. {ids[0]:03d}"
    assert [x["id"] for x in d["items"]] == [ids[0], ids[3]]
    assert sum(f["mass"] for f in d["pairs"][0]["flows"]) > 0.99
    assert any(x["kind"] == "snapshot" for x in s["sources"])

    # A new specimen changes the collection, so the comparison goes stale until updated.
    upload_scene(client, S.scenes()[4], "late.png")
    stale = scene(client, b["id"], s["id"])
    assert stale["status"] == "stale"
    assert any("collection has changed" in i["message"] for i in stale["issues"])
    fresh = client.post(f"/api/studio/scenes/{s['id']}/update-bindings").json()
    assert fresh["status"] == "ok" and fresh["data"]["compare"]["n"] == 5


def test_compare_scene_validation(client: TestClient) -> None:
    a = upload_scene(client, S.scenes()[0])["id"]
    bid = board(client)["id"]
    url = f"/api/studio/storyboards/{bid}/scenes"
    assert client.post(url, json={"template": "compare", "item_ids": [a]}).status_code == 422
    assert client.post(url, json={"template": "compare", "item_ids": [a, a]}).status_code == 422
    assert client.post(url, json={"template": "compare", "item_ids": [a, 99]}).status_code == 422
    # Two specimens are not enough for a similarity snapshot: the scene is missing.
    b = upload_scene(client, S.scenes()[2], "b.png")["id"]
    s = client.post(url, json={"template": "compare", "item_ids": [a, b]}).json()["scenes"][-1]
    assert s["status"] == "missing"
    assert "at least 3" in s["issues"][0]["message"]
