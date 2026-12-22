"""`make reproduce` and `export-methods` on a synthetic collection: everything stored can be
re-run to the same answer, and any change to a stored value, image, mask or original is
caught and located."""

from __future__ import annotations

import io
import json
import shutil
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from scripts.seed_fixtures import seed
from wardrobe_lab import cli
from wardrobe_lab.services.reproduce import diff, plain


@pytest.fixture(scope="module")
def seeded(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data = tmp_path_factory.mktemp("seeded") / "data"
    seed(data)
    return data


@pytest.fixture
def data(seeded: Path, tmp_path: Path) -> Iterator[Path]:
    """A private copy each test may tamper with."""
    copy = tmp_path / "data"
    shutil.copytree(seeded, copy)
    yield copy


def run(data: Path, *args: str) -> tuple[int, dict]:
    out = data.parent / "report.json"
    code = cli.main(["--data-dir", str(data), "reproduce", "--json", str(out), *args])
    return code, json.loads(out.read_text())


def failing(report: dict) -> list[dict]:
    return [c for c in report["checks"] if c["outcome"] in ("differs", "error")]


def db(data: Path) -> sqlite3.Connection:
    return sqlite3.connect(data / "lab.sqlite3")


# --- comparison -----------------------------------------------------------------------


def test_diff_locates_changes_and_respects_tolerance() -> None:
    a = {"k": 3, "clusters": [{"hex": "#aabbcc", "share": 0.5}], "nan": float("nan")}
    b = {"k": 3, "clusters": [{"hex": "#aabbcd", "share": 0.5000001}], "nan": float("nan")}
    d = diff(a, b)
    assert d[0].startswith("$.clusters[0].hex: stored '#aabbcc'")
    assert "$.clusters[0].share" in d[1] and "Δ +1e-07" in d[1]
    assert diff(a, b, rtol=1e-5) == [d[0]]
    assert diff([1, 2], [1, 2, 3]) == ["$: stored 2 entries, re-run 3"]
    assert diff({"x": True}, {"x": 1}) == ["$.x: stored True, re-run 1"]
    assert plain({"t": (1, np.float64(2.5))}) == {"t": [1, 2.5]}


# --- reproduce ------------------------------------------------------------------------


def test_the_seeded_collection_reproduces_exactly(
    data: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code, report = run(data, "-v")
    assert code == 0 and report["ok"], failing(report)
    steps = {c["step"] for c in report["checks"]}
    assert {
        "normalise",
        "isolation",
        "colour.kmeans_lab",
        "print.structure",
        "texture.glcm_fft",
        "similarity",
        "e001",
        "styling.rules",
    } <= steps
    assert report["counts"]["differs"] == report["counts"]["error"] == 0
    # the owner's corrected mask and the owner's k are re-run too
    assert any(
        c["subject"] == "item 1 · mask v2" and c["outcome"] == "same" for c in report["checks"]
    )
    assert "Reproduced." in capsys.readouterr().out


def test_every_stored_version_with_all(data: Path) -> None:
    code, report = run(data, "--all")
    assert code == 0, failing(report)
    assert any(c["subject"] == "item 1 · mask v1" for c in report["checks"])


def test_a_changed_stored_value_is_caught_and_located(data: Path) -> None:
    with db(data) as con:
        rid, raw = con.execute(
            'SELECT id, "values" FROM analysis_results '
            "WHERE analyzer='colour.kmeans_lab' AND is_current=1 ORDER BY id LIMIT 1"
        ).fetchone()
        v = json.loads(raw)
        v["clusters"][0]["share"] += 0.01
        con.execute('UPDATE analysis_results SET "values"=? WHERE id=?', (json.dumps(v), rid))
    code, report = run(data)
    assert code == 1
    bad = failing(report)
    assert bad[0]["subject"] == f"item 2 · result {rid}"
    assert "values.clusters[0].share" in bad[0]["diffs"][0]
    # the snapshots computed from that value no longer match either
    assert {c["step"] for c in bad[1:]} == {"similarity", "e001"}
    # a tolerance wide enough to cover it lets the result pass, and the report says so
    code, report = run(data, "--item", "2", "--atol", "0.02")
    assert code == 0 and report["tolerance"]["atol"] == 0.02


def test_a_changed_working_image_mask_or_original_is_caught(data: Path) -> None:
    item = data / "items" / "2"
    working = item / "working.png"
    px = np.asarray(Image.open(working)).copy()
    px[10:20, 10:20] = 0
    buf = io.BytesIO()
    Image.fromarray(px).save(buf, "PNG")
    working.write_bytes(buf.getvalue())
    code, report = run(data, "--item", "2")
    assert code == 1
    by_step = {c["step"]: c for c in failing(report)}
    assert "100 of" in by_step["normalise"]["diffs"][0]  # 10 × 10 pixels
    assert by_step["isolation"]["detail"] == "the working image changed since"

    mask = data / "items" / "3" / "mask_v1.png"
    m = np.asarray(Image.open(mask)).copy()
    m[0:5, 0:5] = 255
    Image.fromarray(m).save(mask)
    code, report = run(data, "--item", "3")
    assert code == 1
    assert any(
        c["step"] == "isolation" and "pixels differ" in c["diffs"][0] for c in failing(report)
    )

    for f in (data / "items" / "4").glob("original.*"):
        f.unlink()
    code, report = run(data, "--item", "4")
    assert [c["detail"] for c in failing(report)] == ["the original photograph is missing"]


def test_a_newer_method_version_is_skipped_not_failed(data: Path) -> None:
    with db(data) as con:
        con.execute("UPDATE analysis_results SET version='0.9.0' WHERE analyzer='texture.glcm_fft'")
    code, report = run(data)
    assert code == 0
    skipped = [c for c in report["checks"] if c["outcome"] == "skipped"]
    texture = [c for c in skipped if c["step"] == "texture.glcm_fft"]
    assert texture and all("stored by v0.9.0, code is v" in c["detail"] for c in texture)
    # With those results outdated the collection no longer includes these items, so the
    # stored snapshots are not current any more: skipped, not failed.
    assert all(
        c["step"] == "texture.glcm_fft" or c["detail"] == "made from earlier results; not current"
        for c in skipped
    )


def test_reproduce_writes_nothing(data: Path) -> None:
    before = {
        p: p.stat().st_mtime_ns for p in data.rglob("*") if p.is_file() and "sqlite" not in p.name
    }
    with db(data) as con:
        counts = [
            con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in ("analysis_results", "masks", "collection_snapshots", "outfit_runs")
        ]
    run(data)
    after = {
        p: p.stat().st_mtime_ns for p in data.rglob("*") if p.is_file() and "sqlite" not in p.name
    }
    assert before == after
    with db(data) as con:
        assert counts == [
            con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in ("analysis_results", "masks", "collection_snapshots", "outfit_runs")
        ]


def test_no_data_is_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(SystemExit, match="No Wardrobe Lab data"):
        cli.main(["--data-dir", str(tmp_path / "nothing"), "reproduce"])


# --- export-methods -------------------------------------------------------------------


def test_export_methods_lists_methods_and_each_episodes_sources(data: Path) -> None:
    out = data.parent / "methods.json"
    assert cli.main(["--data-dir", str(data), "export-methods", "--out", str(out)]) == 0
    m = json.loads(out.read_text())
    assert m["software"]["wardrobe_lab"] and "numpy" in m["software"]["libraries"]
    names = [x["name"] for x in m["methods"]]
    assert names[:3] == ["normalise", "colour.correction", "segmentation.grabcut"]
    assert {"colour.kmeans_lab", "similarity", "experiment.e001", "styling.rules"} <= set(names)
    (ep,) = m["episodes"]
    assert ep["title"].startswith("Experiment 001")
    assert [s["template"] for s in ep["scenes"]][:2] == ["footage", "title"]
    results = [s for sc in ep["scenes"] for s in sc["sources"] if s["kind"] == "result"]
    assert results and all("params" in s or "results" in s for s in results)
    grouped = next(s for s in results if "results" in s)  # the comparison's two specimens
    assert set(grouped["results"]) == {"colour.kmeans_lab", "print.structure", "texture.glcm_fft"}
    colour = next(s for s in results if s["analyzer"] == "colour.kmeans_lab")
    assert colour["params"]["seed"] == 42
    snaps = [s for sc in ep["scenes"] for s in sc["sources"] if s["kind"] == "snapshot"]
    assert any(s.get("method") == "e001" and s["params"]["as_of"] for s in snaps)
    assert any(s.get("method") == "similarity" and s["params"]["weights"] for s in snaps)
    mask = next(s for sc in ep["scenes"] for s in sc["sources"] if s["kind"] == "mask")
    assert mask["params"]["seed"] == 42 and mask["created_by"] in ("auto", "owner")
    outfit = next(s for sc in ep["scenes"] for s in sc["sources"] if s["kind"] == "outfit")
    assert outfit["rules"]["version"] == 1 and "styling opinion" in outfit["rules"]["yaml"]
    assert {"name": "colour.kmeans_lab", "version": colour["version"]} in ep["methods_used"]
    assert cli.main(["--data-dir", str(data), "export-methods", "--storyboard", "1"]) == 0
    with pytest.raises(SystemExit, match="No storyboard 9"):
        cli.main(["--data-dir", str(data), "export-methods", "--storyboard", "9"])
