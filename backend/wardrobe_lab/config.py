"""Settings for the Lab.

The API only ever listens on a loopback address: photographs are private and
stay on this machine (see AGENTS.md, rule 3). `Settings` refuses any other host.
"""

from __future__ import annotations

import ipaddress
from functools import lru_cache
from pathlib import Path

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]

LOOPBACK_NAMES = {"localhost"}


def is_loopback(host: str) -> bool:
    """True if `host` is a loopback name or address."""
    if host in LOOPBACK_NAMES:
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="WARDROBE_LAB_")

    host: str = "127.0.0.1"
    port: int = 8000
    data_dir: Path = REPO_ROOT / "data"
    # Origins allowed to call the API from a browser: the Vite dev server only.
    cors_origins: tuple[str, ...] = ("http://localhost:5173", "http://127.0.0.1:5173")
    # Seed used by every stochastic analysis step (K-means, sampling, permutations).
    random_seed: int = 42
    # Read-only preview (`make preview`): every /api request that would change something
    # (POST, PUT, PATCH, DELETE) is refused with 403, and the API docs are switched off.
    read_only: bool = False
    # Uploads: per-file size limit and the long side of the normalised working image.
    max_upload_bytes: int = 50_000_000
    working_long_side: int = 1024
    # Studio media (your clips, photos, voiceover): per-file limit.
    max_media_bytes: int = 2_000_000_000
    # ffmpeg for Studio video. Unset: the copy bundled with the imageio-ffmpeg package, else
    # one on PATH. Everything it does runs on this machine.
    ffmpeg: Path | None = None
    # Treat an automatic mask as confirmed by the owner. For synthetic fixtures and tests
    # only (one item on a plain backdrop): a real photograph's mask must be reviewed.
    confirm_auto_isolation: bool = False

    @field_validator("host")
    @classmethod
    def _loopback_only(cls, value: str) -> str:
        if not is_loopback(value):
            raise ValueError(
                f"host {value!r} is not a loopback address; the Lab never listens "
                "beyond this machine"
            )
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
