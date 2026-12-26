"""The worker's one entry point: a bridge function by name, with JSON arguments.

Bytes cannot travel in JSON, so they travel beside it: `{"$blob": i}` in the JSON stands
for the i-th binary attachment, in both directions. The worker passes attachments as
transferable buffers, so a photograph is copied once, not encoded as text.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from typing import Any

from wardrobe_lab.browser import bridge, parity
from wardrobe_lab.styling.rules import RulesInvalid

FUNCTIONS: dict[str, Callable[..., Any]] = {
    "prepare": bridge.prepare,
    "isolate": bridge.isolate,
    "refine": bridge.refine,
    "analyse": bridge.analyse,
    "piece": bridge.piece,
    "default_rules": bridge.default_rules,
    "recommend": bridge.recommend,
    "evaluate": bridge.evaluate,
    # The parity check (scripts/engine_parity.py): every step on given photographs.
    "parity": parity.run,
}


def _inflate(value: Any, blobs: Sequence[bytes]) -> Any:
    if isinstance(value, dict):
        if set(value) == {"$blob"}:
            return bytes(blobs[int(value["$blob"])])
        return {k: _inflate(v, blobs) for k, v in value.items()}
    if isinstance(value, list):
        return [_inflate(v, blobs) for v in value]
    return value


def _deflate(value: Any, blobs: list[bytes]) -> Any:
    if isinstance(value, bytes | bytearray | memoryview):
        blobs.append(bytes(value))
        return {"$blob": len(blobs) - 1}
    if isinstance(value, dict):
        return {str(k): _deflate(v, blobs) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_deflate(v, blobs) for v in value]
    return value


def call(name: str, args_json: str, blobs: Sequence[bytes]) -> tuple[str, list[bytes]]:
    """Run FUNCTIONS[name](**args). Returns (JSON, attachments): {"ok": result}, or
    {"error": message, "kind": ...} for a request the engine refuses (rules that do not
    validate, a piece not in the pool); anything else is a bug and is raised."""
    fn = FUNCTIONS.get(name)
    if fn is None:
        raise KeyError(f"no engine function {name!r}")
    args = _inflate(json.loads(args_json), blobs)
    out: list[bytes] = []
    try:
        result = {"ok": _deflate(fn(**args), out)}
    except RulesInvalid as exc:
        result = {
            "error": str(exc),
            "kind": "rules",
            "errors": [e.model_dump() for e in exc.errors],
        }
    except ValueError as exc:
        result = {"error": str(exc), "kind": "value"}
    return json.dumps(result, allow_nan=False), out


def call_js(name: str, args_json: str, blobs: Any) -> Any:  # pragma: no cover - Pyodide
    """call() for the worker: attachments in and out as JavaScript Uint8Arrays."""
    from pyodide.ffi import to_js  # type: ignore[import-not-found]

    text, out = call(name, args_json, [b.to_bytes() for b in blobs])
    return to_js([text, [to_js(b) for b in out]])
