"""Storyboards for video: timing, transitions, your footage, voiceover, versions, the default
Experiment 001 board, and MP4 renders checked with ffmpeg's own report."""

import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from tests.fixtures import media as M
from tests.fixtures import scenes as S
from tests.test_masks_api import upload_scene
from tests.test_studio_media import upload
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app
from wardrobe_lab.services.media import probe

RECORDS = [
    {"type": "garment", "category": "coat", "print_family": "leopard"},
    {"type": "accessory", "category": "scarf", "print_family": "zebra"},
    {"type": "bag", "category": "tote", "print_family": "leopard"},
    {"type": "garment", "category": "coat", "print_family": "leopard"},
    {"type": "accessory", "category": "scarf", "print_family": "none"},
]


def new_board(client: TestClient, title: str = "cut") -> dict:
    res = client.post("/api/studio/storyboards", json={"title": title})
    assert res.status_code == 201, res.text
    return res.json()


def add(client: TestClient, board_id: int, template: str, **kw: object) -> dict:
    res = client.post(
        f"/api/studio/storyboards/{board_id}/scenes", json={"template": template, **kw}
    )
    assert res.status_code == 201, res.text
    return res.json()


def patch(client: TestClient, scene_id: int, **kw: object) -> dict:
    res = client.patch(f"/api/studio/scenes/{scene_id}", json=kw)
    assert res.status_code == 200, res.text
    return res.json()


def get(client: TestClient, board_id: int) -> dict:
    return client.get(f"/api/studio/storyboards/{board_id}").json()


# --- timing ---------------------------------------------------------------------------


def test_timeline_frames_transitions_and_length_note(client: TestClient) -> None:
    b = new_board(client)
    for _ in range(3):
        b = add(client, b["id"], "closing")
    s1, s2, s3 = b["scenes"]
    patch(client, s1["id"], duration_ms=4000)
    patch(client, s2["id"], duration_ms=600, transition="dissolve")  # short: capped at 9 frames
    patch(client, s3["id"], duration_ms=10000, transition="wipe")
    tl = get(client, b["id"])["timeline"]
    assert tl["fps"] == 30
    rows = [(r["start_frame"], r["frames"], r["transition_frames"]) for r in tl["scenes"]]
    # Dissolve into a 0.6 s scene: min(12, 120 // 2, 18 // 2) = 9 frames of overlap.
    # Wipe into the third: min(12, 18 // 2, 300 // 2) = 9.
    assert rows == [(0, 120, 0), (111, 18, 9), (120, 300, 9)]
    assert tl["total_frames"] == 420 and tl["total_ms"] == 14000
    assert tl["length_note"] == (
        "the board runs 14.0 s; Reels and TikToks in this series run 30–60 s"
    )


def test_duration_steps_and_transition_values(client: TestClient) -> None:
    b = add(client, new_board(client)["id"], "closing")
    sid = b["scenes"][0]["id"]
    for bad in ({"duration_ms": 450}, {"duration_ms": 1250}, {"transition": "spin"}):
        assert client.patch(f"/api/studio/scenes/{sid}", json=bad).status_code == 422, bad
    assert patch(client, sid, duration_ms=1300)["duration_ms"] == 1300


def test_every_change_raises_the_board_version_and_duplicate_copies_it(
    client: TestClient,
) -> None:
    b = new_board(client)
    assert b["version"] == 1
    b = add(client, b["id"], "title")
    b = add(client, b["id"], "closing")
    assert b["version"] == 3
    patch(client, b["scenes"][1]["id"], transition="dissolve")
    client.patch(f"/api/studio/storyboards/{b['id']}", json={"ground": "espresso"})
    ids = [s["id"] for s in get(client, b["id"])["scenes"]]
    client.put(f"/api/studio/storyboards/{b['id']}/order", json={"scene_ids": ids[::-1]})
    after = get(client, b["id"])
    assert after["version"] == 6
    res = client.post(f"/api/studio/storyboards/{b['id']}/duplicate")
    assert res.status_code == 201
    dup = res.json()
    assert dup["id"] != b["id"] and dup["title"] == "cut (copy)" and dup["version"] == 1
    assert dup["ground"] == "espresso"
    assert [(s["template"], s["transition"], s["bindings"]) for s in dup["scenes"]] == [
        (s["template"], s["transition"], s["bindings"]) for s in after["scenes"]
    ]
    # The copy is independent.
    patch(client, dup["scenes"][0]["id"], duration_ms=2000)
    assert get(client, b["id"])["scenes"][0]["duration_ms"] == 4000


# --- your footage ---------------------------------------------------------------------


def test_footage_placeholder_clip_trim_and_template_over_clip(
    client: TestClient, tmp_path: Path
) -> None:
    clip = upload(client, M.clip(tmp_path / "c", seconds=3), "c.mov")
    b = add(client, new_board(client)["id"], "footage")
    s = b["scenes"][0]
    assert s["status"] == "missing" and s["text"] == {"caption": ""}
    s = patch(client, s["id"], media_id=clip["id"])
    assert s["status"] == "ok" and s["data"]["media"]["urls"]["proxy"].endswith("/proxy")
    s = patch(client, s["id"], trim_in_ms=500, trim_out_ms=2500)
    assert (s["trim_in_ms"], s["trim_out_ms"]) == (500, 2500)
    # A 2 s window in a 4 s scene: the last frame is held, and the scene says so.
    assert any("last frame is held" in i["message"] for i in s["issues"])
    for bad in ({"trim_in_ms": 2600}, {"trim_out_ms": 9000}, {"trim_in_ms": 2450}):
        assert client.patch(f"/api/studio/scenes/{s['id']}", json=bad).status_code == 422, bad
    # Clearing the out point plays to the clip's end.
    assert patch(client, s["id"], trim_out_ms=None)["trim_out_ms"] is None
    # A template over your clip: the title card with the clip as backdrop.
    b = add(client, b["id"], "title", media_id=clip["id"])
    t = b["scenes"][-1]
    assert t["status"] == "ok" and t["media_id"] == clip["id"]
    assert {x["label"] for x in t["sources"]} >= {"Your clip"}
    # Audio is not a scene.
    vo = upload(client, M.tone(tmp_path / "vo"), "vo.wav")
    assert (
        client.patch(f"/api/studio/scenes/{t['id']}", json={"media_id": vo["id"]}).status_code
        == 422
    )
    # Removing the backdrop.
    assert patch(client, t["id"], media_id=None)["media_id"] is None


def test_voiceover_on_the_board(client: TestClient, tmp_path: Path) -> None:
    b = new_board(client)
    vo = upload(client, M.tone(tmp_path / "vo"), "vo.wav")
    photo = upload(client, M.photo_with_gps(), "p.jpg")
    url = f"/api/studio/storyboards/{b['id']}"
    assert client.patch(url, json={"voiceover_id": photo["id"]}).status_code == 422
    b = client.patch(
        url, json={"voiceover_id": vo["id"], "voiceover_offset_ms": 1500, "voiceover_volume": 0.8}
    ).json()
    assert b["voiceover"]["media"]["id"] == vo["id"]
    assert (b["voiceover"]["offset_ms"], b["voiceover"]["volume"]) == (1500, 0.8)
    assert client.patch(url, json={"voiceover_volume": 3}).status_code == 422
    assert client.patch(url, json={"voiceover_id": None}).json()["voiceover"] is None


# --- the default Experiment 001 board -------------------------------------------------


@pytest.fixture(scope="module")
def lab(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[TestClient, list[int]]]:
    settings = Settings(data_dir=Path(tmp_path_factory.mktemp("m10")) / "data")
    with TestClient(create_app(settings)) as client:
        ids = [upload_scene(client, sc, f"{i}.png")["id"] for i, sc in enumerate(S.scenes())]
        yield client, ids


def test_default_board_from_a_fixture_collection(lab: tuple[TestClient, list[int]]) -> None:
    client, ids = lab
    res = client.post("/api/studio/storyboards/default?experiment=e001")
    assert res.status_code == 201, res.text
    b = res.json()
    assert b["title"] == "Experiment 001 · Can you quantify an obsession?"
    assert [s["template"] for s in b["scenes"]] == [
        "footage",  # opening hook
        "title",  # collection intro
        "footage",  # data collection
        "specimen",  # computational analysis
        "colour",  # colour extraction
        "pattern",  # pattern findings
        "outfit",  # outfit application
        "closing",  # closing title card
    ]
    status = {s["template"]: s["status"] for s in b["scenes"]}
    assert status["title"] == status["specimen"] == status["colour"] == "ok"
    assert status["pattern"] == "ok" and status["closing"] == "ok"
    first = b["scenes"][3]["bindings"]["item"]
    assert first == ids[0]
    # No records yet, so no outfits: the scene waits and says how to fill it.
    outfit = b["scenes"][6]
    assert outfit["status"] == "missing" and outfit["bindings"] == {"awaiting": "outfit"}
    assert b["timeline"]["total_ms"] == 34200 and b["timeline"]["length_note"] is None
    # Export is blocked, with a reason per placeholder.
    res = client.post(
        "/api/studio/renders",
        json={
            "storyboard_id": b["id"],
            "storyboard_version": b["version"],
            "manifest": {},
            "sources_text": "",
            "captions": "",
        },
    )
    assert res.status_code == 422
    reasons = res.json()["detail"]["reasons"]
    assert len(reasons) == 3
    assert reasons[0].startswith("Scene 01 (Your footage): Your footage here")
    assert reasons[1].startswith("Scene 03 (Your footage)")
    assert reasons[2].startswith("Scene 07 (Outfit application): The styling rules recommend")
    # Once the pieces are recorded, the outfit scene can be bound to the rules' top outfit.
    for item_id, rec in zip(ids, RECORDS, strict=True):
        assert client.patch(f"/api/items/{item_id}", json=rec).status_code == 200
    res = client.post(f"/api/studio/scenes/{outfit['id']}/update-bindings")
    assert res.status_code == 200, res.text
    assert res.json()["status"] == "ok" and res.json()["data"]["outfit"]["rank"] == 1


def test_default_board_on_an_empty_archive(client: TestClient) -> None:
    b = client.post("/api/studio/storyboards/default").json()
    waiting = {s["template"]: s["bindings"].get("awaiting") for s in b["scenes"]}
    assert waiting["specimen"] == waiting["colour"] == "specimen"
    assert waiting["pattern"] == "print"
    res = client.post(f"/api/studio/scenes/{b['scenes'][3]['id']}/update-bindings")
    assert res.status_code == 422 and "No specimen is colour-measured yet" in res.text


# --- renders ---------------------------------------------------------------------------


def frame(size: tuple[int, int], colour: tuple[int, ...], mode: str = "RGB") -> bytes:
    buf = io.BytesIO()
    Image.new(mode, size, colour).save(buf, "PNG")
    return buf.getvalue()


def send_scene(client: TestClient, rid: int, sc: dict, size: tuple[int, int], k: int) -> None:
    """A settled frame after a short 'entrance': three distinct frames, like a template."""
    n = sc["frames"]
    over = sc["over_clip"]
    mode = "RGBA" if over else "RGB"
    base = (40 * k % 255, 80, 120)
    plan = [
        (0, 1, (*base, 0) if over else base),
        (1, 2, (*base, 90) if over else base),
        (3, n - 3, (*base, 160) if over else (200, 40 * k % 255, 60)),
    ]
    for start, count, colour in plan:
        res = client.put(
            f"/api/studio/renders/{rid}/frames",
            params={"scene_id": sc["scene_id"], "start": start, "count": count},
            content=frame(size, colour, mode),
            headers={"content-type": "image/png"},
        )
        assert res.status_code == 200, res.text
    assert res.json()["received"] == n


def test_mp4_render_of_a_board_with_clip_transitions_and_voiceover(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    clip = upload(
        client, M.clip(tmp_path / "loc", seconds=3, location=True, tone_hz=330), "IMG.MOV"
    )
    vo = upload(client, M.tone(tmp_path / "vo", seconds=2, hz=880), "vo.wav")
    b = new_board(client)
    client.patch(f"/api/studio/storyboards/{b['id']}", json={"format": "1:1"})
    b = add(client, b["id"], "title")
    b = add(client, b["id"], "footage", media_id=clip["id"])
    b = add(client, b["id"], "closing")
    s1, s2, s3 = b["scenes"]
    patch(client, s1["id"], duration_ms=1000)
    patch(client, s2["id"], duration_ms=2000, transition="dissolve", trim_in_ms=500)
    patch(client, s3["id"], duration_ms=1000, transition="wipe")
    b = client.patch(
        f"/api/studio/storyboards/{b['id']}",
        json={"voiceover_id": vo["id"], "voiceover_offset_ms": 500, "voiceover_volume": 0.5},
    ).json()
    assert b["timeline"]["total_frames"] == 30 + 60 + 30 - 12 - 12
    body = {
        "storyboard_id": b["id"],
        "storyboard_version": b["version"] - 1,
        "per_scene": True,
        "overlay_frames": False,
        "labels": {str(s1["id"]): "s01_title"},
        "manifest": {"app": "The Wardrobe Lab", "scenes": []},
        "sources_text": "THE WARDROBE LAB · test\n",
        "captions": "s01_title\n",
    }
    res = client.post("/api/studio/renders", json=body)
    assert res.status_code == 409  # the board changed since that version
    body["storyboard_version"] = b["version"]
    r = client.post("/api/studio/renders", json=body).json()
    assert r["status"] == "receiving" and (r["width"], r["height"]) == (1080, 1080)
    assert [(x["label"], x["over_clip"], x["start_frame"]) for x in r["scenes"]] == [
        ("s01_title", False, 0),
        ("s02_footage", True, 18),
        ("s03_closing", False, 66),
    ]
    # Wrong size, wrong range, and encoding with frames missing are refused.
    bad = client.put(
        f"/api/studio/renders/{r['id']}/frames",
        params={"scene_id": s1["id"], "start": 0},
        content=frame((100, 100), (0, 0, 0)),
    )
    assert bad.status_code == 422 and "1080 × 1080" in bad.text
    bad = client.put(
        f"/api/studio/renders/{r['id']}/frames",
        params={"scene_id": s1["id"], "start": 25, "count": 10},
        content=frame((1080, 1080), (0, 0, 0)),
    )
    assert bad.status_code == 422
    for k, sc in enumerate(r["scenes"]):
        if k == 1:
            res = client.post(f"/api/studio/renders/{r['id']}/encode")
            assert res.status_code == 422 and "frames missing" in res.text
        send_scene(client, r["id"], sc, (1080, 1080), k)
    res = client.post(f"/api/studio/renders/{r['id']}/encode")
    assert res.status_code == 200, res.text
    done = client.get(f"/api/studio/renders/{r['id']}").json()  # TestClient ran the task
    assert done["status"] == "done", done["error"]
    assert done["files"] == [
        "sequence.mp4",
        "scenes/s01_title.mp4",
        "scenes/s02_footage.mp4",
        "scenes/s03_closing.mp4",
        "sources.json",
        "sources.txt",
        "captions.txt",
        "bundle.zip",
    ]
    seq = client.get(f"/api/studio/renders/{r['id']}/files/sequence.mp4")
    assert seq.status_code == 200 and seq.headers["content-type"] == "video/mp4"
    path = tmp_path / "out.mp4"
    path.write_bytes(seq.content)
    p = probe(settings, path)
    assert (p.width, p.height, p.fps, p.video_codec) == (1080, 1080, 30, "h264")
    assert p.has_audio and p.audio_codec == "aac"
    assert abs(p.duration_ms - 96 * 1000 / 30) <= 34  # ±1 frame
    assert not p.has_location and M.COORD not in seq.content
    # One scene's MP4: its own length.
    one = tmp_path / "s02.mp4"
    one.write_bytes(
        client.get(f"/api/studio/renders/{r['id']}/files/scenes/s02_footage.mp4").content
    )
    p2 = probe(settings, one)
    assert abs(p2.duration_ms - 2000) <= 34 and p2.has_audio
    # The colour of the settled frames reached the video (no frame from the wrong scene).
    still = tmp_path / "still.png"
    from wardrobe_lab.services.media import run_ffmpeg

    run_ffmpeg(settings, ["-ss", "0.5", "-i", str(path), "-frames:v", "1", str(still)])
    r_, g_, b_ = Image.open(still).convert("RGB").getpixel((540, 540))
    assert abs(r_ - 200) < 12 and abs(g_ - 0) < 12 and abs(b_ - 60) < 12
    # The manifest records the inputs: board version, trims, media hashes, voiceover.
    manifest = json.loads(client.get(f"/api/studio/renders/{r['id']}/files/sources.json").text)
    v = manifest["video"]
    assert v["storyboard_version"] == b["version"] and v["total_frames"] == 96
    assert v["scenes"][1]["clip"]["in_ms"] == 500 and v["scenes"][1]["clip"]["out_ms"] == 3000
    assert v["voiceover"]["offset_ms"] == 500 and v["voiceover"]["volume"] == 0.5
    text = client.get(f"/api/studio/renders/{r['id']}/files/sources.txt").text
    assert text.startswith("THE WARDROBE LAB · test") and "VIDEO" in text
    z = zipfile.ZipFile(
        io.BytesIO(client.get(f"/api/studio/renders/{r['id']}/files/bundle.zip").content)
    )
    assert sorted(z.namelist()) == sorted(
        [
            "sequence.mp4",
            "scenes/s01_title.mp4",
            "scenes/s02_footage.mp4",
            "scenes/s03_closing.mp4",
            "sources.json",
            "sources.txt",
            "captions.txt",
        ]
    )
    # Working files are gone; only the outputs stay.
    root = settings.data_dir / "studio" / "exports" / str(r["id"])
    assert not (root / "frames").exists() and not (root / "segments").exists()
    assert client.get(f"/api/studio/renders/{r['id']}/files/mix.wav").status_code == 404


def test_scene_render_with_overlay_frame_sequence(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    b = new_board(client)
    b = add(client, b["id"], "closing")
    s = b["scenes"][0]
    patch(client, s["id"], duration_ms=500)
    b = get(client, b["id"])
    r = client.post(
        "/api/studio/renders",
        json={
            "storyboard_id": b["id"],
            "storyboard_version": b["version"],
            "scope": "scene",
            "scene_id": s["id"],
            "overlay_frames": True,
            "manifest": {},
            "sources_text": "",
            "captions": "",
        },
    ).json()
    sc = r["scenes"][0]
    assert sc["frames"] == 15 and r["total_frames"] == 15
    size = (1080, 1920)
    for layer, mode, colour in (("video", "RGB", (10, 20, 30)), ("overlay", "RGBA", (0, 0, 0, 0))):
        res = client.put(
            f"/api/studio/renders/{r['id']}/frames",
            params={"scene_id": s["id"], "start": 0, "count": 15, "layer": layer},
            content=frame(size, colour, mode),
        )
        assert res.status_code == 200, res.text
    assert client.post(f"/api/studio/renders/{r['id']}/encode").status_code == 200
    done = client.get(f"/api/studio/renders/{r['id']}").json()
    assert done["status"] == "done", done["error"]
    assert "sequence.mp4" not in done["files"] and "scenes/s01_closing.mp4" in done["files"]
    z = zipfile.ZipFile(
        io.BytesIO(client.get(f"/api/studio/renders/{r['id']}/files/bundle.zip").content)
    )
    frames = sorted(n for n in z.namelist() if n.startswith("overlay/"))
    assert len(frames) == 15 and frames[0] == "overlay/s01_closing/s01_closing_00000.png"
    img = Image.open(io.BytesIO(z.read(frames[0])))
    assert img.mode == "RGBA" and img.getpixel((0, 0))[3] == 0
    path = tmp_path / "one.mp4"
    path.write_bytes(z.read("scenes/s01_closing.mp4"))
    p = probe(settings, path)
    assert (p.width, p.height) == (1080, 1920) and abs(p.duration_ms - 500) <= 34
    assert p.has_audio  # a silent AAC track: every export has the same streams


def test_mp4_render_mixing_cuts_and_transitions_in_any_order(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    """Regression: a cut followed by a dissolve or wipe used to fail ('timebase do not match')."""
    clip = upload(client, M.clip(tmp_path / "mid", seconds=2, tone_hz=None), "mid.mp4")
    b = new_board(client, "mixed")
    client.patch(f"/api/studio/storyboards/{b['id']}", json={"format": "1:1"})
    plan: list[tuple[str, str, dict]] = [
        ("closing", "cut", {}),
        ("title", "cut", {}),
        ("closing", "dissolve", {}),
        ("closing", "cut", {}),
        ("closing", "wipe", {}),
        ("footage", "cut", {"media_id": clip["id"]}),
        ("closing", "dissolve", {}),
    ]
    for template, transition, extra in plan:
        b = add(client, b["id"], template, **extra)
        patch(client, b["scenes"][-1]["id"], duration_ms=800, transition=transition)
    b = get(client, b["id"])
    total = b["timeline"]["total_frames"]
    assert total == 7 * 24 - 3 * 12
    r = client.post(
        "/api/studio/renders",
        json={
            "storyboard_id": b["id"],
            "storyboard_version": b["version"],
            "manifest": {"scenes": []},
            "sources_text": "",
            "captions": "",
        },
    ).json()
    for k, sc in enumerate(r["scenes"]):
        send_scene(client, r["id"], sc, (1080, 1080), k)
    assert client.post(f"/api/studio/renders/{r['id']}/encode").status_code == 200
    done = client.get(f"/api/studio/renders/{r['id']}").json()
    assert done["status"] == "done", done["error"]
    p = probe(settings, settings.data_dir / "studio" / "exports" / str(r["id"]) / "sequence.mp4")
    assert abs(p.duration_ms - total * 1000 / 30) <= 34
