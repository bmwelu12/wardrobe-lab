"""Regression: the Outfits page answered HTTP 500 when opened.

Outfit runs, collection snapshots and the first styling rule set are computed on a GET and
stored under a unique key. A page that loads its data twice at once (React StrictMode in
development does, on every mount) made two requests compute and insert the same record;
the second insert broke the unique constraint (`styling_rule_sets.version`,
`collection_snapshots.fingerprint`) and failed with 500.
"""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from tests.fixtures import scenes as S
from tests.test_masks_api import upload_scene
from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app
from wardrobe_lab.storage.db import database_url, make_engine, migrate, session_factory
from wardrobe_lab.storage.models import CollectionSnapshot, OutfitRun, StylingRuleSet
from wardrobe_lab.storage.stored_once import insert_or_existing

URLS = [
    "/api/outfits",
    "/api/styling/rules",
    "/api/experiments/e001/findings",
    "/api/similarity",
]


def test_simultaneous_first_requests_all_succeed(tmp_path: Path) -> None:
    with TestClient(create_app(Settings(data_dir=tmp_path / "data"))) as client:
        for i, sc in enumerate(S.scenes()[:3]):
            upload_scene(client, sc, f"{i}.png")
        with ThreadPoolExecutor(max_workers=12) as pool:
            codes = list(pool.map(lambda u: (u, client.get(u).status_code), URLS * 4))
        assert all(code == 200 for _, code in codes), codes
        factory = client.app.state.session_factory  # type: ignore[attr-defined]
        with factory() as s:
            assert s.scalar(select(func.count(StylingRuleSet.id))) == 1
            assert s.scalar(select(func.count(OutfitRun.id))) == 1
            fps = s.scalars(select(CollectionSnapshot.fingerprint)).all()
            assert len(fps) == len(set(fps))


def test_a_lost_insert_returns_the_stored_record(tmp_path: Path) -> None:
    """Across processes the lock does not help: the loser of the race gets the winner's
    record instead of an error."""
    url = database_url(tmp_path)
    migrate(url)
    factory = session_factory(make_engine(url))
    with factory() as a, factory() as b:
        first = StylingRuleSet(version=1, yaml="x", sha256="1" * 64, is_active=True)
        a.add(first)
        a.commit()
        dup = StylingRuleSet(version=1, yaml="x", sha256="1" * 64, is_active=True)
        got = insert_or_existing(
            b, dup, lambda: b.scalar(select(StylingRuleSet).where(StylingRuleSet.version == 1))
        )
        assert got.id == first.id
