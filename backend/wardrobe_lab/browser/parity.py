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
