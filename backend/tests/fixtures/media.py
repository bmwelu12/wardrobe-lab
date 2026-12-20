"""Generated media for Studio tests: clips (optionally with phone-style location metadata),
test tones and photos with GPS EXIF. Made with the same ffmpeg the Lab uses."""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from wardrobe_lab.config import Settings
from wardrobe_lab.services.media import run_ffmpeg

LOCATION = "+40.7128-074.0060/"
COORD = b"40.7128"


def clip(
    path: Path,
    *,
    seconds: float = 2.0,
    size: str = "1280x720",
    tone_hz: int | None = 440,
    location: bool = False,
    container: str = "mov",
) -> bytes:
    args = ["-f", "lavfi", "-i", f"testsrc2=size={size}:rate=30:duration={seconds}"]
    if tone_hz:
        args += [
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={tone_hz}:sample_rate=48000:duration={seconds}",
        ]
    args += ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-t", str(seconds)]
    if tone_hz:
        args += ["-c:a", "aac"]
    if location:
        args += [
            "-metadata",
            f"location={LOCATION}",
            "-metadata",
            f"com.apple.quicktime.location.ISO6709={LOCATION}",
            "-metadata",
            "com.apple.quicktime.make=Apple",
            "-movflags",
            "use_metadata_tags",
        ]
    out = path.with_suffix(f".{container}")
    run_ffmpeg(Settings(data_dir=path.parent), [*args, str(out)])
    return out.read_bytes()


def tone(path: Path, *, seconds: float = 3.0, hz: int = 660) -> bytes:
    out = path.with_suffix(".wav")
    run_ffmpeg(
        Settings(data_dir=path.parent),
        [
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={hz}:sample_rate=48000:duration={seconds}",
            str(out),
        ],
    )
    return out.read_bytes()


def photo_with_gps(width: int = 800, height: int = 600) -> bytes:
    img = Image.new("RGB", (width, height), (120, 80, 40))
    exif = Image.Exif()
    exif[0x0112] = 6  # orientation: rotate 90° to show upright
    gps = exif.get_ifd(0x8825)
    gps[1] = "N"
    gps[2] = (40.0, 42.0, 46.0)
    gps[3] = "W"
    gps[4] = (74.0, 0.0, 21.0)
    buf = io.BytesIO()
    img.save(buf, "JPEG", exif=exif)
    return buf.getvalue()
