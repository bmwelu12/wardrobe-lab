import type { Scene, Storyboard, Timeline } from "../api/client";

/**
 * Board timing. The server computes the timeline (frames at 30 fps; a transition overlaps
 * the end of the scene before it); these helpers read it, so the preview and the MP4
 * export agree frame for frame.
 */

export const FPS = 30;

export interface Layer {
  scene: Scene;
  /** Seconds into this scene. */
  t: number;
  /** Frame index within the scene. */
  frame: number;
  /** 0–1 through the transition when this scene is arriving over the one before; else 1. */
  enter: number;
  transition: Scene["transition"];
}

/** The scenes visible at board frame `f`: one, or two during a transition (outgoing first). */
export function layersAt(board: Storyboard, scenes: Scene[], f: number): Layer[] {
  const byId = new Map(scenes.map((s) => [s.id, s]));
  const out: Layer[] = [];
  const last = board.timeline.total_frames - 1;
  const frame = Math.max(0, Math.min(last, Math.floor(f)));
  for (const row of board.timeline.scenes) {
    const scene = byId.get(row.scene_id);
    if (!scene) continue;
    if (frame < row.start_frame || frame >= row.start_frame + row.frames) continue;
    const local = frame - row.start_frame;
    const enter =
      row.transition_frames > 0 && local < row.transition_frames
        ? local / row.transition_frames
        : 1;
    out.push({ scene, t: local / FPS, frame: local, enter, transition: scene.transition });
  }
  return out;
}

/** Board seconds at which a scene starts. */
export function sceneStart(timeline: Timeline, sceneId: number): number {
  const row = timeline.scenes.find((r) => r.scene_id === sceneId);
  return row ? row.start_frame / FPS : 0;
}

export function formatSeconds(s: number): string {
  return `${s.toFixed(1)} s`;
}

export interface LengthReading {
  seconds: number;
  frames: number;
  /** Where the length falls against the series' 30–60 s range. */
  verdict: "short" | "ok" | "long" | "empty";
  text: string;
}

export function lengthReading(timeline: Timeline): LengthReading {
  const seconds = timeline.total_ms / 1000;
  const [lo, hi] = timeline.range_s as [number, number];
  const verdict =
    timeline.total_frames === 0 ? "empty" : seconds < lo ? "short" : seconds > hi ? "long" : "ok";
  const base = `${seconds.toFixed(1)} s · ${timeline.total_frames} frames at ${timeline.fps} fps`;
  const text =
    verdict === "short"
      ? `${base} · ${(lo - seconds).toFixed(1)} s under the ${lo}–${hi} s range`
      : verdict === "long"
        ? `${base} · ${(seconds - hi).toFixed(1)} s over the ${lo}–${hi} s range`
        : verdict === "empty"
          ? "No scenes yet"
          : `${base} · within ${lo}–${hi} s`;
  return { seconds, frames: timeline.total_frames, verdict, text };
}

export interface FrameRun<T> {
  start: number;
  count: number;
  value: T;
}

/**
 * Groups consecutive frames whose drawing is identical, so each distinct frame is
 * rasterised and sent once. Most of a scene is its settled frame; only entrances move.
 */
export function frameRuns<T>(frames: number, draw: (frame: number) => T, key: (v: T) => string) {
  const runs: FrameRun<T>[] = [];
  let prevKey: string | null = null;
  for (let k = 0; k < frames; k++) {
    const value = draw(k);
    const id = key(value);
    const last = runs[runs.length - 1];
    if (last && id === prevKey) last.count += 1;
    else runs.push({ start: k, count: 1, value });
    prevKey = id;
  }
  return runs;
}

/** Where your clip should be (seconds into the proxy) at scene time `t`; the last frame
 * is held once the trimmed part has played. */
export function clipTime(scene: Scene, t: number): number | null {
  const m = scene.data.media;
  if (!m || m.kind !== "video" || !m.duration_ms) return null;
  const end = Math.min(scene.trim_out_ms ?? m.duration_ms, m.duration_ms) / 1000;
  const start = scene.trim_in_ms / 1000;
  return Math.min(start + t, Math.max(start, end - 1 / FPS));
}
