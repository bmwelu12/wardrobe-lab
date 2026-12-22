"""Time the analysis of one photograph at camera size (REQUIREMENTS N2: under 10 s).

Each synthetic product photo is enlarged to 4032 × 3024 (a 12 MP phone photo), saved as a
JPEG, and taken through the same steps as an upload: normalise, isolate, then the three
analyzers. Nothing is reused between photos. Exits 1 if any photo takes 10 s or more.

    cd backend && .venv/bin/python scripts/bench.py [--json out.json]
"""

from __future__ import annotations

import argparse
import io
import json
import platform
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import cv2  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image  # noqa: E402

from tests.fixtures import scenes as S  # noqa: E402
from wardrobe_lab.config import Settings  # noqa: E402
from wardrobe_lab.services import ingest, isolation, pipeline  # noqa: E402
from wardrobe_lab.storage.db import database_url, make_engine, migrate, session_factory  # noqa: E402
from wardrobe_lab.storage.files import FileStore  # noqa: E402

LIMIT_S = 10.0
SIZE = (4032, 3024)


def camera_jpeg(pixels: np.ndarray, seed: int) -> bytes:
    big = cv2.resize(pixels, (SIZE[1], SIZE[0]), interpolation=cv2.INTER_CUBIC)  # portrait
    noise = np.random.default_rng(seed).normal(0, 3, big.shape)
    big = np.clip(big.astype(np.float64) + noise, 0, 255).astype(np.uint8)
    buf = io.BytesIO()
    Image.fromarray(big).save(buf, "JPEG", quality=92)
    return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--json", type=Path)
    args = ap.parse_args()
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        settings = Settings(data_dir=Path(tmp))
        url = database_url(settings.data_dir)
        migrate(url)
        factory = session_factory(make_engine(url))
        store = FileStore(settings.data_dir)
        for i, sc in enumerate(S.scenes(), start=1):
            data = camera_jpeg(sc.pixels, i)
            with factory() as session:
                t0 = time.perf_counter()
                got = ingest.ingest(
                    session, store, f"bench_{i}.jpg", data, long_side=settings.working_long_side
                )
                assert isinstance(got, ingest.Created), got
                t1 = time.perf_counter()
                mask = isolation.run_auto(session, store, got.photo)
                t2 = time.perf_counter()
                # The owner's review is not machine time: confirm outside the timing.
                isolation.confirm(session, got.photo, mask.version)
                ta = time.perf_counter()
                pipeline.analyse_photo(session, store, got.photo)
                t3 = time.perf_counter()
            rows.append(
                {
                    "photo": sc.name,
                    "megapixels": round(SIZE[0] * SIZE[1] / 1e6, 1),
                    "jpeg_mb": round(len(data) / 1e6, 1),
                    "normalise_s": round(t1 - t0, 2),
                    "isolate_s": round(t2 - t1, 2),
                    "analyse_s": round(t3 - ta, 2),
                    "total_s": round((t2 - t0) + (t3 - ta), 2),
                }
            )
    print(f"{'photo':<26} {'MP':>5} {'normalise':>10} {'isolate':>8} {'analyse':>8} {'total':>7}")
    for r in rows:
        print(
            f"{r['photo']:<26} {r['megapixels']:>5} {r['normalise_s']:>9.2f}s "
            f"{r['isolate_s']:>7.2f}s {r['analyse_s']:>7.2f}s {r['total_s']:>6.2f}s"
        )
    worst = max(r["total_s"] for r in rows)
    ok = worst < LIMIT_S
    print(
        f"Slowest photo {worst:.2f} s (limit {LIMIT_S:.0f} s) on {platform.machine()}, "
        f"Python {platform.python_version()}: {'pass' if ok else 'FAIL'}"
    )
    if args.json:
        args.json.write_text(json.dumps({"limit_s": LIMIT_S, "rows": rows, "ok": ok}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
