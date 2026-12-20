"""Your own Studio media: clips, photos and voiceover.

Everything runs on this machine. An upload is stored byte for byte as
`original.<ext>` (never served, never read by an export) next to stripped copies:

    data/studio/media/<sha256>/original.<ext>
    data/studio/media/<sha256>/proxy.mp4    video: H.264, 30 fps, short side <= 1080 px
    data/studio/media/<sha256>/audio.m4a    the clip's sound, or your voiceover (AAC)
    data/studio/media/<sha256>/photo.jpg    photo: upright, long side <= 2160 px
    data/studio/media/<sha256>/poster.jpg   a 480 px preview

Stripped means no metadata: no GPS EXIF, no QuickTime location atoms, no device
names, no encoder tags. `had_location` records that the upload carried location
data, so the interface can say it was removed.
"""

from __future__ import annotations

import hashlib
import io
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from wardrobe_lab.config import Settings
from wardrobe_lab.storage.models import Scene, Storyboard, StudioMedia

PROXY_SHORT_SIDE = 1080
PHOTO_LONG_SIDE = 2160
POSTER_WIDTH = 480
FPS = 30

# Markers of location data in a container or a photo, checked in the raw bytes as well as
# in the parsed metadata (a parser can miss a vendor atom; a byte search cannot).
LOCATION_MARKERS = (b"\xa9xyz", b"com.apple.quicktime.location", b"GPSLatitude")
SERVED = {
    "proxy": ("proxy.mp4", "video/mp4"),
    "audio": ("audio.m4a", "audio/mp4"),
    "photo": ("photo.jpg", "image/jpeg"),
    "poster": ("poster.jpg", "image/jpeg"),
}
# Strip every kind of metadata and the encoder's own tags from what ffmpeg writes.
NO_METADATA = [
    "-map_metadata",
    "-1",
    "-map_metadata:s:v",
    "-1",
    "-map_metadata:s:a",
    "-1",
    "-map_chapters",
    "-1",
    "-fflags",
    "+bitexact",
    "-flags:v",
    "+bitexact",
    "-flags:a",
    "+bitexact",
]


class MediaError(ValueError):
    pass


def ffmpeg_exe(settings: Settings) -> str:
    """The ffmpeg to use: the configured one, the bundled copy, or one on PATH."""
    if settings.ffmpeg is not None:
        return str(settings.ffmpeg)
    try:
        import imageio_ffmpeg  # type: ignore[import-untyped]

        return str(imageio_ffmpeg.get_ffmpeg_exe())
    except (ImportError, RuntimeError):
        pass
    found = shutil.which("ffmpeg")
    if found is None:
        raise MediaError(
            "ffmpeg is not available: reinstall the backend (pip install -e backend) "
            "or install ffmpeg"
        )
    return found


def run_ffmpeg(settings: Settings, args: list[str], timeout: float = 3600) -> str:
    """Runs ffmpeg and returns its log; raises MediaError with the log's tail on failure."""
    cmd = [ffmpeg_exe(settings), "-hide_banner", "-nostdin", "-y", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-6:])
        raise MediaError(f"ffmpeg failed: {tail}")
    return proc.stderr


@dataclass
class Probe:
    duration_ms: int | None = None
    width: int | None = None
    height: int | None = None
    fps: float | None = None
    video_codec: str | None = None
    has_video: bool = False
    has_audio: bool = False
    audio_codec: str | None = None
    rotation: float = 0.0
    tags: dict[str, str] = field(default_factory=dict)

    @property
    def has_location(self) -> bool:
        return any("location" in k or k.endswith("xyz") or k.startswith("gps") for k in self.tags)


_DURATION = re.compile(r"Duration: (\d+):(\d+):(\d+(?:\.\d+)?)")
_VIDEO = re.compile(r"Stream #\d+:\d+.*?: Video: (\w+)(.*)")
_AUDIO = re.compile(r"Stream #\d+:\d+.*?: Audio: (\w+)")
_SIZE = re.compile(r", (\d{2,5})x(\d{2,5})")
_FPS = re.compile(r"(\d+(?:\.\d+)?) fps")
_ROTATION = re.compile(r"rotation of (-?\d+(?:\.\d+)?) degrees")
_TAG = re.compile(r"^\s+([^:]+?)\s*:\s(.*)$")


def probe(settings: Settings, path: Path) -> Probe:
    """Streams, size, duration and metadata of a media file, read from ffmpeg's report
    (the bundled ffmpeg comes without ffprobe)."""
    cmd = [ffmpeg_exe(settings), "-hide_banner", "-nostdin", "-i", str(path)]
    log = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=False).stderr
    p = Probe()
    if m := _DURATION.search(log):
        h, mi, s = m.groups()
        p.duration_ms = round((int(h) * 3600 + int(mi) * 60 + float(s)) * 1000)
    for line in log.splitlines():
        if (v := _VIDEO.search(line)) and "attached pic" not in line and not p.has_video:
            p.has_video = True
            p.video_codec = v.group(1)
            if size := _SIZE.search(v.group(2)):
                p.width, p.height = int(size.group(1)), int(size.group(2))
            if fps := _FPS.search(v.group(2)):
                p.fps = float(fps.group(1))
        elif (a := _AUDIO.search(line)) and not p.has_audio:
            p.has_audio = True
            p.audio_codec = a.group(1)
        elif r := _ROTATION.search(line):
            p.rotation = float(r.group(1))
        elif (t := _TAG.match(line)) and not line.lstrip().startswith(("Stream", "Duration")):
            p.tags[t.group(1).strip().lower()] = t.group(2).strip()
    if p.rotation % 180 and p.width and p.height:  # shown upright: width and height swap
        p.width, p.height = p.height, p.width
    return p


def media_root(settings: Settings) -> Path:
    root = settings.data_dir / "studio" / "media"
    root.mkdir(parents=True, exist_ok=True)
    return root


def media_dir(settings: Settings, media: StudioMedia) -> Path:
    return media_root(settings) / media.sha256


def served_path(settings: Settings, media: StudioMedia, kind: str) -> Path | None:
    if kind not in SERVED:
        return None
    path = media_dir(settings, media) / SERVED[kind][0]
    return path if path.exists() else None


def _ext(filename: str) -> str:
    suffix = Path(filename).suffix.lower().lstrip(".")
    return suffix if re.fullmatch(r"[a-z0-9]{1,8}", suffix) else "bin"


def _safe_name(filename: str | None) -> str:
    name = Path(filename or "upload").name
    return re.sub(r"[^\w.\- ]", "_", name)[:255] or "upload"


def _photo(data: bytes) -> Image.Image | None:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except (UnidentifiedImageError, OSError):
        return None
    return img


def _photo_has_location(img: Image.Image) -> bool:
    exif = img.getexif()
    return bool(exif.get_ifd(0x8825)) if exif else False


def _save_jpeg(img: Image.Image, path: Path, long_side: int) -> tuple[int, int]:
    img = img.convert("RGB")
    img.thumbnail((long_side, long_side), Image.Resampling.LANCZOS)
    img.save(path, "JPEG", quality=90, optimize=True)  # no exif= argument: nothing carried
    return img.size


def _ingest_photo(media: StudioMedia, img: Image.Image, folder: Path) -> None:
    upright = ImageOps.exif_transpose(img)
    media.width, media.height = _save_jpeg(upright, folder / "photo.jpg", PHOTO_LONG_SIDE)
    _save_jpeg(upright, folder / "poster.jpg", POSTER_WIDTH)
    media.kind = "photo"


def _audio_args(src: Path, dst: Path) -> list[str]:
    return [
        "-i",
        str(src),
        "-vn",
        "-map",
        "0:a:0",
        *NO_METADATA,
        "-c:a",
        "aac",
        "-b:a",
        "160k",
        "-ar",
        "48000",
        "-ac",
        "2",
        str(dst),
    ]


def _ingest_video(settings: Settings, media: StudioMedia, original: Path, p: Probe) -> None:
    folder = original.parent
    short = PROXY_SHORT_SIDE
    scale = f"scale='if(gt(iw,ih),-2,min({short},iw))':'if(gt(iw,ih),min({short},ih),-2)',setsar=1"
    proxy = folder / "proxy.mp4"
    run_ffmpeg(
        settings,
        [
            "-i",
            str(original),
            "-map",
            "0:v:0",
            *(["-map", "0:a:0"] if p.has_audio else []),
            *NO_METADATA,
            "-vf",
            scale,
            "-fps_mode",
            "cfr",
            "-r",
            str(FPS),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "18",
            "-pix_fmt",
            "yuv420p",
            *(["-c:a", "aac", "-b:a", "160k", "-ar", "48000", "-ac", "2"] if p.has_audio else []),
            "-movflags",
            "+faststart",
            str(proxy),
        ],
    )
    if p.has_audio:
        run_ffmpeg(settings, _audio_args(proxy, folder / "audio.m4a"))
    got = probe(settings, proxy)
    media.kind = "video"
    media.width, media.height = got.width, got.height
    media.duration_ms = got.duration_ms
    media.has_audio = p.has_audio
    at = max(0.0, min(1.0, (got.duration_ms or 0) / 2000))
    run_ffmpeg(
        settings,
        [
            "-ss",
            f"{at:.3f}",
            "-i",
            str(proxy),
            "-frames:v",
            "1",
            "-vf",
            f"scale={POSTER_WIDTH}:-2",
            *NO_METADATA,
            str(folder / "poster.jpg"),
        ],
    )


def _ingest_audio(settings: Settings, media: StudioMedia, original: Path) -> None:
    out = original.parent / "audio.m4a"
    run_ffmpeg(settings, _audio_args(original, out))
    media.kind = "audio"
    media.duration_ms = probe(settings, out).duration_ms
    media.has_audio = True


def ingest(session: Session, settings: Settings, data: bytes, filename: str | None) -> StudioMedia:
    """Stores an upload and makes its stripped copies. The same file twice is one record."""
    if not data:
        raise MediaError("the file is empty")
    digest = hashlib.sha256(data).hexdigest()
    existing = session.scalars(select(StudioMedia).where(StudioMedia.sha256 == digest)).first()
    if existing is not None:
        return existing
    name = _safe_name(filename)
    media = StudioMedia(
        sha256=digest,
        kind="video",
        original_filename=name,
        original_ext=_ext(name),
        had_location=any(m in data for m in LOCATION_MARKERS),
    )
    folder = media_root(settings) / digest
    folder.mkdir(parents=True, exist_ok=True)
    original = folder / f"original.{media.original_ext}"
    original.write_bytes(data)
    try:
        img = _photo(data)
        if img is not None and getattr(img, "n_frames", 1) == 1:
            media.had_location = media.had_location or _photo_has_location(img)
            _ingest_photo(media, img, folder)
        else:
            p = probe(settings, original)
            media.had_location = media.had_location or p.has_location
            if p.has_video and (p.duration_ms or 0) > 0:
                _ingest_video(settings, media, original, p)
            elif p.has_audio:
                _ingest_audio(settings, media, original)
            else:
                raise MediaError(f"{name} is not a video, photo or audio file this Lab can read")
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    session.add(media)
    session.commit()
    return media


def users(session: Session, media: StudioMedia) -> tuple[list[Scene], list[Storyboard]]:
    scenes = list(session.scalars(select(Scene).where(Scene.media_id == media.id)))
    boards = list(session.scalars(select(Storyboard).where(Storyboard.voiceover_id == media.id)))
    return scenes, boards


def delete(session: Session, settings: Settings, media: StudioMedia) -> None:
    """Removes the media and its files. Scenes that used it lose it (a footage scene becomes
    a placeholder again); boards that used it as voiceover lose the voiceover."""
    scenes, boards = users(session, media)
    touched = {s.storyboard for s in scenes} | set(boards)
    for s in scenes:
        s.media_id = None
    for b in boards:
        b.voiceover_id = None
    for b in touched:
        b.version += 1
    folder = media_dir(settings, media)
    session.delete(media)
    session.commit()
    shutil.rmtree(folder, ignore_errors=True)
