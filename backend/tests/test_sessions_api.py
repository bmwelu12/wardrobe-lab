"""Photo sessions, grey cards and corrected measurements, end to end through the API.

The colour test is the point of M13: the same print photographed under a warm cast, then
corrected with a grey card in the frame, must measure close to the print photographed in
neutral light. Thresholds were fixed before the first run.
"""

import io
from datetime import date

import numpy as np
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import select

from tests.fixtures import scenes as S
from wardrobe_lab.analysis import correction
from wardrobe_lab.analysis.colour_space import delta_e00
from wardrobe_lab.services.sessions import capture_date

GREY = 119  # sRGB of L* 50 (18 % grey)
CARD = (12, 12, 72, 72)  # x, y, w, h on the 768 x 1024 scene
WARM = (1.05, 0.80, 0.50)


def with_card(pixels: np.ndarray, cast: tuple[float, float, float] | None) -> np.ndarray:
    img = pixels.copy()
    x, y, w, h = CARD
    img[y : y + h, x : x + w] = GREY
    if cast is not None:
        img = correction.to_srgb8(correction.to_linear(img) * np.array(cast))
    return img


def jpeg(pixels: np.ndarray, taken: str | None = None) -> bytes:
    exif = Image.Exif()
    if taken is not None:
        exif.get_ifd(0x8769)[36867] = taken
    buf = io.BytesIO()
    Image.fromarray(pixels).save(buf, format="JPEG", quality=95, exif=exif.tobytes())
    return buf.getvalue()


def png(pixels: np.ndarray) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(pixels).save(buf, format="PNG")
    return buf.getvalue()


def upload(client: TestClient, data: bytes, name: str) -> int:
    kind = "image/jpeg" if name.endswith(".jpg") else "image/png"
    res = client.post("/api/items", files=[("files", (name, data, kind))])
    assert res.status_code == 200, res.text
    return int(res.json()["created"][0]["id"])


def pid(client: TestClient, item_id: int) -> int:
    """The id of a specimen's primary photograph."""
    return int(client.get(f"/api/items/{item_id}").json()["primary_photo_id"])


def ref(client: TestClient, item_id: int) -> dict:
    return {"photo_id": pid(client, item_id), "item_id": item_id, "kind": "front"}


def colour(client: TestClient, item_id: int) -> dict:
    res = client.get(f"/api/items/{item_id}/colour")
    assert res.status_code == 200, res.text
    return res.json()


def worst_cluster_de(result: dict, ref: dict) -> float:
    """Largest ΔE00 between matching clusters (same order: role, then share) of two results."""
    a, b = result["values"]["clusters"], ref["values"]["clusters"]
    assert [c["role"] for c in a] == [c["role"] for c in b]
    la = np.array([c["lab"] for c in a])
    lb = np.array([c["lab"] for c in b])
    return float(delta_e00(la, lb).max())


# --- capture dates ----------------------------------------------------------------------


def test_capture_date_is_the_day_only() -> None:
    px = np.full((40, 40, 3), 128, np.uint8)
    assert capture_date(jpeg(px, "2026:03:14 18:22:05")) == date(2026, 3, 14)
    assert capture_date(jpeg(px)) is None
    assert capture_date(png(px)) is None
    assert capture_date(b"not an image") is None
    assert capture_date(jpeg(px, "garbage")) is None


def test_suggestions_group_by_capture_date(client: TestClient) -> None:
    px = S.scenes()[0].pixels
    a = upload(client, jpeg(px, "2026:03:14 10:00:00"), "a.jpg")
    b = upload(client, jpeg(px, "2026:03:14 17:30:00"), "b.jpg")
    c = upload(client, jpeg(px, "2026:04:02 09:00:00"), "c.jpg")
    d = upload(client, png(px), "d.png")
    res = client.get("/api/sessions/suggestions").json()
    assert res == {
        "groups": [
            {"captured_on": "2026-03-14", "photos": [ref(client, a), ref(client, b)]},
            {"captured_on": "2026-04-02", "photos": [ref(client, c)]},
        ],
        "undated": [ref(client, d)],
    }
    client.post(
        "/api/sessions", json={"name": "March", "photo_ids": [pid(client, a), pid(client, b)]}
    )
    res = client.get("/api/sessions/suggestions").json()
    assert [[p["item_id"] for p in g["photos"]] for g in res["groups"]] == [[c]]


# --- sessions and cards -----------------------------------------------------------------


def test_grey_card_corrects_a_warm_cast(client: TestClient) -> None:
    scene = S.scenes()[0]
    neutral = upload(client, png(with_card(scene.pixels, None)), "neutral.png")
    warm = upload(client, png(with_card(scene.pixels, WARM)), "warm.png")
    ref = colour(client, neutral)
    before = colour(client, warm)
    assert before["provenance"]["basis"] == {
        "kind": "as_photographed",
        "label": "as photographed",
        "session_id": None,
        "session_name": None,
        "card_id": None,
        "card_version": None,
        "correction_id": None,
        "gains": None,
        "clipped_share": None,
    }
    de_before = worst_cluster_de(before, ref)

    ps = client.post(
        "/api/sessions", json={"name": "Hall, evening", "photo_ids": [pid(client, warm)]}
    )
    assert ps.status_code == 201, ps.text
    sid = ps.json()["id"]
    x, y, w, h = CARD
    res = client.post(
        f"/api/sessions/{sid}/card",
        json={"photo_id": pid(client, warm), "rect": {"x": x, "y": y, "w": w, "h": h}},
    )
    assert res.status_code == 200, res.text
    card = res.json()["current_card"]
    assert card["status"] == "ok" and card["version"] == 1
    assert card["method"] == "colour.correction" and card["method_version"] == "1.0.0"
    gains = card["values"]["gains"]
    assert gains[2] > gains[1] > gains[0]  # a warm cast needs more blue than red
    assert client.get(card["file"]).status_code == 200
    assert client.get(f"/api/items/{warm}/corrected").status_code == 200

    after = colour(client, warm)  # measured again in the background
    basis = after["provenance"]["basis"]
    assert basis["kind"] == "corrected" and basis["card_version"] == 1
    assert basis["label"] == "colour-corrected (session Hall, evening, card v1, No. 002)"
    assert after["provenance"]["mask_version"] == before["provenance"]["mask_version"]
    de_after = worst_cluster_de(after, ref)
    assert de_before > 5  # the cast is plainly visible
    assert de_after < 2.5, (de_before, de_after)


def test_refused_card_keeps_the_previous_one(client: TestClient) -> None:
    scene = S.scenes()[0]
    item = upload(client, png(with_card(scene.pixels, WARM)), "warm.png")
    sid = client.post("/api/sessions", json={"name": "s", "photo_ids": [pid(client, item)]}).json()[
        "id"
    ]
    x, y, w, h = CARD
    ok = client.post(
        f"/api/sessions/{sid}/card",
        json={"photo_id": pid(client, item), "rect": {"x": x, "y": y, "w": w, "h": h}},
    ).json()
    corrected_id = colour(client, item)["id"]
    # On the leopard print: not uniform, refused.
    res = client.post(
        f"/api/sessions/{sid}/card",
        json={"photo_id": pid(client, item), "rect": {"x": 300, "y": 400, "w": 120, "h": 120}},
    )
    assert res.status_code == 200
    body = res.json()
    refused = body["cards"][-1]
    assert refused["status"] == "refused" and refused["version"] == 2
    assert refused["values"] is None and refused["refusal_reason"]
    assert body["current_card"]["version"] == ok["current_card"]["version"] == 1
    assert colour(client, item)["id"] == corrected_id  # nothing measured again


def test_leaving_the_session_goes_back_to_as_photographed(client: TestClient) -> None:
    scene = S.scenes()[0]
    item = upload(client, png(with_card(scene.pixels, WARM)), "warm.png")
    sid = client.post("/api/sessions", json={"name": "s", "photo_ids": [pid(client, item)]}).json()[
        "id"
    ]
    x, y, w, h = CARD
    client.post(
        f"/api/sessions/{sid}/card",
        json={"photo_id": pid(client, item), "rect": {"x": x, "y": y, "w": w, "h": h}},
    )
    assert colour(client, item)["provenance"]["basis"]["kind"] == "corrected"
    res = client.patch(f"/api/sessions/{sid}", json={"remove": [pid(client, item)]})
    assert res.status_code == 200 and res.json()["item_ids"] == []
    assert colour(client, item)["provenance"]["basis"]["kind"] == "as_photographed"
    assert client.get(f"/api/items/{item}/corrected").status_code == 404
    # The card was measured with: the session cannot be deleted.
    assert client.delete(f"/api/sessions/{sid}").status_code == 409


def test_card_from_a_separate_photograph(client: TestClient) -> None:
    scene = S.scenes()[0]
    item = upload(client, png(with_card(scene.pixels, WARM)), "warm.png")
    sid = client.post("/api/sessions", json={"name": "s", "photo_ids": [pid(client, item)]}).json()[
        "id"
    ]
    card_px = correction.to_srgb8(
        correction.to_linear(np.full((300, 400, 3), GREY, np.uint8)) * np.array(WARM)
    )
    res = client.post(
        f"/api/sessions/{sid}/card/upload",
        files={"file": ("card.png", png(card_px), "image/png")},
        data={"x": "100", "y": "75", "w": "200", "h": "150"},
    )
    assert res.status_code == 200, res.text
    card = res.json()["current_card"]
    assert card["source"] == "upload" and card["source_item_id"] is None
    assert colour(client, item)["provenance"]["basis"]["label"] == (
        "colour-corrected (session s, card v1, card photo)"
    )


def test_session_validation(client: TestClient) -> None:
    assert client.get("/api/sessions/9").status_code == 404
    res = client.post("/api/sessions", json={"name": "s", "photo_ids": [99]})
    assert res.status_code == 422 and "no photograph 99" in res.json()["detail"]
    sid = client.post("/api/sessions", json={"name": "empty"}).json()["id"]
    item = upload(client, png(S.scenes()[0].pixels), "x.png")
    res = client.post(
        f"/api/sessions/{sid}/card",
        json={"photo_id": pid(client, item), "rect": {"x": 0, "y": 0, "w": 9, "h": 9}},
    )
    assert res.status_code == 422 and "not in this session" in res.json()["detail"]
    assert client.delete(f"/api/sessions/{sid}").status_code == 204
    assert client.get("/api/sessions").json() == []


def test_reproduce_checks_card_correction_and_corrected_results(client: TestClient) -> None:
    from wardrobe_lab.services.reproduce import reproduce
    from wardrobe_lab.storage.models import SessionCard

    scene = S.scenes()[0]
    item = upload(client, png(with_card(scene.pixels, WARM)), "warm.png")
    sid = client.post("/api/sessions", json={"name": "s", "photo_ids": [pid(client, item)]}).json()[
        "id"
    ]
    x, y, w, h = CARD
    client.post(
        f"/api/sessions/{sid}/card",
        json={"photo_id": pid(client, item), "rect": {"x": x, "y": y, "w": w, "h": h}},
    )
    colour(client, item)
    state = client.app.state  # type: ignore[attr-defined]
    with state.session_factory() as db:
        report = reproduce(db, state.store, working_long_side=1024)
        steps = {c.step for c in report.checks}
        assert {"colour.correction", "colour.kmeans_lab"} <= steps
        assert report.ok, report.text(verbose=True)
        assert report.count("same") == len(report.checks)
        # Tamper with the stored gains: the card check and the corrected image both differ.
        card = db.scalars(select(SessionCard)).one()
        card.values = {**card.values, "gains": [1.0, 1.0, 1.0]}
        db.commit()
        report = reproduce(db, state.store, working_long_side=1024)
        bad = [c for c in report.checks if c.outcome == "differs"]
        assert {c.step for c in bad} == {"colour.correction"}
        assert len(bad) == 2


def test_similarity_and_findings_say_when_bases_are_mixed(client: TestClient) -> None:
    ids = [
        upload(client, png(with_card(sc.pixels, WARM if k == 0 else None)), f"{k}.png")
        for k, sc in enumerate(S.scenes()[:3])
    ]
    before = client.get("/api/similarity").json()
    assert before["basis"]["mixed"] is False and before["basis"]["note"] is None
    sid = client.post(
        "/api/sessions", json={"name": "s", "photo_ids": [pid(client, ids[0])]}
    ).json()["id"]
    x, y, w, h = CARD
    client.post(
        f"/api/sessions/{sid}/card",
        json={"photo_id": pid(client, ids[0]), "rect": {"x": x, "y": y, "w": w, "h": h}},
    )
    colour(client, ids[0])
    after = client.get("/api/similarity").json()
    assert after["basis"]["corrected"] == [ids[0]]
    assert after["basis"]["as_photographed"] == ids[1:]
    assert after["basis"]["note"].startswith("Mixed bases: 1 of 3 photographs")
    findings = client.get("/api/experiments/e001/findings").json()
    assert findings["basis"]["mixed"] is True
