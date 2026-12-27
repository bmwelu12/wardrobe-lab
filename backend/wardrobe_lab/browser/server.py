"""The local API, unchanged, inside the visitor's browser.

The public web app runs `wardrobe_lab.main.create_app` itself in the page (on Pyodide, in
a worker), with its SQLite database and files in a data folder that the worker keeps in
the browser's own storage. A service worker hands the interface's `/api/...` requests
(fetches and image URLs alike) to `handle`, so every response comes from the same code
as on the owner's machine.

Two things differ from a server process, both about running without threads:

- FastAPI runs synchronous endpoints and dependencies on a worker thread through
  `anyio.to_thread.run_sync`, and the browser has none. `start` replaces that one
  function with one that runs the code where it is, after letting the event loop turn
  once, so a reply already sent reaches the page before background work starts.
- `handle` returns as soon as the response has been sent. Background tasks (isolation
  and measurement after an upload) then run to completion in the same task, as uvicorn
  runs them after the response; `on_settled` is called when nothing is left running, so
  the worker can save the data folder.
"""

from __future__ import annotations

import asyncio
import io
import shutil
import sqlite3
import zipfile
from collections.abc import Callable, Sequence
from pathlib import Path, PurePosixPath
from typing import Any

DATA_DIR = Path("/data")
DATABASE = "lab.sqlite3"
BACKUP_FORMAT = "wardrobe-lab-backup"

_state: dict[str, Any] = {"app": None, "data_dir": DATA_DIR, "running": set()}
on_settled: Callable[[], None] | None = None


class BackupRejected(ValueError):
    """A backup file that cannot be restored; the message says why."""


def _without_threads() -> None:
    import anyio.to_thread

    async def run_here(
        func: Callable[..., Any],
        *args: Any,
        abandon_on_cancel: bool = False,
        cancellable: bool | None = None,
        limiter: Any = None,
    ) -> Any:
        await asyncio.sleep(0)
        return func(*args)

    anyio.to_thread.run_sync = run_here  # type: ignore[assignment]


def start(data_dir: str | Path = DATA_DIR) -> None:
    """Create the app on this data folder (migrating its database, as the server does)."""
    from wardrobe_lab.config import Settings
    from wardrobe_lab.main import create_app

    _without_threads()
    path = Path(data_dir)
    old = _state["app"]
    if old is not None:
        old.state.engine.dispose()
    # The page and the API share one origin in the browser: no cross-origin caller. A
    # visitor's photographs are real ones: every automatic mask waits for their review.
    settings = Settings(data_dir=path, cors_origins=(), confirm_auto_isolation=False)
    _state["app"] = create_app(settings)
    _state["data_dir"] = path


def _settled(task: asyncio.Task[None]) -> None:
    _state["running"].discard(task)
    if not _state["running"] and on_settled is not None:
        on_settled()


async def handle(
    method: str, path: str, query: str, headers: Sequence[Sequence[str]], body: bytes
) -> dict[str, Any]:
    """One HTTP request to the app: status, headers and body of its response."""
    app = _state["app"]
    if app is None:
        raise RuntimeError("the API has not started")
    loop = asyncio.get_running_loop()
    reply: asyncio.Future[dict[str, Any]] = loop.create_future()
    response: dict[str, Any] = {"status": 500, "headers": [], "body": bytearray()}
    sent_body = False

    async def receive() -> dict[str, Any]:
        nonlocal sent_body
        if sent_body:
            await asyncio.Event().wait()  # the client never disconnects
        sent_body = True
        return {"type": "http.request", "body": bytes(body), "more_body": False}

    async def send(message: dict[str, Any]) -> None:
        if message["type"] == "http.response.start":
            response["status"] = message["status"]
            response["headers"] = [
                [k.decode("latin-1"), v.decode("latin-1")] for k, v in message["headers"]
            ]
        elif message["type"] == "http.response.body":
            response["body"] += message.get("body", b"")
            if not message.get("more_body") and not reply.done():
                reply.set_result(
                    {**response, "body": bytes(response["body"])}  # the reply is complete
                )

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": query.encode(),
        "root_path": "",
        "headers": [(k.lower().encode("latin-1"), v.encode("latin-1")) for k, v in headers],
        "client": ("browser", 0),
        "server": ("browser", 80),
    }

    async def run() -> None:
        try:
            await app(scope, receive, send)
        except Exception as exc:  # an unhandled error, after or before the reply
            if not reply.done():
                reply.set_exception(exc)

    task = loop.create_task(run())
    _state["running"].add(task)
    task.add_done_callback(_settled)
    return await reply


def busy() -> bool:
    """True while a request or its background work is still running."""
    return bool(_state["running"])


# --- the visitor's data: backup, restore, erase -------------------------------------------


def backup() -> bytes:
    """The whole data folder as one zip: the database (a consistent copy made with
    SQLite's backup API) and every file. Restoring it gives the same collection."""
    root: Path = _state["data_dir"]
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        from wardrobe_lab import __version__

        z.writestr("FORMAT", f"{BACKUP_FORMAT}\n{__version__}\n")
        db = root / DATABASE
        if db.exists():
            copy = sqlite3.connect(":memory:")
            with sqlite3.connect(db) as src:
                src.backup(copy)
            z.writestr(DATABASE, copy.serialize())
            copy.close()
        for f in sorted(root.rglob("*")):
            rel = f.relative_to(root).as_posix()
            if f.is_file() and not rel.startswith((DATABASE, "backups/")):
                z.write(f, rel)
    return out.getvalue()


def _safe_name(name: str) -> bool:
    p = PurePosixPath(name)
    return not p.is_absolute() and ".." not in p.parts and "\\" not in name


def restore(data: bytes) -> None:
    """Replace the data folder with a backup's contents, then start the app on it (its
    database is migrated, and backed up first, if it is older than the code)."""
    data = bytes(data)  # from the page, a typed array: bytes() copies it out
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as exc:
        raise BackupRejected("this file is not a Wardrobe Lab backup (not a zip file)") from exc
    with z:
        names = z.namelist()
        fmt = z.read("FORMAT").decode().split("\n")[0] if "FORMAT" in names else ""
        if fmt != BACKUP_FORMAT or DATABASE not in names:
            raise BackupRejected("this file is not a Wardrobe Lab backup")
        if not all(_safe_name(n) for n in names):
            raise BackupRejected("the backup holds a file outside its own folder")
        root: Path = _state["data_dir"]
        _clear(root)
        for n in names:
            if n == "FORMAT" or n.endswith("/"):
                continue
            dest = root / n
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(n))
    start(root)


def _clear(root: Path) -> None:
    app = _state["app"]
    if app is not None:
        app.state.engine.dispose()
    root.mkdir(parents=True, exist_ok=True)
    for child in root.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
        else:
            child.unlink()


def erase() -> None:
    """Delete every photograph, measurement, record and rule, and start empty."""
    root: Path = _state["data_dir"]
    _clear(root)
    start(root)
