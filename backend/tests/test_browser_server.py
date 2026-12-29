"""The local API as the web app runs it in the browser (wardrobe_lab.browser.server), here
on the server's own Python: requests through `handle`, background work after the reply,
and the visitor's backup, restore and erase."""

from __future__ import annotations

import asyncio
import io
import json
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import anyio.to_thread
import pytest

from tests.fixtures import scenes as S
from tests.test_masks_api import png
from wardrobe_lab import __version__
from wardrobe_lab.browser import server

BOUNDARY = "lab-boundary"


@pytest.fixture
def api(tmp_path: Path) -> Iterator[Path]:
    original = anyio.to_thread.run_sync
    settled: list[int] = []
    server.on_settled = lambda: settled.append(1)
    server.start(tmp_path / "data")
    try:
        yield tmp_path / "data"
    finally:
        anyio.to_thread.run_sync = original  # type: ignore[assignment]
        server.on_settled = None
        server._state["app"].state.engine.dispose()
        server._state["app"] = None


def call(
    method: str, path: str, body: bytes = b"", headers: list[list[str]] | None = None
) -> dict[str, Any]:
    path, _, query = path.partition("?")

    async def go() -> dict[str, Any]:
        reply = await server.handle(method, path, query, headers or [], body)
        while server.busy():  # let background work finish, as the page would
            await asyncio.sleep(0.01)
        return reply

    return asyncio.run(go())


def upload(name: str, data: bytes) -> dict[str, Any]:
    nl = b"\r\n"
    body = (
        b"--" + BOUNDARY.encode() + nl
        + f'Content-Disposition: form-data; name="files"; filename="{name}"'.encode() + nl
        + b"Content-Type: image/png" + nl + nl + data + nl
        + b"--" + BOUNDARY.encode() + b"--" + nl
    )  # fmt: skip
    r = call(
        "POST", "/api/items", body, [["content-type", f"multipart/form-data; boundary={BOUNDARY}"]]
    )
    assert r["status"] == 200, r["body"]
    return json.loads(r["body"])


def items() -> list[dict[str, Any]]:
    r = call("GET", "/api/items")
    assert r["status"] == 200
    return json.loads(r["body"])


def test_the_app_answers_through_handle(api: Path) -> None:
    r = call("GET", "/api/health")
    assert r["status"] == 200 and json.loads(r["body"])["version"] == __version__
    assert ["content-type", "application/json"] in r["headers"]
    assert call("GET", "/api/nowhere")["status"] == 404


def test_an_upload_is_isolated_after_the_reply_and_its_files_are_served(api: Path) -> None:
    calls: list[int] = []
    server.on_settled = lambda: calls.append(1)
    created = upload("coat.png", png(S.scenes()[0].pixels))["created"][0]
    assert created["isolation"]["state"] == "pending"  # replied before isolation ran
    assert calls  # and the worker was told once everything had finished
    (item,) = items()
    assert item["isolation"]["review"] == "needs_review"
    thumb = call("GET", item["files"]["thumb"])
    assert thumb["status"] == 200 and thumb["body"][:3] == b"\xff\xd8\xff"
    assert (api / "lab.sqlite3").exists()


def test_backup_erase_and_restore_give_back_the_same_collection(api: Path) -> None:
    upload("coat.png", png(S.scenes()[0].pixels))
    before = items()
    working = call("GET", before[0]["files"]["working"])["body"]
    saved = server.backup()
    with zipfile.ZipFile(io.BytesIO(saved)) as z:
        names = z.namelist()
        assert z.read("FORMAT").decode().startswith("wardrobe-lab-backup\n")
    assert "lab.sqlite3" in names and not any(n.startswith("backups/") for n in names)

    server.erase()
    assert items() == []

    server.restore(saved)
    assert items() == before
    assert call("GET", before[0]["files"]["working"])["body"] == working


def _zip(entries: dict[str, bytes]) -> bytes:
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as z:
        for k, v in entries.items():
            z.writestr(k, v)
    return out.getvalue()


@pytest.mark.parametrize(
    ("data", "reason"),
    [
        (b"not a zip", "not a zip file"),
        (_zip({"lab.sqlite3": b""}), "not a Wardrobe Lab backup"),
        (_zip({"FORMAT": b"wardrobe-lab-backup\n", "x": b""}), "not a Wardrobe Lab backup"),
        (
            _zip({"FORMAT": b"wardrobe-lab-backup\n", "lab.sqlite3": b"", "../x": b""}),
            "outside its own folder",
        ),
    ],
)
def test_a_file_that_is_no_backup_is_refused_and_changes_nothing(
    api: Path, data: bytes, reason: str
) -> None:
    upload("coat.png", png(S.scenes()[0].pixels))
    before = items()
    with pytest.raises(server.BackupRejected, match=reason):
        server.restore(data)
    assert items() == before
