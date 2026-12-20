"""Studio media: your clips, photos and voiceover stay local and lose their metadata."""

import io
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from tests.fixtures import media as M
from wardrobe_lab.config import Settings
from wardrobe_lab.services.media import probe


def upload(client: TestClient, data: bytes, name: str) -> dict:
    res = client.post("/api/studio/media", files={"file": (name, data)})
    assert res.status_code == 201, res.text
    return res.json()


def test_clip_location_is_stripped_from_every_served_copy(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    raw = M.clip(tmp_path / "IMG_0042", location=True, size="1920x1080")
    # The fixture really carries location metadata.
    assert M.COORD in raw
    assert probe(settings, tmp_path / "IMG_0042.mov").has_location
    m = upload(client, raw, "IMG_0042.MOV")
    assert (m["kind"], m["had_location"], m["has_audio"]) == ("video", True, True)
    # Proxy: short side 1080, 30 fps, about 2 s.
    assert (m["width"], m["height"]) == (1920, 1080)
    assert abs(m["duration_ms"] - 2000) <= 40
    folder = settings.data_dir / "studio" / "media"
    (sha_dir,) = list(folder.iterdir())
    assert (sha_dir / "original.mov").read_bytes() == raw  # kept, byte for byte
    for kind in ("proxy", "audio", "poster"):
        res = client.get(m["urls"][kind])
        assert res.status_code == 200, kind
        assert M.COORD not in res.content, kind
        assert b"com.apple.quicktime" not in res.content, kind
        assert b"Apple" not in res.content, kind
    p = probe(settings, sha_dir / "proxy.mp4")
    assert not p.has_location and p.fps == 30 and p.video_codec == "h264"
    assert p.has_audio and p.audio_codec == "aac"
    # The original is never served.
    assert client.get(f"/api/studio/media/{m['id']}/original").status_code == 422
    assert "photo" not in m["urls"] or m["urls"]["photo"] is None


def test_portrait_clip_proxy_is_1080_wide(client: TestClient, tmp_path: Path) -> None:
    m = upload(client, M.clip(tmp_path / "p", size="1440x2560", tone_hz=None, seconds=1), "p.mov")
    assert (m["width"], m["height"], m["has_audio"]) == (1080, 1920, False)
    assert m["urls"]["audio"] is None


def test_photo_is_upright_and_loses_gps(client: TestClient) -> None:
    raw = M.photo_with_gps()
    m = upload(client, raw, "IMG_0001.JPG")
    assert (m["kind"], m["had_location"]) == ("photo", True)
    assert (m["width"], m["height"]) == (600, 800)  # EXIF orientation applied
    res = client.get(m["urls"]["photo"])
    img = Image.open(io.BytesIO(res.content))
    assert img.size == (600, 800)
    assert not img.getexif()  # no EXIF at all, so no GPS
    assert m["urls"]["proxy"] is None


def test_voiceover_audio_upload(client: TestClient, tmp_path: Path) -> None:
    m = upload(client, M.tone(tmp_path / "vo", seconds=3), "voiceover.wav")
    assert (m["kind"], m["has_audio"], m["had_location"]) == ("audio", True, False)
    assert abs(m["duration_ms"] - 3000) <= 60
    assert client.get(m["urls"]["audio"]).headers["content-type"] == "audio/mp4"


def test_same_file_twice_is_one_record_and_junk_is_refused(
    client: TestClient, tmp_path: Path
) -> None:
    raw = M.clip(tmp_path / "c", seconds=1)
    a, b = upload(client, raw, "a.mov"), upload(client, raw, "b.mov")
    assert a["id"] == b["id"]
    res = client.post("/api/studio/media", files={"file": ("x.mov", b"not a video")})
    assert res.status_code == 422
    assert len(client.get("/api/studio/media").json()) == 1


def test_delete_media_turns_footage_back_into_a_placeholder(
    client: TestClient, settings: Settings, tmp_path: Path
) -> None:
    m = upload(client, M.clip(tmp_path / "c", seconds=1), "c.mov")
    b = client.post("/api/studio/storyboards", json={"title": "t"}).json()
    b = client.post(
        f"/api/studio/storyboards/{b['id']}/scenes",
        json={"template": "footage", "media_id": m["id"]},
    ).json()
    s = b["scenes"][0]
    assert s["status"] == "ok" and s["data"]["media"]["kind"] == "video"
    assert [x["label"] for x in s["sources"]] == ["Your clip"]  # never the file name
    assert client.get(f"/api/studio/media/{m['id']}").json()["used_by"] == 1
    version = b["version"]
    assert client.delete(f"/api/studio/media/{m['id']}").status_code == 204
    b2 = client.get(f"/api/studio/storyboards/{b['id']}").json()
    s2 = b2["scenes"][0]
    assert s2["status"] == "missing" and s2["media_id"] is None
    assert "Your footage here" in s2["issues"][0]["message"]
    assert b2["version"] == version + 1
    assert not any((settings.data_dir / "studio" / "media").iterdir())
