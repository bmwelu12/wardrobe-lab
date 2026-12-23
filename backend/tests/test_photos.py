"""M14: several photographs per specimen. The aggregation rule against hand-computed
values, per-photograph isolation and review, and the photographs API."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.fixtures import scenes as S
from tests.test_masks_api import png, upload_scene
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app
from wardrobe_lab.services import similarity, views
from wardrobe_lab.storage.models import Item, Photo

# --- aggregation rule, by hand ------------------------------------------------------------


def cluster(count: int, lab: tuple[float, float, float], hx: str, total: int) -> dict[str, Any]:
    return {"pixel_count": count, "lab": list(lab), "hex": hx, "share": count / total}


def test_one_photograph_passes_through_unchanged() -> None:
    a = {"clusters": [cluster(600, (50, 10, 20), "#a", 1000), cluster(400, (20, 0, 0), "#b", 1000)]}
    palette, hexes = similarity.aggregate_palette([a])
    assert palette == similarity.palette_of(a) and hexes == ("#a", "#b")


def test_aggregate_palette_against_hand_computed_values() -> None:
    # Front: 600 px of (50, 10, 20) and 400 px of (20, 0, 0).
    # Back: 300 px of (51, 10, 20) (ΔE00 ≈ 0.9 from the front's first colour: pooled) and
    # 100 px of (80, −20, 30) (far from both: a colour of its own).
    front = {
        "clusters": [cluster(600, (50, 10, 20), "#f1", 1000), cluster(400, (20, 0, 0), "#f2", 1000)]
    }
    back = {
        "clusters": [
            cluster(300, (51, 10, 20), "#b1", 400),
            cluster(100, (80, -20, 30), "#b2", 400),
        ]
    }
    palette, hexes = similarity.aggregate_palette([front, back])
    # Shares by pixel count over all 1400 px: 900, 400, 100.
    assert [round(s, 6) for _, s in palette] == [
        round(900 / 1400, 6),
        round(400 / 1400, 6),
        round(100 / 1400, 6),
    ]
    # The pooled centre is the pixel-weighted mean: L = (50·600 + 51·300) ÷ 900.
    assert palette[0][0] == pytest.approx(((50 * 600 + 51 * 300) / 900, 10, 20))
    assert palette[1][0] == (20, 0, 0) and palette[2][0] == (80, -20, 30)
    # A single cluster keeps its hex; a pooled colour gets the hex of its new centre.
    assert hexes[1:] == ("#f2", "#b2") and hexes[0].startswith("#") and hexes[0] != "#f1"


def test_clusters_of_one_photograph_are_never_pooled() -> None:
    # Two colours of the front 1 ΔE00 apart: the colour method kept them apart, so the
    # aggregate does too, even though both are within POOL_DELTA_E00 of the back's colour.
    front = {
        "clusters": [
            cluster(500, (50, 10, 20), "#f1", 1000),
            cluster(500, (51, 10, 20), "#f2", 1000),
        ]
    }
    back = {"clusters": [cluster(200, (50.5, 10, 20), "#b1", 200)]}
    palette, _ = similarity.aggregate_palette([front, back])
    assert len(palette) == 2
    assert sorted(round(s, 6) for _, s in palette) == [round(500 / 1200, 6), round(700 / 1200, 6)]


def test_pool_threshold_is_the_shared_colour_threshold() -> None:
    assert similarity.POOL_DELTA_E00 == similarity.SHARED_DELTA_E00


# --- through the API ------------------------------------------------------------------------


def scene_png(scene: S.Scene) -> bytes:
    return png(scene.pixels)


def detail_scene() -> S.Scene:
    return S.leopard_coat_detail()


def add_photo(client: TestClient, item_id: int, data: bytes, kind: str, name: str) -> Any:
    return client.post(
        f"/api/items/{item_id}/photos",
        files={"file": (name, data, "image/png")},
        data={"kind": kind},
    )


def load_item(client: TestClient, item_id: int) -> Item:
    session = client.app.state.session_factory()  # type: ignore[attr-defined]
    item = session.get(Item, item_id)
    assert item is not None
    return item


@pytest.fixture(scope="module")
def coat(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, int]]:
    settings = Settings(data_dir=Path(tmp_path_factory.mktemp("photos")) / "data")
    with TestClient(create_app(settings)) as client:
        item_id = upload_scene(client, S.scenes()[0], "front.png")["id"]
        yield client, item_id


def test_a_detail_photo_changes_texture_but_not_palette(coat: tuple[TestClient, int]) -> None:
    client, item_id = coat
    before = similarity.specimen_of(load_item(client, item_id))
    assert isinstance(before, similarity.Specimen) and before.print_photo is None
    got = add_photo(client, item_id, scene_png(detail_scene()), "detail", "detail.png")
    assert got.status_code == 201, got.text
    detail_id = next(p["id"] for p in got.json()["photos"] if p["kind"] == "detail")
    item = client.get(f"/api/items/{item_id}").json()  # the background run has finished
    detail = next(p for p in item["photos"] if p["id"] == detail_id)
    assert detail["isolation"]["review"] == "analysis_complete"
    after = similarity.specimen_of(load_item(client, item_id))
    assert isinstance(after, similarity.Specimen)
    # Palette: still the front alone, to the last digit.
    assert after.palette == before.palette and after.hexes == before.hexes
    assert after.colour_results == before.colour_results
    # Texture: from the detail now, and it differs (the print is twice as large).
    assert after.print_photo == detail_id and after.texture_result != before.texture_result
    assert after.texture["print_scale"] != before.texture["print_scale"]
    agg = item["aggregate"]
    assert agg["state"] == "ok" and agg["print_photo_id"] == detail_id
    assert agg["colour_photo_ids"] == [item["primary_photo_id"]]
    assert agg["rule"] == views.RULE and agg["kind"] == "measured"
    # The top-level fields still describe the primary photograph.
    assert item["isolation"]["current"]["files"]["cutout"].endswith("/files/cutout")
    assert "?photo=" in detail["isolation"]["current"]["files"]["cutout"]


def test_a_back_photo_is_pooled_into_the_palette_by_area(coat: tuple[TestClient, int]) -> None:
    client, item_id = coat
    back_scene = S.scenes()[3]  # the same leopard coat on a grey backdrop
    got = add_photo(client, item_id, scene_png(back_scene), "back", "back.png")
    assert got.status_code == 201, got.text
    item = client.get(f"/api/items/{item_id}").json()
    back_id = next(p["id"] for p in item["photos"] if p["kind"] == "back")
    spec = similarity.specimen_of(load_item(client, item_id))
    assert isinstance(spec, similarity.Specimen)
    assert spec.colour_photos == (item["primary_photo_id"], back_id)
    db_item = load_item(client, item_id)
    values = [p.current_result(similarity.COLOUR).values for p in views.colour_photos(db_item)]
    assert spec.palette == similarity.aggregate_palette(values)[0]  # type: ignore[arg-type]
    assert sum(s for _, s in spec.palette) == pytest.approx(1.0)
    shares = [e["share"] for e in item["aggregate"]["palette"]]
    assert shares == sorted(shares, reverse=True) and sum(shares) == pytest.approx(1.0, abs=1e-3)
    assert item["aggregate"]["colour_photo_ids"] == [item["primary_photo_id"], back_id]


def test_duplicate_photograph_is_refused(coat: tuple[TestClient, int]) -> None:
    client, item_id = coat
    got = add_photo(client, item_id, scene_png(S.scenes()[0]), "back", "again.png")
    assert got.status_code == 409 and "No. 001" in got.json()["detail"]


def test_kind_and_primary_are_recorded_by_the_owner(coat: tuple[TestClient, int]) -> None:
    client, item_id = coat
    item = client.get(f"/api/items/{item_id}").json()
    back = next(p for p in item["photos"] if p["kind"] == "back")
    res = client.patch(f"/api/photos/{back['id']}", json={"is_primary": True})
    assert res.status_code == 200
    out = res.json()
    assert out["primary_photo_id"] == back["id"] and out["photos"][0]["id"] == back["id"]
    assert [p["is_primary"] for p in out["photos"]].count(True) == 1
    # Back to the original front as primary.
    front_id = item["primary_photo_id"]
    assert client.patch(f"/api/photos/{front_id}", json={"is_primary": True}).status_code == 200
    res = client.patch(f"/api/photos/{back['id']}", json={"kind": "detail"})
    assert next(p for p in res.json()["photos"] if p["id"] == back["id"])["kind"] == "detail"
    assert client.patch(f"/api/photos/{back['id']}", json={"kind": "side"}).status_code == 422
    client.patch(f"/api/photos/{back['id']}", json={"kind": "back"})


def test_deleting_photographs(coat: tuple[TestClient, int]) -> None:
    client, item_id = coat
    item = client.get(f"/api/items/{item_id}").json()
    data_dir = client.app.state.settings.data_dir  # type: ignore[attr-defined]
    detail = next(p for p in item["photos"] if p["kind"] == "detail")
    folder = Path(data_dir) / "items" / str(item_id) / "photos" / str(detail["id"])
    assert folder.is_dir()
    res = client.delete(f"/api/photos/{detail['id']}")
    assert res.status_code == 200 and not folder.exists()
    assert detail["id"] not in [p["id"] for p in res.json()["photos"]]
    # The primary goes: the oldest remaining photograph becomes primary.
    primary = res.json()["primary_photo_id"]
    res = client.delete(f"/api/photos/{primary}")
    assert res.status_code == 200
    only = res.json()
    assert len(only["photos"]) == 1 and only["photos"][0]["is_primary"]
    assert client.delete(f"/api/photos/{only['primary_photo_id']}").status_code == 409
    assert client.delete("/api/photos/9999").status_code == 404


# --- per-photograph review -------------------------------------------------------------------


def test_each_photograph_is_reviewed_on_its_own(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", confirm_auto_isolation=False)
    with TestClient(create_app(settings)) as client:
        item_id = upload_scene(client, S.scenes()[0], "front.png")["id"]
        item = client.get(f"/api/items/{item_id}").json()
        front = item["primary_photo_id"]
        version = item["isolation"]["current"]["version"]
        assert client.put(f"/api/items/{item_id}/masks/{version}/confirmation").status_code == 200
        item = client.get(f"/api/items/{item_id}").json()
        assert item["review"] == {
            "state": "analysis_complete",
            "photo_id": front,
            "photos_to_review": 0,
        }
        got = add_photo(client, item_id, scene_png(detail_scene()), "detail", "d.png")
        detail = next(p["id"] for p in got.json()["photos"] if p["kind"] == "detail")
        item = client.get(f"/api/items/{item_id}").json()
        # The new photograph needs review; the specimen says so and names it, and the
        # aggregate waits for it instead of falling back to the front.
        assert item["review"] == {
            "state": "needs_review",
            "photo_id": detail,
            "photos_to_review": 1,
        }
        assert item["isolation"]["review"] == "analysis_complete"  # the primary is fine
        agg = item["aggregate"]
        assert agg["state"] == "waiting" and agg["print_photo_id"] == detail
        assert agg["reason"].startswith(f"detail photograph {detail}: isolation not confirmed")
        # Confirm the detail's mask through ?photo=.
        d = next(p for p in item["photos"] if p["id"] == detail)
        v = d["isolation"]["current"]["version"]
        res = client.put(f"/api/items/{item_id}/masks/{v}/confirmation?photo={detail}")
        assert res.status_code == 200 and res.json()["confirmed_at"] is not None
        item = client.get(f"/api/items/{item_id}").json()
        assert item["review"]["photos_to_review"] == 0
        assert item["aggregate"]["state"] == "ok"
        # Edits go to the photograph named too.
        ops = [{"op": "box", "x": 40, "y": 40, "width": 560, "height": 860}]
        res = client.post(f"/api/items/{item_id}/masks/edit?photo={detail}", json={"ops": ops})
        assert res.status_code == 200, res.text
        item = client.get(f"/api/items/{item_id}").json()
        d = next(p for p in item["photos"] if p["id"] == detail)
        assert d["isolation"]["current"]["created_by"] == "owner"
        assert item["isolation"]["current"]["created_by"] == "auto"
        assert item["review"] == {
            "state": "manually_corrected",
            "photo_id": detail,
            "photos_to_review": 1,
        }


def test_a_first_measurement_in_progress_reads_confirmed(tmp_path: Path) -> None:
    """Colour done, print and texture not yet run on a photograph never measured before:
    measuring is under way ("confirmed"), nothing needs re-analysis."""
    from wardrobe_lab.services import isolation

    settings = Settings(data_dir=tmp_path / "data")
    with TestClient(create_app(settings)) as client:
        item_id = upload_scene(client, S.scenes()[0], "front.png")["id"]
        session = client.app.state.session_factory()  # type: ignore[attr-defined]
        item = session.get(Item, item_id)
        assert item is not None
        photo = item.primary_photo
        assert isolation.review_state(photo) == "analysis_complete"
        for r in list(photo.results):
            if r.analyzer != similarity.COLOUR:
                session.delete(r)
        session.commit()
        session.refresh(photo)
        assert isolation.review_state(photo) == "confirmed"
        # A current result from an older mask, by contrast, does need re-analysis.
        colour = photo.current_result(similarity.COLOUR)
        assert colour is not None
        isolation.run_auto(session, client.app.state.store, photo)  # type: ignore[attr-defined]
        new = photo.current_mask
        assert new is not None and new.id != colour.mask_id
        isolation.confirm(session, photo, new.version)
        assert isolation.review_state(photo) == "reanalysis_required"


def test_a_studio_scene_shows_the_photograph_chosen(tmp_path: Path) -> None:
    from tests.test_studio_api import add, board

    with TestClient(create_app(Settings(data_dir=tmp_path / "data"))) as client:
        item = upload_scene(client, S.scenes()[0], "front.png")
        got = add_photo(client, item["id"], scene_png(detail_scene()), "detail", "d.png")
        detail = next(p["id"] for p in got.json()["photos"] if p["kind"] == "detail")
        b = board(client)
        scene = add(client, b["id"], "specimen", item["id"])
        assert scene["bindings"]["photo"] == item["primary_photo_id"]
        assert scene["data"]["photo"] == {
            "id": item["primary_photo_id"],
            "kind": "front",
            "primary": True,
        }
        res = client.put(f"/api/studio/scenes/{scene['id']}/photo", json={"photo_id": detail})
        assert res.status_code == 200, res.text
        out = res.json()
        assert out["status"] == "ok", out["issues"]
        assert out["bindings"]["photo"] == detail
        assert out["data"]["photo"] == {"id": detail, "kind": "detail", "primary": False}
        assert "?photo=" in out["data"]["mask"]["cutout"]
        bad = client.put(f"/api/studio/scenes/{scene['id']}/photo", json={"photo_id": 9999})
        assert bad.status_code == 422
        # Removing the photograph a scene shows breaks the scene, with the reason.
        client.delete(f"/api/photos/{detail}")
        again = client.get(f"/api/studio/storyboards/{b['id']}").json()["scenes"][0]
        assert again["status"] == "broken"
        assert any("has been deleted" in i["message"] for i in again["issues"])


def test_a_photo_deleted_during_background_isolation_is_skipped(tmp_path: Path) -> None:
    """Replacing a photograph deletes the old one while the background run may still be on it:
    that photograph is skipped and cleaned up, and the replacement is still isolated."""
    from wardrobe_lab.services import isolation

    with TestClient(create_app(Settings(data_dir=tmp_path / "data"))) as client:
        state = client.app.state  # type: ignore[attr-defined]
        item_id = upload_scene(client, S.scenes()[0], "front.png")["id"]
        added = add_photo(client, item_id, scene_png(detail_scene()), "front", "new.png").json()
        old, new = (p["id"] for p in sorted(added["photos"], key=lambda p: p["id"]))
        session = state.session_factory()
        for pid in (old, new):  # both waiting for isolation again
            photo = session.get(Photo, pid)
            assert photo is not None
            for m in list(photo.masks):
                session.delete(m)
        session.commit()
        old_dir = state.store.photo_dir(session.get(Photo, old))

        def delete_then_isolate(photo: Photo) -> bool:
            if photo.id == old:  # the owner removes it just as the run reaches it
                assert client.delete(f"/api/photos/{old}").status_code == 200
            isolation.run_auto(session, state.store, photo)
            return True

        done = isolation.for_each_photo(
            state.session_factory, state.store, session, [old, new], delete_then_isolate
        )
        assert done == 1
        item = client.get(f"/api/items/{item_id}").json()
        assert [p["id"] for p in item["photos"]] == [new]
        assert item["isolation"]["state"] == "ok"
        assert not any(old_dir.glob("masks/*")) and not (old_dir / "working.png").exists()

        def broken(photo: Photo) -> bool:
            raise RuntimeError("a real failure")

        with pytest.raises(RuntimeError):  # other failures are not hidden
            isolation.for_each_photo(state.session_factory, state.store, session, [new], broken)
