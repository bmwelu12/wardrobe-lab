"""Cases for the web app's API parity check: the guided steps, request by request.

Writes `requests.json` (each request's method, path, headers and body file),
`expected.json` (the server's responses, made comparable) and the five photographs as
`piece_N.png` (for the end-to-end check, frontend/scripts/web-e2e.mjs) to a folder. The web app's
local API then replays the same requests in Node and in Chromium
(frontend/src/engine/api.parity.ts) and must answer the same.

The requests are a visitor's: five synthetic photographs uploaded together (no real
photograph, ever), every automatic mask reviewed and confirmed, a frame drawn around the
coat, details recorded, a number of colours chosen, a detail photograph added, Discover
with a colour corrected to accent, rules changed and outfits recommended and evaluated,
images fetched, a mask edit previewed, and a piece deleted.

Responses are compared as `wardrobe_lab.browser.parity.canon_response` makes them (the
same function in both places): timestamps as "<time>", timings left out, PNG images as
hashes of their decoded pixels, JPEG display images by size, other bodies by SHA-256.

    cd backend && .venv/bin/python scripts/api_parity.py /path/to/folder
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from scripts.seed_fixtures import RECORDS  # noqa: E402
from tests.fixtures import scenes as S  # noqa: E402
from wardrobe_lab.browser.parity import canon_response  # noqa: E402
from wardrobe_lab.config import Settings  # noqa: E402
from wardrobe_lab.main import create_app  # noqa: E402

BOUNDARY = "wardrobe-lab-parity"


def _png(pixels: object) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(pixels).save(buf, "PNG")  # type: ignore[arg-type]
    return buf.getvalue()


def multipart(fields: list[tuple[str, str, bytes | None, str]]) -> tuple[bytes, str]:
    """(name, filename or value, bytes for a file else None, content type)."""
    nl = b"\r\n"
    out = b""
    for name, value, data, ctype in fields:
        out += b"--" + BOUNDARY.encode() + nl
        if data is None:
            out += f'Content-Disposition: form-data; name="{name}"'.encode() + nl + nl
            out += value.encode() + nl
        else:
            disp = f'Content-Disposition: form-data; name="{name}"; filename="{value}"'
            out += disp.encode() + nl + f"Content-Type: {ctype}".encode() + nl + nl
            out += data + nl
    out += b"--" + BOUNDARY.encode() + b"--" + nl
    return out, f"multipart/form-data; boundary={BOUNDARY}"


class Recorder:
    def __init__(self, client: TestClient, out: Path) -> None:
        self.client, self.out = client, out
        self.requests: list[dict[str, Any]] = []
        self.expected: list[dict[str, Any]] = []

    def __call__(
        self,
        method: str,
        path: str,
        *,
        json_body: Any = None,
        form: list[tuple[str, str, bytes | None, str]] | None = None,
    ) -> Any:
        headers: dict[str, str] = {}
        body = b""
        if json_body is not None:
            body, headers["content-type"] = json.dumps(json_body).encode(), "application/json"
        if form is not None:
            body, headers["content-type"] = multipart(form)
        n = len(self.requests)
        name = f"body-{n:03d}.bin"
        (self.out / name).write_bytes(body)
        self.requests.append(
            {"method": method, "path": path, "headers": sorted(headers.items()), "body": name}
        )
        res = self.client.request(method, path, content=body, headers=headers)
        got = canon_response(res.status_code, dict(res.headers), res.content)
        self.expected.append({"request": f"{method} {path}", **got})
        if res.status_code >= 500:
            raise SystemExit(f"{method} {path}: HTTP {res.status_code} {res.text}")
        return got["body"].get("json")


def record(out: Path, data_dir: Path) -> int:
    out.mkdir(parents=True, exist_ok=True)
    # A visitor's settings in the browser (wardrobe_lab.browser.server.start).
    settings = Settings(data_dir=data_dir, cors_origins=(), confirm_auto_isolation=False)
    with TestClient(create_app(settings)) as client:
        r = Recorder(client, out)
        r("GET", "/api/health")
        files = [
            ("files", f"piece_{i}.png", _png(sc.pixels), "image/png")
            for i, sc in enumerate(S.scenes(), start=1)
        ]
        for _, name, data, _ in files:  # for the end-to-end check (scripts/web-e2e.mjs)
            (out / name).write_bytes(data)  # type: ignore[arg-type]
        created = r("POST", "/api/items", form=files)["created"]
        ids = [c["id"] for c in created]
        r("GET", "/api/items")
        r("GET", "/api/vocabulary")
        for i in ids:
            r("GET", f"/api/items/{i}/masks")
            r("PUT", f"/api/items/{i}/masks/1/confirmation")
        # A frame around the coat (a corrected mask), then a brush edit previewed and saved.
        r(
            "POST",
            f"/api/items/{ids[0]}/masks",
            json_body={
                "base_version": 1,
                "rect": {"x": 180, "y": 120, "width": 480, "height": 800},
            },
        )
        r("PUT", f"/api/items/{ids[0]}/masks/2/confirmation")
        ops = [{"op": "brush", "mode": "erase", "width": 30, "points": [[300, 300], [340, 360]]}]
        r(
            "POST",
            f"/api/items/{ids[1]}/masks/edit/preview",
            json_body={"base_version": 1, "ops": ops},
        )
        r("POST", f"/api/items/{ids[1]}/masks/edit", json_body={"base_version": 1, "ops": ops})
        r("PUT", f"/api/items/{ids[1]}/masks/2/confirmation")
        for i, rec in zip(ids, RECORDS, strict=True):
            r("PATCH", f"/api/items/{i}", json_body=rec)
        r("POST", f"/api/items/{ids[2]}/colour", json_body={"k": 4})
        detail = _png(S.leopard_coat_detail().pixels)
        item = r(
            "POST",
            f"/api/items/{ids[0]}/photos",
            form=[("file", "detail.png", detail, "image/png"), ("kind", "detail", None, "")],
        )
        detail_photo = next(p for p in item["photos"] if p["kind"] == "detail")["id"]
        r("PUT", f"/api/items/{ids[0]}/masks/1/confirmation?photo={detail_photo}")
        r("POST", "/api/analysis/pending")
        items = r("GET", "/api/items")
        for i in ids:
            r("GET", f"/api/items/{i}")
            r("GET", f"/api/items/{i}/colour")
            r("GET", f"/api/items/{i}/print")
        discover = r("GET", "/api/guide/discover")
        piece = discover["roles"]["pieces"][0]
        hexes = [c["hex"] for c in piece["colours"] if c["role"] == "base"]
        r(
            "PUT",
            f"/api/guide/colour-roles/{piece['item_id']}",
            json_body={"hex": hexes[0], "role": "accent"},
        )
        r("GET", "/api/guide/discover")
        r("GET", "/api/outfits")
        r("POST", "/api/outfits/evaluate", json_body={"item_ids": [ids[0], ids[4]]})
        default = r("GET", "/api/styling/rules/default")["yaml"]
        r("GET", "/api/styling/rules")
        r("POST", "/api/styling/rules/preview", json_body={"yaml": "version: 1\nnonsense: [\n"})
        r(
            "PUT",
            "/api/styling/rules",
            json_body={"yaml": default.replace("weight: 1", "weight: 2", 1)},
        )
        r("GET", "/api/outfits")
        r("GET", "/api/experiments/e001/status")
        # The images the four steps show.
        for it in items:
            for key in ("thumb", "working"):
                r("GET", it["files"][key])
            current = it["isolation"]["current"]
            if current and current.get("files"):
                for key in ("mask", "cutout_thumb"):
                    r("GET", current["files"][key])
        for p in discover["pieces"]:
            for key in ("cutout", "swatch"):
                if p.get(key):
                    r("GET", p[key])
        r("DELETE", f"/api/items/{ids[4]}")
        r("GET", "/api/items")
        (out / "requests.json").write_text(json.dumps(r.requests, indent=1))
        (out / "expected.json").write_text(json.dumps(r.expected, indent=1, sort_keys=True))
        return len(r.requests)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    import tempfile

    target = Path(sys.argv[1]).resolve()
    with tempfile.TemporaryDirectory() as tmp:
        n = record(target, Path(tmp) / "data")
    print(f"{n} requests written to {target}")
