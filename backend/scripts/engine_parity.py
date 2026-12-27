"""Write the browser-engine parity cases and the server's results for them.

    cd backend && .venv/bin/python scripts/engine_parity.py OUT_DIR

OUT_DIR gets the case photographs, cases.json (what to run on each) and expected.json
(wardrobe_lab.browser.parity.run on this machine, with Pillow's own JPEG decoder and
LittleCMS). frontend/scripts/engine-parity.mjs runs the same cases in the browser engine and
fails on any difference. Every photograph is synthetic (tests/fixtures/scenes.py), encoded
the ways phones and browsers produce them: PNG, baseline and progressive JPEG, greyscale
JPEG, JPEG with a Display P3 profile and an EXIF rotation, PNG with transparency and with a
profile, WebP.
"""

from __future__ import annotations

import io
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from scripts.seed_fixtures import RECORDS  # noqa: E402
from tests.fixtures import scenes as S  # noqa: E402
from tests.fixtures.images import ORIENTATION, display_p3_icc  # noqa: E402
from wardrobe_lab.browser import parity  # noqa: E402


def _save(img: Image.Image, fmt: str, **kw: Any) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format=fmt, **kw)
    return buf.getvalue()


def _rotated_exif() -> bytes:
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # stored rotated; displayed after a 90° clockwise turn
    return exif.tobytes()


def _on_transparent(pixels: np.ndarray) -> Image.Image:
    """The scene with its plain backdrop made transparent (a cut-out PNG)."""
    rgba = np.dstack([pixels, np.full(pixels.shape[:2], 255, np.uint8)])
    backdrop = pixels[0, 0].astype(int)
    near = np.abs(pixels.astype(int) - backdrop).sum(axis=2) < 12
    rgba[near, 3] = 0
    return Image.fromarray(rgba, "RGBA")


def cases() -> list[dict[str, Any]]:
    scenes = [Image.fromarray(sc.pixels) for sc in S.scenes()]
    detail = Image.fromarray(S.leopard_coat_detail().pixels)
    p3 = display_p3_icc()
    out: list[dict[str, Any]] = []
    for i, (img, rec) in enumerate(zip(scenes, RECORDS, strict=True), start=1):
        case: dict[str, Any] = {
            "name": f"scene{i}.png",
            "data": _save(img, "PNG"),
            "record": {
                "item_id": i,
                **{k: rec[k] for k in ("name", "type", "category", "print_family")},
            },
        }
        if i == 1:  # the owner's frame around the coat, as in seed_fixtures.py
            case["refine"] = {"rect": {"x": 180, "y": 120, "width": 480, "height": 800}}
        if i == 3:  # the owner's choice of k
            case["overrides"] = {"colour.kmeans_lab": {"k": 3}}
        out.append(case)
    s1, s2, s3, s4, s5 = scenes
    rotated = s3.transpose(Image.Transpose.ROTATE_90)  # displays upright after orientation 6
    out += [
        {"name": "scene1-baseline.jpg", "data": _save(s1, "JPEG", quality=90)},
        {"name": "scene2-progressive.jpg", "data": _save(s2, "JPEG", quality=85, progressive=True)},
        {
            "name": "scene3-p3-rotated.jpg",
            "data": _save(rotated, "JPEG", quality=92, icc_profile=p3, exif=_rotated_exif()),
        },
        {"name": "scene4-grey.jpg", "data": _save(s4.convert("L"), "JPEG", quality=90)},
        {"name": "scene5-cutout.png", "data": _save(_on_transparent(np.asarray(s5)), "PNG")},
        {"name": "scene2-p3.png", "data": _save(s2, "PNG", icc_profile=p3)},
        {"name": "scene1.webp", "data": _save(s1, "WEBP", quality=80)},
        {"name": "detail-444.jpg", "data": _save(detail, "JPEG", quality=95, subsampling=0)},
        {"name": "not-an-image.jpg", "data": b"\xff\xd8\xff\xe0 this is not a photograph"},
    ]
    return out


def main(out_dir: Path) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    all_cases = cases()
    manifest = []
    for c in all_cases:
        (out_dir / c["name"]).write_bytes(c["data"])
        manifest.append({k: v for k, v in c.items() if k != "data"})
    (out_dir / "cases.json").write_text(json.dumps(manifest, indent=1))
    (out_dir / "expected.json").write_text(parity.dumps(parity.run(all_cases)))
    print(f"{len(all_cases)} cases written to {out_dir}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    main(Path(sys.argv[1]))
