"""The read-only preview (`make preview`): nothing can be changed, docs are off."""

from pathlib import Path

from fastapi.testclient import TestClient

from tests.fixtures.images import jpeg_bytes, quadrants
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app


def client(tmp_path: Path, read_only: bool) -> TestClient:
    return TestClient(create_app(Settings(data_dir=tmp_path, read_only=read_only)))


def test_health_says_whether_the_api_is_read_only(tmp_path: Path) -> None:
    assert client(tmp_path / "a", False).get("/api/health").json()["read_only"] is False
    assert client(tmp_path / "b", True).get("/api/health").json()["read_only"] is True


def test_read_only_refuses_every_change(tmp_path: Path) -> None:
    c = client(tmp_path, True)
    files = [("files", ("a.jpg", jpeg_bytes(quadrants()), "image/jpeg"))]
    r = c.post("/api/items", files=files)
    assert r.status_code == 403
    assert "read-only preview" in r.json()["detail"]
    for method in ("put", "patch", "delete"):
        assert getattr(c, method)("/api/items/1").status_code == 403
    assert c.post("/api/analysis/pending").status_code == 403
    assert c.get("/api/items").json() == []  # nothing was stored


def test_read_only_turns_the_api_docs_off(tmp_path: Path) -> None:
    assert client(tmp_path / "a", False).get("/openapi.json").status_code == 200
    c = client(tmp_path / "b", True)
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert c.get(path).status_code == 404


def test_normal_mode_still_accepts_uploads(tmp_path: Path) -> None:
    c = client(tmp_path, False)
    files = [("files", ("a.jpg", jpeg_bytes(quadrants()), "image/jpeg"))]
    assert c.post("/api/items", files=files).status_code in (200, 201)
