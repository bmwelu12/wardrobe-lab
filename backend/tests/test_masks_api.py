import io

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image

from tests.fixtures import images
from tests.fixtures import scenes as S
from wardrobe_lab.analysis.segmentation import iou
from wardrobe_lab.config import Settings


def png(pixels: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(pixels).save(buf, format="PNG")
    return buf.getvalue()


def upload_scene(client: TestClient, scene: S.Scene, name: str = "scene.png") -> dict:
    res = client.post("/api/items", files=[("files", (name, png(scene.pixels), "image/png"))])
    assert res.status_code == 200, res.text
    return res.json()["created"][0]


def fetch_mask(client: TestClient, url: str) -> np.ndarray:
    res = client.get(url)
    assert res.status_code == 200
    return (np.asarray(Image.open(io.BytesIO(res.content)).convert("L")) > 127).astype(np.uint8)


def test_upload_isolates_automatically(client: TestClient) -> None:
    scene = S.scenes()[0]
    created = upload_scene(client, scene)
    assert created["isolation"]["state"] == "pending"
    assert created["isolation"]["review"] == "awaiting_isolation"
    assert created["isolation"]["current"] is None
    item = client.get(f"/api/items/{created['id']}").json()  # background task has run
    iso = item["isolation"]
    assert iso["state"] == "ok"
    current = iso["current"]
    assert current["kind"] == "measured"
    assert current["version"] == 1 and current["created_by"] == "auto"
    assert current["method"] == "segmentation.grabcut" and current["method_version"] == "1.0.0"
    assert current["params"]["seed"] == 42
    assert current["quality"]["warnings"] == []
    mask = fetch_mask(client, current["files"]["mask"])
    assert iou(mask, scene.truth) >= 0.95


def test_cutout_is_transparent_outside_the_item(client: TestClient) -> None:
    created = upload_scene(client, S.scenes()[4])
    current = client.get(f"/api/items/{created['id']}").json()["isolation"]["current"]
    cut = Image.open(io.BytesIO(client.get(current["files"]["cutout"]).content))
    assert cut.mode == "RGBA" and cut.size == (S.W, S.H)
    assert cut.getpixel((20, 20))[3] == 0
    assert cut.getpixel((385, 500))[3] == 255
    thumb = Image.open(io.BytesIO(client.get(current["files"]["cutout_thumb"]).content))
    assert max(thumb.size) == 480 and thumb.mode == "RGBA"


def test_masks_list_includes_outline(client: TestClient) -> None:
    created = upload_scene(client, S.scenes()[4])
    masks = client.get(f"/api/items/{created['id']}/masks").json()
    assert len(masks) == 1
    assert len(masks[0]["outline"]) == 1 and len(masks[0]["outline"][0]) >= 4


def test_failed_isolation_is_stored_with_reason(client: TestClient) -> None:
    blank = np.full((800, 600, 3), 228, np.uint8)
    res = client.post("/api/items", files=[("files", ("blank.png", png(blank), "image/png"))])
    item_id = res.json()["created"][0]["id"]
    iso = client.get(f"/api/items/{item_id}").json()["isolation"]
    assert iso["state"] == "failed"
    assert iso["current"]["failure_reason"] == "the photo is uniform: no item to isolate"
    assert iso["current"]["files"] is None
    assert client.get(f"/api/items/{item_id}/masks/1/files/mask").status_code == 404


def test_correction_creates_a_new_current_version(client: TestClient) -> None:
    scene = S.zebra_on_cream()
    item_id = upload_scene(client, scene)["id"]
    auto = client.get(f"/api/items/{item_id}").json()["isolation"]["current"]
    assert any("parts of the item may be missing" in w for w in auto["quality"]["warnings"])
    body = {
        "base_version": 1,
        "rect": {"x": 285, "y": 85, "width": 200, "height": 860},
        "strokes": [
            {"mode": "item", "width": 20, "points": [[x, 130], [x, 900]]} for x in (320, 385, 450)
        ],
    }
    res = client.post(f"/api/items/{item_id}/masks", json=body)
    assert res.status_code == 200, res.text
    v2 = res.json()
    assert v2["version"] == 2 and v2["created_by"] == "owner" and v2["base_version"] == 1
    assert v2["is_current"] and v2["corrections"]["rect"]["width"] == 200
    assert iou(fetch_mask(client, v2["files"]["mask"]), scene.truth) >= 0.95
    versions = client.get(f"/api/items/{item_id}/masks").json()
    assert [(m["version"], m["is_current"]) for m in versions] == [(1, False), (2, True)]


def test_choose_an_earlier_version(client: TestClient) -> None:
    item_id = upload_scene(client, S.scenes()[0])["id"]
    client.post(f"/api/items/{item_id}/masks/auto")
    res = client.put(f"/api/items/{item_id}/masks/current", json={"version": 1})
    assert res.status_code == 200 and res.json()["is_current"]
    assert client.get(f"/api/items/{item_id}").json()["isolation"]["current"]["version"] == 1
    assert client.put(f"/api/items/{item_id}/masks/current", json={"version": 9}).status_code == 422


def test_failed_correction_keeps_the_good_mask_current(client: TestClient) -> None:
    item_id = upload_scene(client, S.scenes()[0])["id"]
    wipe = {
        "strokes": [
            {"mode": "background", "width": 400, "points": [[0, 0], [768, 1024]]},
            {"mode": "background", "width": 400, "points": [[768, 0], [0, 1024]]},
            {"mode": "background", "width": 400, "points": [[384, 0], [384, 1024]]},
        ],
        "base_version": 1,
    }
    v2 = client.post(f"/api/items/{item_id}/masks", json=wipe).json()
    assert v2["status"] == "failed" and not v2["is_current"]
    current = client.get(f"/api/items/{item_id}").json()["isolation"]["current"]
    assert current["version"] == 1
    assert client.put(f"/api/items/{item_id}/masks/current", json={"version": 2}).status_code == 422


def test_correction_validation(client: TestClient) -> None:
    item_id = upload_scene(client, S.scenes()[0])["id"]
    url = f"/api/items/{item_id}/masks"
    assert client.post(url, json={}).status_code == 422
    assert (
        client.post(
            url,
            json={"base_version": 7, "strokes": [{"mode": "item", "width": 5, "points": [[1, 1]]}]},
        ).status_code
        == 422
    )
    assert (
        client.post(
            url, json={"strokes": [{"mode": "maybe", "width": 5, "points": [[1, 1]]}]}
        ).status_code
        == 422
    )
    assert (
        client.post(url, json={"strokes": [{"mode": "item", "width": 5, "points": []}]}).status_code
        == 422
    )


def test_pending_isolation_endpoint(client: TestClient) -> None:
    res = client.post("/api/isolation/pending")
    assert res.json() == {"queued": 0}


def test_delete_removes_mask_files(client: TestClient, settings: Settings) -> None:
    item_id = upload_scene(client, S.scenes()[4])["id"]
    d = settings.data_dir / "items" / str(item_id)
    assert {"mask_v1.png", "cutout_v1.png", "cutout_thumb_v1.png"} <= {p.name for p in d.iterdir()}
    client.delete(f"/api/items/{item_id}")
    assert not d.exists()


def test_ordinary_jpeg_upload_still_works(client: TestClient) -> None:
    res = client.post(
        "/api/items",
        files=[("files", ("q.jpg", images.jpeg_bytes(images.quadrants()), "image/jpeg"))],
    )
    item = client.get(f"/api/items/{res.json()['created'][0]['id']}").json()
    assert item["isolation"]["state"] in {"ok", "failed"}  # stored either way, never left pending
