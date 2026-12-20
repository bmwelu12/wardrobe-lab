"""Local file store for photographs and derived images.

Layout (all under the git-ignored data directory):

    items/<item_id>/original.<ext>   the upload, byte for byte (never served)
    items/<item_id>/working.png      normalised working image, no metadata
    items/<item_id>/thumb.jpg        archive thumbnail, no metadata
    items/<item_id>/mask_v<n>.png    isolation mask, version n
    items/<item_id>/cutout_v<n>.png  item on transparency, version n
    items/<item_id>/cutout_thumb_v<n>.png

The original is kept unchanged so every measurement can be reproduced from
it. It may contain EXIF location data, so the API never serves it and no
export ever reads it.
"""

from __future__ import annotations

import os
import shutil
import tempfile
from enum import StrEnum
from pathlib import Path


class FileKind(StrEnum):
    WORKING = "working"
    THUMB = "thumb"


class MaskFileKind(StrEnum):
    MASK = "mask"  # 8-bit PNG, 255 = item
    CUTOUT = "cutout"  # RGBA PNG, item on transparency, working size
    CUTOUT_THUMB = "cutout_thumb"  # RGBA PNG, long side 480


SERVED_FILES: dict[FileKind, tuple[str, str]] = {
    FileKind.WORKING: ("working.png", "image/png"),
    FileKind.THUMB: ("thumb.jpg", "image/jpeg"),
}

EXTENSIONS = {"JPEG": "jpg", "MPO": "jpg", "PNG": "png", "WEBP": "webp", "HEIF": "heic"}


class FileStore:
    def __init__(self, data_dir: Path) -> None:
        self.root = data_dir / "items"
        self.root.mkdir(parents=True, exist_ok=True)

    def item_dir(self, item_id: int) -> Path:
        return self.root / str(int(item_id))

    def _write_atomic(self, path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".tmp-")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, path)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise

    def write_item(
        self, item_id: int, *, original: bytes, source_format: str, working: bytes, thumb: bytes
    ) -> Path:
        ext = EXTENSIONS.get(source_format, "bin")
        d = self.item_dir(item_id)
        self._write_atomic(d / f"original.{ext}", original)
        self._write_atomic(d / "working.png", working)
        self._write_atomic(d / "thumb.jpg", thumb)
        return d

    def original_path(self, item_id: int) -> Path | None:
        matches = sorted(self.item_dir(item_id).glob("original.*"))
        return matches[0] if matches else None

    def served_path(self, item_id: int, kind: FileKind) -> Path:
        name, _ = SERVED_FILES[kind]
        return self.item_dir(item_id) / name

    def mask_path(self, item_id: int, version: int, kind: MaskFileKind) -> Path:
        return self.item_dir(item_id) / f"{kind.value}_v{int(version)}.png"

    def write_mask_files(
        self, item_id: int, version: int, files: dict[MaskFileKind, bytes]
    ) -> None:
        for kind, data in files.items():
            self._write_atomic(self.mask_path(item_id, version, kind), data)

    def artefact_path(self, item_id: int, result_id: int, name: str) -> Path:
        if not name.isidentifier():
            raise ValueError(f"bad artefact name {name!r}")
        return self.item_dir(item_id) / "results" / f"{int(result_id)}_{name}.png"

    def write_artefact(self, item_id: int, result_id: int, name: str, data: bytes) -> None:
        path = self.artefact_path(item_id, result_id, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._write_atomic(path, data)

    def working_path(self, item_id: int) -> Path:
        return self.item_dir(item_id) / "working.png"

    def delete_item(self, item_id: int) -> None:
        shutil.rmtree(self.item_dir(item_id), ignore_errors=True)
