import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from wardrobe_lab.config import Settings
from wardrobe_lab.main import create_app

# The synthetic scenes are one item on a plain backdrop: most tests treat their automatic
# mask as confirmed. Tests of the review workflow pass confirm_auto_isolation=False.
os.environ["WARDROBE_LAB_CONFIRM_AUTO_ISOLATION"] = "true"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as c:
        yield c
