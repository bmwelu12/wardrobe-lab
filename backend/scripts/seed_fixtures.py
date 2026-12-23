"""Build a synthetic Wardrobe Lab data folder: no real photographs, ever.

Used by CI (`make reproduce-fixtures`), the accessibility check and the tests. Five
procedural product photos (tests/fixtures/scenes.py) are uploaded through the API and
isolated and measured as usual; one is in a photo session corrected with a grey-card
photo; the first coat has a second, close detail photograph (M14); one mask is corrected by
the owner, one colour result
uses the owner's k; records are set; similarity, Experiment 001 (fixed reference date),
outfits and the default storyboard are computed and stored.

    cd backend && .venv/bin/python scripts/seed_fixtures.py /path/to/data
"""

from __future__ import annotations

import io
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from tests.fixtures import scenes as S  # noqa: E402
from wardrobe_lab.analysis import correction  # noqa: E402
from wardrobe_lab.config import Settings  # noqa: E402
from wardrobe_lab.main import create_app  # noqa: E402

AS_OF = "2026-12-01"
RECORDS = [
    {
        "name": "Leopard coat",
        "type": "garment",
        "category": "coat",
        "print_family": "leopard",
        "acquired_on": "2019-10-02",
        "times_worn": 40,
    },
    {
        "name": "Zebra scarf",
        "type": "accessory",
        "category": "scarf",
        "print_family": "zebra",
        "acquired_on": "2021-03-14",
        "times_worn": 12,
    },
    {
        "name": "Leopard tote",
        "type": "bag",
        "category": "tote",
        "print_family": "leopard",
        "acquired_on": "2023-05-20",
        "times_worn": 25,
    },
    {
        "name": "Grey leopard dress",
        "type": "garment",
        "category": "dress",
        "print_family": "leopard",
        "acquired_on": "2024-11-08",
        "times_worn": 3,
    },
    {
        "name": "Black knit",
        "type": "garment",
        "category": "knitwear",
        "print_family": "none",
        "acquired_on": "2020-01-10",
        "times_worn": 60,
    },
]


def _png(pixels: object) -> bytes:
    buf = io.BytesIO()
    Image.fromarray(pixels).save(buf, "PNG")  # type: ignore[arg-type]
    return buf.getvalue()


def _ok(res: object, what: str) -> dict:
    code = res.status_code  # type: ignore[attr-defined]
    if code >= 300:
        raise SystemExit(f"{what}: HTTP {code} {res.text}")  # type: ignore[attr-defined]
    return res.json()  # type: ignore[attr-defined, no-any-return]


def _card_photo() -> object:
    grey = np.full((300, 400, 3), 119, np.uint8)  # sRGB of L* 50
    return correction.to_srgb8(correction.to_linear(grey) * np.array([1.0, 0.96, 0.88]))


def seed(data_dir: Path) -> dict[str, int]:
    if (data_dir / "lab.sqlite3").exists():
        raise SystemExit(f"{data_dir} already holds data; give an empty folder")
    # Synthetic product photos on a plain backdrop: their automatic masks count as
    # confirmed (never so for real photographs, whose masks the owner reviews).
    settings = Settings(data_dir=data_dir, confirm_auto_isolation=True)
    with TestClient(create_app(settings)) as c:
        files = [
            ("files", (f"fixture_{i}.png", _png(sc.pixels), "image/png"))
            for i, sc in enumerate(S.scenes(), start=1)
        ]
        created = _ok(c.post("/api/items", files=files), "upload")["created"]
        ids = [x["id"] for x in created]
        for item_id, rec in zip(ids, RECORDS, strict=True):
            _ok(c.patch(f"/api/items/{item_id}", json=rec), f"record {item_id}")
        # The owner draws a frame around the first coat: a corrected mask (version 2).
        _ok(
            c.post(
                f"/api/items/{ids[0]}/masks",
                json={"base_version": 1, "rect": {"x": 180, "y": 120, "width": 480, "height": 800}},
            ),
            "correction",
        )
        _ok(c.put(f"/api/items/{ids[0]}/masks/2/confirmation"), "confirm correction")
        # A photo session for the grey coat, corrected with a separate grey-card photo taken
        # in slightly warm light (synthetic: an 18 % grey field under a mild cast).
        session = _ok(
            c.post(
                "/api/sessions",
                json={"name": "Fixture session", "photo_ids": [created[3]["primary_photo_id"]]},
            ),
            "session",
        )
        _ok(
            c.post(
                f"/api/sessions/{session['id']}/card/upload",
                files={"file": ("card.png", _png(_card_photo()), "image/png")},
                data={"x": "100", "y": "75", "w": "200", "h": "150"},
            ),
            "grey card",
        )
        # A close detail of the first coat (M14): its print and texture come from it.
        _ok(
            c.post(
                f"/api/items/{ids[0]}/photos",
                files={"file": ("detail.png", _png(S.leopard_coat_detail().pixels), "image/png")},
                data={"kind": "detail"},
            ),
            "detail photo",
        )
        _ok(c.post("/api/analysis/pending"), "analysis")
        # The owner sets k = 4 on the tote.
        _ok(c.post(f"/api/items/{ids[2]}/colour", json={"k": 4}), "colour k")
        _ok(c.get("/api/similarity"), "similarity")
        _ok(c.get(f"/api/experiments/e001/findings?as_of={AS_OF}"), "findings")
        _ok(c.get("/api/outfits"), "outfits")
        board = _ok(c.post("/api/studio/storyboards/default?experiment=e001"), "storyboard")
        extra = [
            {"template": "insight", "finding": "print_share"},
            {"template": "compare", "item_ids": ids[:2]},
        ]
        for scene in extra:
            _ok(
                c.post(f"/api/studio/storyboards/{board['id']}/scenes", json=scene),
                scene["template"],
            )
    return {"items": len(ids), "storyboard": board["id"]}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    out = seed(Path(sys.argv[1]).resolve())
    print(
        f"Seeded {out['items']} synthetic items and storyboard {out['storyboard']} in {sys.argv[1]}"
    )
