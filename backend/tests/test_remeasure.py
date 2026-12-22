"""`make remeasure`: results from an older method version are re-run as new results, the
old ones are kept, the report shows every value and finding before → after, and
`make reproduce` passes afterwards."""

from __future__ import annotations

import json
import shutil
import sqlite3
from collections.abc import Iterator
from pathlib import Path

import pytest

from scripts.seed_fixtures import seed
from wardrobe_lab import cli
from wardrobe_lab.services.similarity import SIMILARITY_VERSION

TABLES = ("analysis_results", "masks", "collection_snapshots", "outfit_runs")


@pytest.fixture(scope="module")
def seeded(tmp_path_factory: pytest.TempPathFactory) -> Path:
    data = tmp_path_factory.mktemp("seeded") / "data"
    seed(data)
    return data


@pytest.fixture
def old(seeded: Path, tmp_path: Path) -> Iterator[Path]:
    """The seeded collection as texture.glcm_fft 1.0 left it: an older version, and no
    high-frequency RMS in the stored values."""
    copy = tmp_path / "data"
    shutil.copytree(seeded, copy)
    with db(copy) as con:
        con.execute(
            "UPDATE analysis_results SET version = '1.0.0', "
            "\"values\" = json_remove(\"values\", '$.fft.high_freq_rms', '$.fft.ac_rms'), "
            "summary = json_remove(summary, '$.high_freq_rms') "
            "WHERE analyzer = 'texture.glcm_fft'"
        )
    yield copy


def db(data: Path) -> sqlite3.Connection:
    return sqlite3.connect(data / "lab.sqlite3")


def counts(data: Path) -> list[int]:
    with db(data) as con:
        return [con.execute(f"SELECT count(*) FROM {t}").fetchone()[0] for t in TABLES]


def remeasure(data: Path, *args: str) -> int:
    return cli.main(["--data-dir", str(data), "remeasure", *args])


def latest_report(data: Path) -> dict:
    (path,) = sorted((data / "reports").glob("remeasure-*.json"))[-1:]
    return json.loads(path.read_text())


def test_the_fixture_looks_like_version_1_0(old: Path) -> None:
    # The fixture edits stored JSON in place; check it reached the rows.
    with db(old) as con:
        rows = con.execute(
            "SELECT version, json_extract(\"values\", '$.fft.high_freq_rms') "
            "FROM analysis_results WHERE analyzer = 'texture.glcm_fft'"
        ).fetchall()
    assert rows and all(v == "1.0.0" and rms is None for v, rms in rows)


def test_dry_run_lists_and_changes_nothing(old: Path, capsys: pytest.CaptureFixture[str]) -> None:
    before = counts(old)
    assert remeasure(old, "--dry-run") == 0
    out = capsys.readouterr().out
    # Six photographs: one per specimen, and the first coat's detail (M14).
    assert "dry run" in out and out.count("texture.glcm_fft v1.0.0") == 6
    assert "(detail photo 6)" in out
    assert counts(old) == before
    assert not (old / "reports").exists()


def test_remeasure_rerun_keeps_old_and_reports(
    old: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    before = counts(old)
    assert remeasure(old) == 0
    out = capsys.readouterr().out
    after = counts(old)
    assert after[0] == before[0] + 6  # six new texture results, one per photo; nothing deleted
    assert after[1] == before[1]  # masks untouched
    assert after[2] > before[2]  # new snapshots beside the old ones

    with db(old) as con:
        rows = con.execute(
            "SELECT version, is_current FROM analysis_results WHERE analyzer = 'texture.glcm_fft'"
        ).fetchall()
    # Every 1.0 result is kept (one is from item 1's first mask, before the owner's
    # correction), none current; the six new 1.1 results are current.
    assert {r for r in rows if r[0] == "1.0.0"} == {("1.0.0", 0)}
    assert sorted(r for r in rows if r[0] == "1.1.0") == [("1.1.0", 1)] * 6

    rep = latest_report(old)
    assert [r["analyzer"] for r in rep["results"]] == ["texture.glcm_fft"] * 6
    assert sorted(r["photo_id"] for r in rep["results"]) == [1, 2, 3, 4, 5, 6]
    for r in rep["results"]:
        assert (r["before_version"], r["after_version"]) == ("1.0.0", "1.1.0")
        rms = next(v for v in r["values"] if v["key"] == "high_freq_rms")
        assert rms["before"] is None and rms["after"] > 0
    # The plain black scarf (catalogue No. 005) is lowest on the new measure.
    by_photo = {
        r["photo_id"]: next(v["after"] for v in r["values"] if v["key"] == "high_freq_rms")
        for r in rep["results"]
    }
    assert min(by_photo, key=by_photo.__getitem__) == 5

    sim = rep["similarity"]
    # "Before" is the latest stored snapshot; the fixture faked only the texture version,
    # so it was made by the current similarity version too, from the results now outdated.
    assert sim["before"] is not None and sim["after"]["version"] == SIMILARITY_VERSION
    assert sim["after"]["snapshot_id"] != sim["before"]["snapshot_id"]
    assert sim["after"]["threshold_rule"] == "p95" and sim["after"]["threshold"] < 1
    assert sim["after"]["near_duplicates"]  # five specimens: the fallback flags the top pair
    findings = {f["key"]: f for f in rep["findings"]}
    assert len(findings) == 10 and all(f["before"] and f["after"] for f in findings.values())
    # The re-run gives the same numbers here (only the version was faked), so no finding moves.
    assert not any(f["changed"] for f in findings.values())
    assert (
        findings["print_share"]["before"]["display"] == findings["print_share"]["after"]["display"]
    )
    assert "## Findings, before → after" in out and "Report saved:" in out


def test_after_remeasure_nothing_is_outdated_and_reproduce_passes(old: Path) -> None:
    assert remeasure(old) == 0
    before = counts(old)
    assert remeasure(old) == 0  # a second run has nothing to do
    rep = latest_report(old)
    assert rep["outdated"] == [] and rep["results"] == []
    assert counts(old)[0] == before[0]
    out = old.parent / "reproduce.json"
    code = cli.main(["--data-dir", str(old), "reproduce", "--json", str(out)])
    report = json.loads(out.read_text())
    assert code == 0
    assert not [c for c in report["checks"] if c["outcome"] in ("differs", "error")]
    # Old versions are skipped, never failed; the new ones reproduce exactly.
    texture = [c for c in report["checks"] if c["step"] == "texture.glcm_fft"]
    assert texture and all(c["outcome"] == "same" for c in texture)


def test_outdated_items_are_left_out_of_similarity_until_remeasured(old: Path) -> None:
    from wardrobe_lab.config import Settings
    from wardrobe_lab.services import similarity as sim
    from wardrobe_lab.storage.db import database_url, make_engine, session_factory

    settings = Settings(data_dir=old)
    with session_factory(make_engine(database_url(settings.data_dir)))() as session:
        specimens, excluded = sim.gather(session)
    assert specimens == []
    assert len(excluded) == 5
    # A specimen with several photographs names the one whose result is outdated (M14).
    reasons = {e["reason"] for e in excluded}
    assert reasons == {sim.OUTDATED, f"detail photograph 6: {sim.OUTDATED}"}
