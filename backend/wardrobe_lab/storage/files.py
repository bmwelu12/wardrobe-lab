"""Local file store for photographs and derived images.

Layout (all under the git-ignored data directory). Each photograph of an item has a folder
(M14): the item folder itself for its first photograph (and every Phase 1 photograph), and
`items/<item_id>/photos/<photo_id>/` for each photograph added later. In a photo folder:

    original.<ext>            the upload, byte for byte (never served)
    working.png               normalised working image, no metadata
    thumb.jpg                 archive thumbnail, no metadata
    mask_v<n>.png             isolation mask, version n
    cutout_v<n>.png           item on transparency, version n
    cutout_thumb_v<n>.png
    corrected_c<card_id>.png  colour-corrected working image (M13)

and per item:

    items/<item_id>/results/<result_id>_<name>.png   analysis artefacts (result ids are global)
    sessions/<session_id>/card_v<n>.png         the grey-card photograph, working image
    sessions/<session_id>/card_v<n>_original.<ext>   an uploaded card photo, byte for byte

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
from typing import Protocol


class PhotoKey(Protocol):
    """What the store needs to find a photograph's folder (a `Photo` row has both)."""

    @property
    def item_id(self) -> int: ...
    @property
    def folder(self) -> str: ...


def new_photo_folder(photo_id: int) -> str:
    return f"photos/{int(photo_id)}"


PHOTO_FILE_GLOBS = (
    "original.*",
    "working.png",
    "thumb.jpg",
    "mask_v*.png",
    "cutout_v*.png",
    "cutout_thumb_v*.png",
    "corrected_c*.png",
)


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
        self.data_dir = data_dir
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

    def photo_dir(self, photo: PhotoKey) -> Path:
        folder = photo.folder
        if folder and not (folder.startswith("photos/") and folder[7:].isdigit()):
            raise ValueError(f"bad photo folder {folder!r}")
        return self.item_dir(photo.item_id) / folder if folder else self.item_dir(photo.item_id)

    def write_photo(
        self, photo: PhotoKey, *, original: bytes, source_format: str, working: bytes, thumb: bytes
    ) -> Path:
        ext = EXTENSIONS.get(source_format, "bin")
        d = self.photo_dir(photo)
        self._write_atomic(d / f"original.{ext}", original)
        self._write_atomic(d / "working.png", working)
        self._write_atomic(d / "thumb.jpg", thumb)
        return d

    def original_path(self, photo: PhotoKey) -> Path | None:
        matches = sorted(self.photo_dir(photo).glob("original.*"))
        return matches[0] if matches else None

    def served_path(self, photo: PhotoKey, kind: FileKind) -> Path:
        name, _ = SERVED_FILES[kind]
        return self.photo_dir(photo) / name

    def mask_path(self, photo: PhotoKey, version: int, kind: MaskFileKind) -> Path:
        return self.photo_dir(photo) / f"{kind.value}_v{int(version)}.png"

    def write_mask_files(
        self, photo: PhotoKey, version: int, files: dict[MaskFileKind, bytes]
    ) -> None:
        for kind, data in files.items():
            self._write_atomic(self.mask_path(photo, version, kind), data)

    def artefact_path(self, item_id: int, result_id: int, name: str) -> Path:
        if not name.isidentifier():
            raise ValueError(f"bad artefact name {name!r}")
        return self.item_dir(item_id) / "results" / f"{int(result_id)}_{name}.png"

    def write_artefact(self, item_id: int, result_id: int, name: str, data: bytes) -> None:
        path = self.artefact_path(item_id, result_id, name)
        path.parent.mkdir(parents=True, exist_ok=True)
        self._write_atomic(path, data)

    def working_path(self, photo: PhotoKey) -> Path:
        return self.photo_dir(photo) / "working.png"

    def corrected_path(self, photo: PhotoKey, card_id: int) -> Path:
        return self.photo_dir(photo) / f"corrected_c{int(card_id)}.png"

    def write_corrected(self, photo: PhotoKey, card_id: int, data: bytes) -> None:
        self._write_atomic(self.corrected_path(photo, card_id), data)

    def delete_photo(self, photo: PhotoKey, result_ids: list[int]) -> None:
        """Remove one photograph's files and its results' artefacts. The item folder stays
        when it holds the item's other photographs."""
        if photo.folder:
            shutil.rmtree(self.photo_dir(photo), ignore_errors=True)
        else:
            d = self.photo_dir(photo)
            for pattern in PHOTO_FILE_GLOBS:
                for f in d.glob(pattern):
                    f.unlink(missing_ok=True)
        results = self.item_dir(photo.item_id) / "results"
        for rid in result_ids:
            for f in results.glob(f"{int(rid)}_*.png"):
                f.unlink(missing_ok=True)

    def session_dir(self, session_id: int) -> Path:
        return self.data_dir / "sessions" / str(int(session_id))

    def card_path(self, session_id: int, version: int) -> Path:
        return self.session_dir(session_id) / f"card_v{int(version)}.png"

    def card_original_path(self, session_id: int, version: int) -> Path | None:
        matches = sorted(self.session_dir(session_id).glob(f"card_v{int(version)}_original.*"))
        return matches[0] if matches else None

    def write_card(
        self,
        session_id: int,
        version: int,
        *,
        working: bytes,
        original: bytes | None = None,
        source_format: str | None = None,
    ) -> None:
        self._write_atomic(self.card_path(session_id, version), working)
        if original is not None:
            ext = EXTENSIONS.get(source_format or "", "bin")
            path = self.session_dir(session_id) / f"card_v{int(version)}_original.{ext}"
            self._write_atomic(path, original)

    def delete_session(self, session_id: int) -> None:
        shutil.rmtree(self.session_dir(session_id), ignore_errors=True)

    def delete_item(self, item_id: int) -> None:
        shutil.rmtree(self.item_dir(item_id), ignore_errors=True)
