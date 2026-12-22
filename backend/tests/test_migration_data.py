"""Migrations keep the owner's data. Each later migration that rebuilds a table must leave
every row in place, catalogue numbers included (a rebuilt table with foreign keys could
otherwise cascade deletes, or lose AUTOINCREMENT)."""

import sqlite3
from pathlib import Path

from alembic import command

from wardrobe_lab.storage.db import alembic_config, database_url

NOW = "2026-12-01 10:00:00"


def seed_0007(db: Path) -> None:
    con = sqlite3.connect(db)
    for i in (1, 2, 3):
        con.execute(
            "INSERT INTO items (id, created_at, sha256, original_filename, source_format, "
            "byte_size, source_width, source_height, working_width, working_height, "
            "scale_factor, exif_orientation, had_icc_profile, had_alpha, low_resolution, "
            "normalise_version) VALUES (?, ?, ?, 'a.jpg', 'JPEG', 10, 2000, 1500, 1024, 768, "
            "0.512, 1, 0, 0, 0, '1.0.0')",
            (i, NOW, f"{i:064d}"),
        )
        con.execute("INSERT INTO item_records (item_id, updated_at) VALUES (?, ?)", (i, NOW))
        con.execute(
            "INSERT INTO masks (id, item_id, version, method, method_version, params, status, "
            "input_sha256, duration_ms, created_by, is_current, created_at) "
            "VALUES (?, ?, 1, 'segmentation.grabcut', '1.0.0', '{}', 'ok', 'x', 1, 'auto', 1, ?)",
            (i, i, NOW),
        )
        con.execute(
            "INSERT INTO analysis_results (id, item_id, mask_id, analyzer, version, params, "
            'params_hash, input_hash, status, "values", summary, artefacts, duration_ms, '
            "is_current, created_at) VALUES (?, ?, ?, 'colour.kmeans_lab', '1.0.0', '{}', 'h', "
            "'i', 'ok', '{\"k\": 2}', '{}', '[]', 1, 1, ?)",
            (i, i, i, NOW),
        )
    # Item 3 was deleted by the owner: its number must never come back.
    con.execute("DELETE FROM analysis_results WHERE item_id = 3")
    con.execute("DELETE FROM masks WHERE item_id = 3")
    con.execute("DELETE FROM item_records WHERE item_id = 3")
    con.execute("DELETE FROM items WHERE id = 3")
    con.commit()
    con.close()


def counts(db: Path) -> dict[str, object]:
    con = sqlite3.connect(db)
    out: dict[str, object] = {
        t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
        for t in ("items", "item_records", "masks", "analysis_results")
    }
    out["seq"] = con.execute("SELECT seq FROM sqlite_sequence WHERE name = 'items'").fetchone()
    out["values"] = con.execute('SELECT "values" FROM analysis_results ORDER BY id').fetchall()
    con.close()
    return out


def test_upgrading_keeps_every_row_and_catalogue_number(tmp_path: Path) -> None:
    url = database_url(tmp_path)
    command.upgrade(alembic_config(url), "0007")
    db = tmp_path / "lab.sqlite3"
    seed_0007(db)
    before = counts(db)
    assert before["items"] == 2 and before["seq"] == (3,)
    command.upgrade(alembic_config(url), "head")
    assert counts(db) == before


def test_downgrade_keeps_the_counter_too(tmp_path: Path) -> None:
    url = database_url(tmp_path)
    command.upgrade(alembic_config(url), "0007")
    db = tmp_path / "lab.sqlite3"
    seed_0007(db)
    command.upgrade(alembic_config(url), "head")
    command.downgrade(alembic_config(url), "0007")
    assert counts(db)["seq"] == (3,)


def test_a_database_with_data_is_backed_up_before_migrating(tmp_path: Path) -> None:
    from wardrobe_lab.storage.db import migrate

    url = database_url(tmp_path)
    command.upgrade(alembic_config(url), "0007")
    seed_0007(tmp_path / "lab.sqlite3")
    saved = migrate(url)
    assert saved is not None and saved.parent == tmp_path / "backups"
    con = sqlite3.connect(saved)
    assert con.execute("SELECT count(*) FROM items").fetchone()[0] == 2
    assert con.execute("SELECT version_num FROM alembic_version").fetchone()[0] == "0007"
    assert migrate(url) is None  # up to date: no new backup


def test_a_new_database_needs_no_backup(tmp_path: Path) -> None:
    from wardrobe_lab.storage.db import migrate

    assert migrate(database_url(tmp_path)) is None
    assert not (tmp_path / "backups").exists()


def test_each_item_photograph_becomes_its_primary_photo(tmp_path: Path) -> None:
    url = database_url(tmp_path)
    command.upgrade(alembic_config(url), "0007")
    db = tmp_path / "lab.sqlite3"
    seed_0007(db)
    command.upgrade(alembic_config(url), "head")
    con = sqlite3.connect(db)
    photos = con.execute(
        "SELECT id, item_id, kind, is_primary, folder, sha256, working_width FROM photos"
    ).fetchall()
    assert photos == [
        (1, 1, "front", 1, "", f"{1:064d}", 1024),
        (2, 2, "front", 1, "", f"{2:064d}", 1024),
    ]
    for table in ("masks", "analysis_results"):
        rows = con.execute(f"SELECT item_id, photo_id FROM {table} ORDER BY id").fetchall()
        assert rows == [(1, 1), (2, 2)]
    assert "sha256" not in [r[1] for r in con.execute("pragma table_info(items)")]
