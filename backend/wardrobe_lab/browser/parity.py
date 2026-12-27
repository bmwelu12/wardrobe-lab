"""The parity check: the same photographs through every bridge step, as one canonical
result to compare between the server (CPython, native libraries) and the browser
(Pyodide, WebAssembly). Any difference in any value fails the check.

Images are compared as hashes of their decoded pixels, not of their files: PNG and JPEG
encoders may compress the same pixels into different bytes, which changes nothing measured.
Timings are left out. Floats are compared exactly (JSON keeps every digit).
"""

from __future__ import annotations

import hashlib
import io
import json
import re
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
from PIL import Image

from wardrobe_lab.browser import bridge

_TIMING = {"duration_ms"}


def _pixels(data: bytes) -> str:
    img = Image.open(io.BytesIO(data))
    arr = np.asarray(img)
    head = f"{img.mode}:{arr.shape}:".encode()
    return hashlib.sha256(head + np.ascontiguousarray(arr).tobytes()).hexdigest()


def _canon(value: Any, key: str = "") -> Any:
    if isinstance(value, bytes):
        return {"jpeg_thumbnail": len(value) > 0} if key == "thumbnail_jpeg" else _pixels(value)
    if isinstance(value, dict):
        return {k: _canon(v, k) for k, v in sorted(value.items()) if k not in _TIMING}
    if isinstance(value, list | tuple):
        return [_canon(v) for v in value]
    return value


def run(cases: Sequence[Mapping[str, Any]], rules_yaml: str | None = None) -> dict[str, Any]:
    """`cases`: {"name", "data": photo bytes, optional "refine": {"rect", "strokes"},
    optional "overrides": {analyzer: params}, optional "record": piece record}. The cases
    with a record are put through the rule engine together."""
    out: dict[str, Any] = {"cases": {}}
    pieces: list[dict[str, Any]] = []
    for case in cases:
        got: dict[str, Any] = {}
        prep = bridge.prepare(case["data"])
        got["prepare"] = prep
        if "working_png" in prep:
            iso = bridge.isolate(prep["working_png"])
            got["isolate"] = iso
            if "refine" in case and "mask_png" in iso:
                r = case["refine"]
                iso = bridge.refine(
                    prep["working_png"], iso["mask_png"], r.get("rect"), r.get("strokes", [])
                )
                got["refine"] = iso
            if "mask_png" in iso:
                results = bridge.analyse(
                    prep["working_png"], iso["mask_png"], case.get("overrides")
                )
                got["analyse"] = results
                by = {r["analyzer"]: r["values"] for r in results}
                if case.get("record") and all(v is not None for v in by.values()):
                    pieces.append(
                        bridge.piece(
                            case["record"],
                            by["colour.kmeans_lab"],
                            by["print.structure"],
                            by["texture.glcm_fft"],
                        )
                    )
        out["cases"][case["name"]] = _canon(got)
    out["pieces"] = _canon(pieces)
    if pieces:
        rec = bridge.recommend(pieces, rules_yaml)
        out["recommend"] = _canon(rec)
        if rec["outfits"]:
            ids = rec["outfits"][-1]["item_ids"]
            out["evaluate"] = _canon(bridge.evaluate(pieces, ids, rules_yaml))
    return out


def dumps(result: Mapping[str, Any]) -> str:
    return json.dumps(result, sort_keys=True, indent=1, allow_nan=False)


# --- the web app's API parity check (scripts/api_parity.py) ----------------------------

_TIME = re.compile(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(\.\d+)?(Z|[+-]\d\d:\d\d)?$")
_SKIP_HEADERS = {"x-mask-duration-ms"}


def _canon_json(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _canon_json(v) for k, v in value.items() if k not in _TIMING}
    if isinstance(value, list):
        return [_canon_json(v) for v in value]
    if isinstance(value, str) and _TIME.match(value):
        return "<time>"
    return value


def canon_response(status: int, headers: Mapping[str, str], body: bytes) -> dict[str, Any]:
    """One API response made comparable: timestamps as "<time>", timings left out, PNG
    images as hashes of their decoded pixels, JPEG images (thumbnails and working-image
    previews for display, never measured) by size and mode only, since the server's
    Pillow encodes JPEG with libjpeg-turbo and Pyodide's with IJG libjpeg, which round
    differently. Other bodies by their SHA-256."""
    h = {k.lower(): v for k, v in headers.items()}
    ctype = h.get("content-type", "")
    kept = {
        k: v
        for k, v in sorted(h.items())
        if k not in _SKIP_HEADERS and (k.startswith("x-") or k == "content-type")
    }
    canon: Any
    if ctype.startswith("application/json"):
        canon = {"json": _canon_json(json.loads(body)) if body else None}
    elif ctype == "image/jpeg":
        img = Image.open(io.BytesIO(body))
        canon = {"jpeg": [img.mode, img.width, img.height]}
    elif ctype.startswith("image/"):
        canon = {"image": _pixels(bytes(body))}
    elif ctype.startswith("text/"):
        canon = {"text": bytes(body).decode()}
    else:
        canon = {"sha256": hashlib.sha256(bytes(body)).hexdigest()}
    return {"status": status, "headers": kept, "body": canon}


def canon_response_json(status: int, headers: Sequence[Sequence[str]], body: bytes) -> str:
    """canon_response for the engine in the page (headers as pairs, JSON out)."""
    return json.dumps(canon_response(status, {k: v for k, v in headers}, bytes(body)))
