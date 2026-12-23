"""Garment isolation by the owner (segmentation.interactive) and the review workflow.

Synthetic outfit photograph: a busy striped wall, a skin-toned face, a blue garment and a
leopard-like jacket (tan ground, dark rosettes). Nothing here is a real photograph.
"""

from __future__ import annotations

import io
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from wardrobe_lab.analysis import interactive
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app

H, W = 480, 360
JACKET = (80, 120, 280, 360)  # x0, y0, x1, y1
TAN = np.array([196, 150, 90])
BROWN = np.array([58, 38, 24])
BLUE = np.array([20, 40, 200])


def outfit() -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(7)
    img = np.zeros((H, W, 3), np.uint8)
    stripes = rng.integers(0, 255, (W // 12 + 1, 3))
    for i in range(W):
        img[:, i] = stripes[i // 12]  # busy wall
    yy, xx = np.mgrid[0:H, 0:W]
    img[(yy - 60) ** 2 + (xx - 180) ** 2 < 40**2] = (224, 172, 140)  # face
    img[360:470, 60:300] = BLUE  # trousers
    x0, y0, x1, y1 = JACKET
    truth = np.zeros((H, W), np.uint8)
    truth[y0:y1, x0:x1] = 1
    img[truth > 0] = TAN
    for _ in range(60):  # rosettes inside the jacket
        cx, cy = rng.integers(x0 + 8, x1 - 8), rng.integers(y0 + 8, y1 - 8)
        r = int(rng.integers(4, 8))
        spot = ((yy - cy) ** 2 + (xx - cx) ** 2 < r**2) & (truth > 0)
        img[spot] = BROWN
    return img, truth


def iou(a: np.ndarray, b: np.ndarray) -> float:
    return float((a & b).sum() / max(1, (a | b).sum()))


def brush_fill(x0: int, y0: int, x1: int, y1: int, width: int = 12) -> list[dict]:
    """Vertical add strokes that cover the inside of a rectangle, round caps included."""
    r = width // 2
    return [
        {"op": "brush", "mode": "add", "width": width, "points": [[x, y0 + r], [x, y1 - 1 - r]]}
        for x in range(x0 + r, x1 - r, r)
    ]


# --- the method ------------------------------------------------------------------------


def test_box_and_click_select_the_jacket_only() -> None:
    img, truth = outfit()
    x0, y0, x1, _ = JACKET
    ops = interactive.validate(
        [
            {"op": "box", "x": x0 - 15, "y": y0 - 15, "width": x1 - x0 + 30, "height": 270},
            {"op": "click", "mode": "include", "x": 180, "y": 240},
        ],
        W,
        H,
    )
    res = interactive.edit(img, None, ops)
    assert res.status == "ok" and res.mask is not None
    # Every jacket pixel, rosettes included; no blue and no face.
    assert (res.mask[truth > 0] == 1).all()
    assert not res.mask[360:, :].any() and not res.mask[:100, :].any()
    # Wall stripes lying wholly inside the frame have no example outside it, so the
    # assistant keeps them: one exclude click on each removes it.
    leftover = (res.mask > 0) & (truth == 0)
    clicks = []
    while leftover.any():
        ys, xs = np.nonzero(leftover)
        clicks.append({"op": "click", "mode": "exclude", "x": int(xs[0]), "y": int(ys[0])})
        fixed = interactive.edit(img, None, interactive.validate([*ops, *clicks], W, H))
        assert fixed.mask is not None
        leftover = (fixed.mask > 0) & (truth == 0)
        assert len(clicks) <= 6
    assert iou(fixed.mask.astype(bool), truth.astype(bool)) > 0.99


def test_brush_is_exact_and_needs_no_assistant() -> None:
    img, truth = outfit()
    res = interactive.edit(img, None, interactive.validate(brush_fill(*JACKET), W, H))
    assert res.status == "ok" and res.mask is not None
    assert res.stats["assisted_runs"] == 0
    assert not (res.mask & (1 - truth)).any()  # nothing outside the jacket
    assert res.mask.sum() > 0.9 * truth.sum()
    erase = {"op": "brush", "mode": "erase", "width": 20, "points": [[180, 200]]}
    after = interactive.edit(img, res.mask, interactive.validate([erase], W, H))
    assert after.mask is not None and after.mask[200, 180] == 0
    assert after.mask.sum() < res.mask.sum()


def test_exclude_click_removes_a_region_and_reset_starts_again() -> None:
    img, _ = outfit()
    base = np.zeros((H, W), np.uint8)
    base[120:470, 60:300] = 1  # a mask that took the trousers too
    ops = interactive.validate(
        [
            {"op": "click", "mode": "include", "x": 180, "y": 240},
            {"op": "click", "mode": "exclude", "x": 180, "y": 420},
        ],
        W,
        H,
    )
    res = interactive.edit(img, base, ops)
    assert res.mask is not None and res.mask[420, 180] == 0 and res.mask[240, 180] == 1
    assert res.mask[380:470, 60:300].mean() < 0.05
    empty = interactive.edit(img, base, interactive.validate([{"op": "reset"}], W, H))
    assert empty.status == "failed" and empty.mask is None


def test_the_same_operations_give_the_same_mask() -> None:
    img, _ = outfit()
    ops = interactive.validate(
        [
            {"op": "box", "x": 60, "y": 100, "width": 240, "height": 280},
            *brush_fill(100, 140, 140, 200),
        ],
        W,
        H,
    )
    a, b = interactive.edit(img, None, ops), interactive.edit(img, None, ops)
    assert a.mask is not None and b.mask is not None and np.array_equal(a.mask, b.mask)


@pytest.mark.parametrize(
    "op",
    [
        {"op": "click", "mode": "include", "x": W + 5, "y": 10},
        {"op": "box", "x": 0, "y": 0, "width": 1, "height": 50},
        {"op": "brush", "mode": "add", "width": 0, "points": [[1, 1]]},
        {"op": "brush", "mode": "paint", "width": 5, "points": [[1, 1]]},
        {"op": "lasso"},
    ],
)
def test_bad_operations_are_refused(op: dict) -> None:
    with pytest.raises(interactive.EditRefused):
        interactive.validate([op], W, H)


# --- the workflow through the API ------------------------------------------------------


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(data_dir=tmp_path / "data", confirm_auto_isolation=False)
    with TestClient(create_app(settings)) as c:
        yield c


def upload(client: TestClient, img: np.ndarray, name: str) -> int:
    buf = io.BytesIO()
    Image.fromarray(img).save(buf, format="PNG")
    res = client.post("/api/items", files=[("files", (name, buf.getvalue(), "image/png"))])
    assert res.status_code == 200, res.text
    return int(res.json()["created"][0]["id"])


def palette_rgb(item: dict) -> list[np.ndarray]:
    return [
        np.array([int(e["hex"][i : i + 2], 16) for i in (1, 3, 5)])
        for e in item["analysis"]["colour"]["palette"]
    ]


def test_an_unreviewed_mask_is_not_measured_or_counted(client: TestClient) -> None:
    img, _ = outfit()
    item_id = upload(client, img, "outfit.png")
    item = client.get(f"/api/items/{item_id}").json()
    assert item["isolation"]["review"] in ("needs_review", "awaiting_isolation")
    assert item["analysis"]["colour"]["state"] == "waiting"
    sim = client.get("/api/similarity").json()
    reasons = {x["item_id"]: x["reason"] for x in sim["excluded"]}
    assert reasons[item_id] in ("isolation not confirmed", "not isolated")
    st = client.get("/api/experiments/e001/status").json()
    assert st["specimens_measured"] == 0
    # Asking for analysis explicitly is refused too.
    res = client.post(f"/api/items/{item_id}/colour", json={})
    assert res.status_code in (409, 422), res.text


def test_confirmed_garment_pixels_alone_are_measured(client: TestClient) -> None:
    img, _ = outfit()
    item_id = upload(client, img, "outfit.png")
    before = client.get(f"/api/items/{item_id}").json()["isolation"]["current"]
    base = None if before is None or before["status"] != "ok" else before["version"]
    ops = [{"op": "reset"}, *brush_fill(*JACKET)]
    preview = client.post(
        f"/api/items/{item_id}/masks/edit/preview", json={"base_version": base, "ops": ops}
    )
    assert preview.status_code == 200 and preview.headers["content-type"] == "image/png"
    assert int(preview.headers["X-Mask-Pixels"]) > 0
    assert len(client.get(f"/api/items/{item_id}/masks").json()) == (0 if base is None else 1)

    saved = client.post(
        f"/api/items/{item_id}/masks/edit", json={"base_version": base, "ops": ops}
    ).json()
    assert saved["method"] == "segmentation.interactive" and saved["created_by"] == "owner"
    assert saved["confirmed_at"] is None and saved["corrections"]["ops"][0] == {"op": "reset"}
    item = client.get(f"/api/items/{item_id}").json()
    assert item["isolation"]["review"] == "manually_corrected"
    assert item["analysis"]["colour"]["state"] == "waiting"

    v = saved["version"]
    assert client.put(f"/api/items/{item_id}/masks/{v}/confirmation").status_code == 200
    item = client.get(f"/api/items/{item_id}").json()  # the background analysis has run
    assert item["isolation"]["review"] == "analysis_complete"
    assert item["analysis"]["colour"]["state"] == "ok"
    # Every palette colour is the jacket's ground or its rosettes: no wall, face or blue.
    for rgb in palette_rgb(item):
        assert min(np.abs(rgb - TAN).max(), np.abs(rgb - BROWN).max()) <= 12, rgb


def test_a_mask_edit_invalidates_and_confirmation_recomputes(client: TestClient) -> None:
    img, _ = outfit()
    ids = [upload(client, np.roll(img, s, axis=1), f"{s}.png") for s in (0, 7, 13)]
    versions = {}
    for item_id in ids:
        m = client.post(
            f"/api/items/{item_id}/masks/edit",
            json={"base_version": None, "ops": brush_fill(*JACKET)},
        ).json()
        client.put(f"/api/items/{item_id}/masks/{m['version']}/confirmation")
        versions[item_id] = m["version"]
    f = client.get("/api/experiments/e001/findings").json()
    assert f["n_specimens"] == 3
    sim = client.get("/api/similarity").json()
    assert sim["n"] == 3

    # The owner trims the first jacket: a new, unconfirmed version becomes current.
    first = ids[0]
    erase = {"op": "brush", "mode": "erase", "width": 30, "points": [[100, 130], [260, 130]]}
    m2 = client.post(
        f"/api/items/{first}/masks/edit",
        json={"base_version": versions[first], "ops": [erase]},
    ).json()
    item = client.get(f"/api/items/{first}").json()
    assert item["isolation"]["review"] == "manually_corrected"
    st = client.get("/api/experiments/e001/status").json()
    assert st["state"] == "outdated" and st["specimens_measured"] == 2
    assert {"item_id": first, "reason": "isolation not confirmed"} in st["missing_measurements"]
    assert client.get("/api/similarity").json()["n"] == 2

    # Earlier versions and the photograph stay; confirming re-measures and recomputes.
    masks = client.get(f"/api/items/{first}/masks").json()
    assert [m["version"] for m in masks] == [*(x["version"] for x in masks[:-1]), m2["version"]]
    assert client.get(f"/api/items/{first}/files/working").status_code == 200
    client.put(f"/api/items/{first}/masks/{m2['version']}/confirmation")
    item = client.get(f"/api/items/{first}").json()
    assert item["isolation"]["review"] == "analysis_complete"
    f2 = client.get("/api/experiments/e001/findings").json()
    assert f2["n_specimens"] == 3 and f2["snapshot_id"] != f["snapshot_id"]
    assert client.get("/api/experiments/e001/status").json()["state"] != "outdated"


def test_withdrawing_a_confirmation_keeps_the_mask(client: TestClient) -> None:
    img, _ = outfit()
    item_id = upload(client, img, "outfit.png")
    m = client.post(
        f"/api/items/{item_id}/masks/edit",
        json={"base_version": None, "ops": brush_fill(*JACKET)},
    ).json()
    client.put(f"/api/items/{item_id}/masks/{m['version']}/confirmation")
    out = client.delete(f"/api/items/{item_id}/masks/{m['version']}/confirmation").json()
    assert out["confirmed_at"] is None and out["is_current"]
    item = client.get(f"/api/items/{item_id}").json()
    assert item["isolation"]["review"] == "manually_corrected"


def test_a_failed_edit_does_not_replace_the_current_mask(client: TestClient) -> None:
    img, _ = outfit()
    item_id = upload(client, img, "outfit.png")
    m = client.post(
        f"/api/items/{item_id}/masks/edit",
        json={"base_version": None, "ops": brush_fill(*JACKET)},
    ).json()
    bad = client.post(
        f"/api/items/{item_id}/masks/edit",
        json={"base_version": m["version"], "ops": [{"op": "reset"}]},
    ).json()
    assert bad["status"] == "failed"
    item = client.get(f"/api/items/{item_id}").json()
    assert item["isolation"]["current"]["version"] == m["version"]
    res = client.put(f"/api/items/{item_id}/masks/{bad['version']}/confirmation")
    assert res.status_code == 422
    res = client.post(
        f"/api/items/{item_id}/masks/edit",
        json={"ops": [{"op": "click", "mode": "include", "x": 9999, "y": 1}]},
    )
    assert res.status_code == 422 and "outside" in res.json()["detail"]


def test_a_cached_prefix_gives_the_same_mask_as_a_full_recomputation() -> None:
    img, _ = outfit()
    ops = interactive.validate(
        [
            {"op": "box", "x": 65, "y": 105, "width": 230, "height": 270},
            {"op": "click", "mode": "include", "x": 180, "y": 240},
            {"op": "click", "mode": "exclude", "x": 75, "y": 240},
            {"op": "brush", "mode": "erase", "width": 9, "points": [[100, 130], [260, 130]]},
        ],
        W,
        H,
    )
    interactive.clear_cache()
    full = interactive.edit(img, None, ops)
    interactive.clear_cache()
    for i in range(1, len(ops) + 1):  # the editor's sequence of previews
        step = interactive.edit(img, None, ops[:i])
    assert step.mask is not None and full.mask is not None
    assert np.array_equal(step.mask, full.mask) and step.stats == full.stats
    # A cached state is never modified by a later edit that starts from it.
    again = interactive.edit(img, None, ops)
    assert again.mask is not None and np.array_equal(again.mask, full.mask)


def test_a_result_from_an_older_method_version_is_not_called_complete(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from wardrobe_lab.analysis.colour import KMEANS_LAB

    item = upload(client, outfit()[0], "outfit.png")
    client.put(f"/api/items/{item}/masks/1/confirmation")
    assert client.get(f"/api/items/{item}").json()["isolation"]["review"] == "analysis_complete"
    monkeypatch.setattr(KMEANS_LAB, "version", "9.9.9")
    got = client.get(f"/api/items/{item}").json()["isolation"]
    assert got["review"] == "reanalysis_required" and "make remeasure" in got["review_note"]


def test_an_exclude_click_on_skin_spares_a_garment_of_a_similar_colour() -> None:
    from wardrobe_lab.analysis.colour_space import delta_e76, srgb_to_lab

    img, truth = outfit()
    x0, y0, x1, y1 = JACKET
    skin = (196, 150, 112)  # within the exclude threshold of the tan, as skin and fur can be
    lab = srgb_to_lab(np.array([[TAN, skin]], np.uint8))[0]
    assert float(np.ravel(delta_e76(lab[:1], lab[1]))[0]) < (
        interactive.DEFAULT_PARAMS.exclude_region_de
    )
    hand = np.zeros_like(truth)
    hand[y0 + 20 : y0 + 60, x0 + 90 : x0 + 130] = 1  # a hand held over the jacket
    img[hand > 0] = skin
    want = (truth > 0) & (hand == 0)
    ops = interactive.validate(
        [
            *brush_fill(x0, y0, x1, y1),
            {"op": "click", "mode": "include", "x": x0 + 40, "y": y0 + 120},
            {"op": "click", "mode": "exclude", "x": x0 + 110, "y": y0 + 40},
        ],
        W,
        H,
    )
    got = interactive.edit(img, None, ops)
    assert got.mask is not None
    m = got.mask > 0
    assert not (m & (hand > 0)).any()  # the hand is out
    assert iou(m, want) > 0.97  # and the jacket around it stays


def test_a_print_section_is_exactly_the_rectangle_chosen() -> None:
    img, truth = outfit()
    ops = [
        {"op": "box", "x": 10, "y": 10, "width": 300, "height": 400},
        {"op": "area", "x": 120.4, "y": 150, "width": 100, "height": 80},
    ]
    res = interactive.edit(img, truth, interactive.validate(ops, W, H))
    assert res.status == "ok" and res.mask is not None
    want = np.zeros((H, W), np.uint8)
    want[150:230, 120:220] = 1
    assert np.array_equal(res.mask, want)  # earlier operations no longer count
    assert res.stats["assisted_runs"] == 0
    erase = {"op": "brush", "mode": "erase", "width": 10, "points": [[170, 190]]}
    after = interactive.edit(img, None, interactive.validate([*ops, erase], W, H))
    assert after.mask is not None and after.mask[190, 170] == 0 and after.mask[155, 125] == 1
    # Clipped to the photograph; a frame outside it is refused.
    edge = interactive.validate(
        [{"op": "area", "x": 300, "y": 400, "width": 200, "height": 200}], W, H
    )
    assert edge == [{"op": "area", "x": 300, "y": 400, "width": 60, "height": 80}]
    with pytest.raises(interactive.EditRefused, match="area"):
        interactive.validate([{"op": "area", "x": 400, "y": 10, "width": 50, "height": 50}], W, H)


def test_a_confirmed_print_section_is_measured_alone(client: TestClient) -> None:
    img, _ = outfit()
    item_id = upload(client, img, "outfit.png")
    x0, y0, x1, _y1 = JACKET
    ops = [{"op": "area", "x": x0 + 20, "y": y0 + 20, "width": x1 - x0 - 40, "height": 120}]
    saved = client.post(f"/api/items/{item_id}/masks/edit", json={"ops": ops})
    assert saved.status_code == 200, saved.text
    v = saved.json()["version"]
    assert saved.json()["method_version"] == "1.1.0"
    assert client.put(f"/api/items/{item_id}/masks/{v}/confirmation").status_code == 200
    item = client.get(f"/api/items/{item_id}").json()
    assert item["isolation"]["review"] == "analysis_complete"
    assert item["analysis"]["colour"]["state"] == "ok"
    for rgb in palette_rgb(item):
        assert min(np.abs(rgb - TAN).max(), np.abs(rgb - BROWN).max()) <= 12, rgb
