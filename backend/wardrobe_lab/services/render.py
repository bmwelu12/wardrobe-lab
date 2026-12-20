"""Video renders of a storyboard (or one scene), encoded on this machine.

The browser draws every frame from the same SVG templates as the preview and sends each
distinct frame once, with how many frames it lasts (most of a scene is a settled frame;
only entrances move). This service lays the frames out as a numbered sequence (hard links
for repeats), then ffmpeg:

1. encodes each scene into a lossless segment: the frames alone, or the frames laid over
   your trimmed clip (the clip's last frame is held if the scene runs longer);
2. mixes the sound: each clip's own audio (unless muted) at its scene's start, and the
   voiceover at its offset and volume;
3. joins the segments with the scenes' transitions (cut; dissolve; wipe, with a hairline
   along the wipe's edge) and encodes the MP4: H.264, 30 fps, AAC, no metadata.

Everything is written to data/studio/exports/<id>/ and nothing leaves the machine. The
manifest records the inputs (scenes, bindings, media hashes, trims, ffmpeg version), not
a file hash: encoders can produce different bytes from the same frames.
"""

from __future__ import annotations

import io
import json
import os
import re
import shutil
import subprocess
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from PIL import Image, UnidentifiedImageError
from sqlalchemy.orm import Session, sessionmaker

from wardrobe_lab import __version__
from wardrobe_lab.config import Settings
from wardrobe_lab.services import media as media_svc
from wardrobe_lab.services import studio
from wardrobe_lab.storage.models import Scene, Storyboard, StudioExport, StudioMedia

FPS = studio.FPS
SIZES = {"9:16": (1080, 1920), "4:5": (1080, 1350), "1:1": (1080, 1080)}
HAIR = {"ivory": "#3A2A21", "espresso": "#D8CCB8"}  # the scene frame's hairline colour
LABEL = re.compile(r"^[a-z0-9][a-z0-9_-]{0,80}$")
FINAL_VIDEO = ["-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p"]
FINAL_AUDIO = ["-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2"]
LOSSLESS = ["-c:v", "libx264", "-preset", "ultrafast", "-qp", "0", "-pix_fmt", "yuv420p"]


class RenderError(ValueError):
    pass


class RenderBlocked(RenderError):
    def __init__(self, reasons: list[str]) -> None:
        super().__init__("; ".join(reasons))
        self.reasons = reasons


def export_dir(settings: Settings, export_id: int) -> Path:
    return settings.data_dir / "studio" / "exports" / str(int(export_id))


def _label(scene: Scene) -> str:
    return f"s{scene.position + 1:02d}_{scene.template}"


def blocked_reasons(session: Session, scenes: list[Scene]) -> list[str]:
    """Why these scenes cannot be rendered: placeholders and scenes without their data.
    (The browser adds its own text checks: unknown tokens, typed numbers.)"""
    reasons = []
    for s in scenes:
        r = studio.resolve(session, s)
        for issue in r.issues:
            if issue["level"] == "block":
                label = (
                    studio.TEMPLATES[s.template].label
                    if s.template in studio.TEMPLATES
                    else s.template
                )
                reasons.append(f"Scene {s.position + 1:02d} ({label}): {issue['message']}")
    return reasons


def _ink_ground(board: Storyboard, scene: Scene) -> str:
    # A template laid over your clip or photo uses the espresso inks (R8.16).
    return "espresso" if scene.media is not None else board.ground


def plan(
    session: Session,
    settings: Settings,
    board: Storyboard,
    *,
    scope: str,
    scene_id: int | None,
    labels: dict[int, str],
    overlay_frames: bool,
    per_scene: bool,
    manifest: dict[str, Any],
    sources_text: str,
    captions: str,
) -> StudioExport:
    """Checks the board can be rendered and returns the export the browser sends frames to."""
    scenes = sorted(board.scenes, key=lambda s: s.position)
    if scope == "scene":
        scenes = [s for s in scenes if s.id == scene_id]
        if not scenes:
            raise RenderError(f"scene {scene_id} is not on this board")
    if not scenes:
        raise RenderError("the board has no scenes")
    reasons = blocked_reasons(session, scenes)
    if reasons:
        raise RenderBlocked(reasons)
    tl = studio.timeline(board)
    by_id = {row["scene_id"]: row for row in tl["scenes"]}
    rows = []
    for s in scenes:
        t = by_id[s.id]
        label = labels.get(s.id) or _label(s)
        if not LABEL.fullmatch(label):
            raise RenderError(f"bad file label {label!r}")
        window = studio.clip_window(s)
        m = s.media
        rows.append(
            {
                "scene_id": s.id,
                "position": s.position,
                "label": label,
                "template": s.template,
                "frames": t["frames"],
                "board_start_frame": t["start_frame"],
                "start_frame": t["start_frame"] if scope == "board" else 0,
                "transition": s.transition if scope == "board" else "cut",
                "transition_frames": t["transition_frames"] if scope == "board" else 0,
                "hair": HAIR[_ink_ground(board, s)],
                # Over a clip the browser sends frames with transparency (the scrim and the
                # graphics); otherwise opaque frames (the ground, or your photo, included).
                "over_clip": window is not None,
                "clip": {
                    "media_id": m.id,
                    "sha256": m.sha256,
                    "in_ms": window[0],
                    "out_ms": window[1],
                    "has_audio": m.has_audio,
                    "mute": s.mute,
                }
                if window is not None and m is not None
                else None,
                "photo": {"media_id": m.id, "sha256": m.sha256}
                if m is not None and m.kind == "photo"
                else None,
            }
        )
    total = tl["total_frames"] if scope == "board" else rows[0]["frames"]
    vo = board.voiceover
    width, height = SIZES[board.format]
    export = StudioExport(
        storyboard_id=board.id,
        storyboard_version=board.version,
        kind="mp4",
        scope=scope,
        scene_id=scene_id if scope == "scene" else None,
        format=board.format,
        settings={
            "fps": FPS,
            "width": width,
            "height": height,
            "ground": board.ground,
            "total_frames": total,
            "overlay_frames": overlay_frames,
            "per_scene": per_scene or scope == "scene",
            "scenes": rows,
            "voiceover": {
                "media_id": vo.id,
                "sha256": vo.sha256,
                "offset_ms": board.voiceover_offset_ms,
                "volume": board.voiceover_volume,
            }
            if vo is not None
            else None,
            "sources_text": sources_text,
            "captions": captions,
        },
        manifest=manifest,
        files=[],
    )
    session.add(export)
    session.commit()
    export_dir(settings, export.id).mkdir(parents=True, exist_ok=True)
    return export


def _scene_row(export: StudioExport, scene_id: int) -> dict[str, Any]:
    for row in export.settings["scenes"]:
        if row["scene_id"] == scene_id:
            return dict(row)
    raise RenderError(f"scene {scene_id} is not in this render")


def _frames_dir(settings: Settings, export: StudioExport, scene_id: int, layer: str) -> Path:
    return export_dir(settings, export.id) / "frames" / str(int(scene_id)) / layer


def receive_frames(
    settings: Settings,
    export: StudioExport,
    *,
    scene_id: int,
    layer: str,
    start: int,
    count: int,
    png: bytes,
) -> int:
    """Stores one distinct frame shown for `count` frames from `start`. Returns how many
    frames of that scene's layer are now in place."""
    if export.status != "receiving":
        raise RenderError(f"this render is {export.status}, not receiving frames")
    row = _scene_row(export, scene_id)
    if layer not in ("video", "overlay") or (
        layer == "overlay" and not export.settings["overlay_frames"]
    ):
        raise RenderError(f"this render takes no {layer!r} frames")
    if count < 1 or start < 0 or start + count > row["frames"]:
        raise RenderError(f"frames {start}–{start + count - 1} are outside 0–{row['frames'] - 1}")
    try:
        img = Image.open(io.BytesIO(png))
        size, fmt = img.size, img.format
    except (UnidentifiedImageError, OSError) as exc:
        raise RenderError("a frame must be a PNG") from exc
    want = (export.settings["width"], export.settings["height"])
    if fmt != "PNG" or size != want:
        raise RenderError(
            f"a frame must be a {want[0]} × {want[1]} PNG (got {size[0]} × {size[1]})"
        )
    folder = _frames_dir(settings, export, scene_id, layer)
    folder.mkdir(parents=True, exist_ok=True)
    unique = folder / f"u{start:05d}.png"
    unique.write_bytes(png)
    for k in range(start, start + count):
        target = folder / f"f{k:05d}.png"
        target.unlink(missing_ok=True)
        try:
            os.link(unique, target)
        except OSError:  # a file system without hard links
            shutil.copyfile(unique, target)
    return len(list(folder.glob("f*.png")))


def missing_frames(settings: Settings, export: StudioExport) -> list[str]:
    out = []
    layers = ["video", "overlay"] if export.settings["overlay_frames"] else ["video"]
    for row in export.settings["scenes"]:
        for layer in layers:
            folder = _frames_dir(settings, export, row["scene_id"], layer)
            have = {p.name for p in folder.glob("f*.png")} if folder.exists() else set()
            gaps = [k for k in range(row["frames"]) if f"f{k:05d}.png" not in have]
            if gaps:
                out.append(f"{row['label']} {layer}: {len(gaps)} of {row['frames']} frames missing")
    return out


# --- encoding -------------------------------------------------------------------------


@dataclass
class _Ctx:
    settings: Settings
    export: StudioExport
    root: Path
    width: int
    height: int

    def media_file(self, session: Session, media_id: int, name: str) -> Path:
        m = session.get(StudioMedia, media_id)
        if m is None:
            raise RenderError(f"media {media_id} was deleted during the render")
        path = media_svc.media_dir(self.settings, m) / name
        if not path.exists():
            raise RenderError(f"media {media_id} has no {name}")
        return path

    def ff(self, args: list[str]) -> str:
        return media_svc.run_ffmpeg(self.settings, args)


def _segment(session: Session, c: _Ctx, row: dict[str, Any]) -> Path:
    """One scene as a lossless 30 fps segment of exactly `frames` frames."""
    n = row["frames"]
    frames = str(c.root / "frames" / str(row["scene_id"]) / "video" / "f%05d.png")
    out = c.root / "segments" / f"{row['scene_id']}.mkv"
    out.parent.mkdir(parents=True, exist_ok=True)
    seq = ["-framerate", str(FPS), "-start_number", "0", "-i", frames]
    clip = row["clip"]
    if clip is None:
        c.ff([*seq, "-frames:v", str(n), "-vf", "setsar=1,format=yuv420p", *LOSSLESS, str(out)])
        return out
    proxy = c.media_file(session, clip["media_id"], "proxy.mp4")
    play_s = min(clip["out_ms"] - clip["in_ms"], n * 1000 / FPS) / 1000
    w, h = c.width, c.height
    graph = (
        f"[0:v]fps={FPS},scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},"
        f"setsar=1,tpad=stop_mode=clone:stop_duration={n / FPS:.3f},trim=end_frame={n},"
        "setpts=PTS-STARTPTS[bg];"
        "[1:v]format=rgba[fg];"
        "[bg][fg]overlay=0:0:format=auto:shortest=0,format=yuv420p[v]"
    )
    c.ff(
        [
            "-ss",
            f"{clip['in_ms'] / 1000:.3f}",
            "-t",
            f"{play_s:.3f}",
            "-i",
            str(proxy),
            *seq,
            "-filter_complex",
            graph,
            "-map",
            "[v]",
            "-an",
            "-frames:v",
            str(n),
            *LOSSLESS,
            str(out),
        ]
    )
    return out


def _mix(session: Session, c: _Ctx, rows: list[dict[str, Any]], total_frames: int) -> Path:
    """The whole sound track as a WAV: clip audio at each scene's start, plus voiceover."""
    total_s = total_frames / FPS
    inputs: list[str] = []
    chains: list[str] = []
    for row in rows:
        clip = row["clip"]
        if clip is None or not clip["has_audio"] or clip["mute"]:
            continue
        play_s = min(clip["out_ms"] - clip["in_ms"], row["frames"] * 1000 / FPS) / 1000
        k = len(inputs) // 6
        inputs += [
            "-ss",
            f"{clip['in_ms'] / 1000:.3f}",
            "-t",
            f"{play_s:.3f}",
            "-i",
            str(c.media_file(session, clip["media_id"], "audio.m4a")),
        ]
        delay = round(row["start_frame"] * 1000 / FPS)
        fade = min(0.05, play_s / 4)
        chains.append(
            f"[{k}:a]aresample=48000,afade=t=in:d={fade:.3f},"
            f"afade=t=out:st={max(0.0, play_s - fade):.3f}:d={fade:.3f},"
            f"adelay={delay}|{delay}[a{k}]"
        )
    vo = c.export.settings.get("voiceover")
    if vo:
        offset = vo["offset_ms"]
        if c.export.scope == "scene":  # the voiceover sits on the board's timeline
            offset -= round(rows[0]["board_start_frame"] * 1000 / FPS)
        k = len(inputs) // 6
        skip = max(0, -offset) / 1000
        inputs += [
            "-ss",
            f"{skip:.3f}",
            "-t",
            f"{total_s:.3f}",
            "-i",
            str(c.media_file(session, vo["media_id"], "audio.m4a")),
        ]
        delay = max(0, offset)
        chains.append(
            f"[{k}:a]aresample=48000,volume={vo['volume']:.3f},adelay={delay}|{delay}[a{k}]"
        )
    out = c.root / "mix.wav"
    n = len(chains)
    if n == 0:
        c.ff(
            [
                "-f",
                "lavfi",
                "-i",
                "anullsrc=r=48000:cl=stereo",
                "-t",
                f"{total_s:.3f}",
                "-c:a",
                "pcm_s16le",
                str(out),
            ]
        )
        return out
    labels = "".join(f"[a{k}]" for k in range(n))
    graph = (
        ";".join(chains) + f";{labels}amix=inputs={n}:normalize=0:duration=longest,"
        f"aformat=sample_rates=48000:channel_layouts=stereo,apad,atrim=0:{total_s:.3f}[mix]"
    )
    c.ff(
        [
            *inputs,
            "-filter_complex",
            graph,
            "-map",
            "[mix]",
            "-t",
            f"{total_s:.3f}",
            "-c:a",
            "pcm_s16le",
            str(out),
        ]
    )
    return out


def _sequence(
    c: _Ctx, rows: list[dict[str, Any]], segments: list[Path], mix: Path, out: Path
) -> None:
    """Joins the segments with their transitions and encodes the final MP4."""
    inputs: list[str] = []
    for seg in segments:
        inputs += ["-i", str(seg)]
    inputs += ["-i", str(mix)]
    parts = [
        f"[{i}:v]settb=1/{FPS},fps={FPS},format=yuv420p,setsar=1[v{i}]" for i in range(len(rows))
    ]
    acc = "v0"
    for i in range(1, len(rows)):
        row = rows[i]
        t = row["transition_frames"]
        nxt = f"x{i}"
        if t == 0:
            # concat hands on a 1/1000000 timebase, which a later xfade refuses.
            parts.append(f"[{acc}][v{i}]concat=n=2:v=1:a=0,settb=1/{FPS},fps={FPS}[{nxt}]")
        else:
            kind = "fade" if row["transition"] == "dissolve" else "wipeleft"
            parts.append(
                f"[{acc}][v{i}]xfade=transition={kind}:duration={t / FPS:.4f}:"
                f"offset={row['start_frame'] / FPS:.4f},settb=1/{FPS},fps={FPS}[{nxt}]"
            )
        acc = nxt
    # A hairline rides the edge of each wipe (the incoming scene enters from the right).
    for i, row in enumerate(rows):
        if i == 0 or row["transition"] != "wipe" or row["transition_frames"] == 0:
            continue
        t0 = row["start_frame"] / FPS
        d = row["transition_frames"] / FPS
        line = f"hair{i}"
        parts.append(f"color=c={row['hair']}:s=2x{c.height}:r={FPS}[{line}]")
        parts.append(
            f"[{acc}][{line}]overlay=x='W*(1-(t-{t0:.4f})/{d:.4f})-1':y=0:"
            f"enable='between(t,{t0:.4f},{t0 + d:.4f})':shortest=1:eval=frame[h{i}]"
        )
        acc = f"h{i}"
    total = c.export.settings["total_frames"]
    c.ff(
        [
            *inputs,
            "-filter_complex",
            ";".join(parts),
            "-map",
            f"[{acc}]",
            "-map",
            f"{len(rows)}:a",
            "-frames:v",
            str(total),
            "-r",
            str(FPS),
            *FINAL_VIDEO,
            *FINAL_AUDIO,
            "-t",
            f"{total / FPS:.4f}",
            *media_svc.NO_METADATA,
            "-movflags",
            "+faststart",
            str(out),
        ]
    )


def _scene_mp4(c: _Ctx, row: dict[str, Any], segment: Path, mix: Path, out: Path) -> None:
    start = row["start_frame"] / FPS
    n = row["frames"]
    c.ff(
        [
            "-i",
            str(segment),
            "-ss",
            f"{start:.4f}",
            "-t",
            f"{n / FPS:.4f}",
            "-i",
            str(mix),
            "-map",
            "0:v",
            "-map",
            "1:a",
            "-frames:v",
            str(n),
            "-r",
            str(FPS),
            *FINAL_VIDEO,
            *FINAL_AUDIO,
            "-t",
            f"{n / FPS:.4f}",
            *media_svc.NO_METADATA,
            "-movflags",
            "+faststart",
            str(out),
        ]
    )


def ffmpeg_version(settings: Settings) -> str:
    proc = subprocess.run(
        [media_svc.ffmpeg_exe(settings), "-version"], capture_output=True, text=True, check=False
    )
    first = proc.stdout.splitlines()[:1]
    return first[0] if first else "ffmpeg"


def _video_manifest(c: _Ctx, rows: list[dict[str, Any]]) -> dict[str, Any]:
    s = c.export.settings
    return {
        "storyboard_version": c.export.storyboard_version,
        "scope": c.export.scope,
        "fps": FPS,
        "size": [c.width, c.height],
        "total_frames": s["total_frames"],
        "duration_s": round(s["total_frames"] / FPS, 3),
        "encoder": "H.264 (libx264, crf 18, yuv420p) + AAC 192 kb/s, 48 kHz; metadata stripped",
        "ffmpeg": ffmpeg_version(c.settings),
        "app_version": __version__,
        "scenes": [
            {
                k: row[k]
                for k in (
                    "label",
                    "template",
                    "start_frame",
                    "frames",
                    "transition",
                    "transition_frames",
                    "clip",
                    "photo",
                )
            }
            for row in rows
        ],
        "voiceover": s.get("voiceover"),
        "note": "Your clips, photos and voiceover are your footage, not measurements. "
        "They were read from stripped copies; location and other metadata were removed.",
    }


def _video_text(v: dict[str, Any]) -> str:
    lines = [
        "",
        "VIDEO",
        f"  {v['duration_s']:.2f} s · {v['total_frames']} frames at {v['fps']} fps · "
        f"{v['size'][0]} × {v['size'][1]} · storyboard version {v['storyboard_version']}",
        f"  {v['encoder']}",
        f"  {v['ffmpeg']}",
    ]
    for sc in v["scenes"]:
        line = f"  {sc['label']}: frames {sc['start_frame']}–{sc['start_frame'] + sc['frames'] - 1}"
        if sc["transition_frames"]:
            line += f", {sc['transition']} in over {sc['transition_frames']} frames"
        if sc["clip"]:
            cl = sc["clip"]
            span = f"{cl['in_ms'] / 1000:.1f}–{cl['out_ms'] / 1000:.1f} s"
            muted = " (muted)" if cl["mute"] else ""
            line += f", your clip {cl['sha256'][:12]} {span}{muted}"
        if sc["photo"]:
            line += f", your photo {sc['photo']['sha256'][:12]}"
        lines.append(line)
    if v["voiceover"]:
        vo = v["voiceover"]
        lines.append(
            f"  voiceover {vo['sha256'][:12]} from {vo['offset_ms'] / 1000:.1f} s, "
            f"volume {vo['volume']:.2f}"
        )
    lines += [f"  {v['note']}", ""]
    return "\n".join(lines)


def _bundle(c: _Ctx, rows: list[dict[str, Any]], files: list[str]) -> None:
    out = c.root / "bundle.zip"
    with zipfile.ZipFile(out, "w") as z:
        for name in files:
            z.write(c.root / name, name, compress_type=zipfile.ZIP_STORED)
        for name in ("sources.json", "sources.txt", "captions.txt"):
            z.write(c.root / name, name, compress_type=zipfile.ZIP_DEFLATED)
        if c.export.settings["overlay_frames"]:
            for row in rows:
                folder = c.root / "frames" / str(row["scene_id"]) / "overlay"
                for k in range(row["frames"]):
                    z.write(
                        folder / f"f{k:05d}.png",
                        f"overlay/{row['label']}/{row['label']}_{k:05d}.png",
                        compress_type=zipfile.ZIP_STORED,
                    )


def _set(session: Session, export: StudioExport, **values: Any) -> None:
    for k, v in values.items():
        setattr(export, k, v)
    session.commit()


def encode(session: Session, settings: Settings, export: StudioExport) -> None:
    """Encodes a render whose frames are all in place. Failures are stored on the export."""
    root = export_dir(settings, export.id)
    c = _Ctx(settings, export, root, export.settings["width"], export.settings["height"])
    rows: list[dict[str, Any]] = list(export.settings["scenes"])
    try:
        gaps = missing_frames(settings, export)
        if gaps:
            raise RenderError("; ".join(gaps))
        _set(session, export, status="encoding", progress=0.0, error=None)
        steps = len(rows) + 3
        segments = []
        for i, row in enumerate(rows):
            segments.append(_segment(session, c, row))
            _set(session, export, progress=(i + 1) / steps)
        mix = _mix(session, c, rows, export.settings["total_frames"])
        files: list[str] = []
        if export.scope == "board":
            _sequence(c, rows, segments, mix, root / "sequence.mp4")
            files.append("sequence.mp4")
        _set(session, export, progress=(len(rows) + 1) / steps)
        if export.settings["per_scene"]:
            (root / "scenes").mkdir(exist_ok=True)
            for row, seg in zip(rows, segments, strict=True):
                name = f"scenes/{row['label']}.mp4"
                _scene_mp4(c, row, seg, mix, root / name)
                files.append(name)
        _set(session, export, progress=(len(rows) + 2) / steps)
        video = _video_manifest(c, rows)
        manifest = {**export.manifest, "video": video}
        (root / "sources.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
        (root / "sources.txt").write_text(
            str(export.settings.get("sources_text") or "") + _video_text(video)
        )
        (root / "captions.txt").write_text(str(export.settings.get("captions") or ""))
        _bundle(c, rows, files)
        files += ["sources.json", "sources.txt", "captions.txt", "bundle.zip"]
        _set(
            session,
            export,
            status="done",
            progress=1.0,
            files=files,
            manifest=manifest,
            finished_at=datetime.now(UTC),
        )
    except (RenderError, media_svc.MediaError, OSError) as exc:
        _set(session, export, status="failed", error=str(exc), finished_at=datetime.now(UTC))
    finally:
        for tmp in ("frames", "segments", "mix.wav"):
            p = root / tmp
            if p.is_dir():
                shutil.rmtree(p, ignore_errors=True)
            else:
                p.unlink(missing_ok=True)


def encode_in_background(
    factory: sessionmaker[Session], settings: Settings, export_id: int
) -> None:
    with factory() as session:
        export = session.get(StudioExport, export_id)
        if export is not None:
            encode(session, settings, export)


def served(settings: Settings, export: StudioExport, name: str) -> Path | None:
    if export.status != "done" or name not in export.files:
        return None
    path = export_dir(settings, export.id) / name
    return path if path.is_file() else None
