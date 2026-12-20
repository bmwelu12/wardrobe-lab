import { api, type Render, type Scene, type Storyboard } from "../api/client";
import { captionsText, frameDrawer, rasterise, type ExportOptions } from "./export";
import { buildManifest, checkScene, sceneLabel, sourcesText } from "./manifest";
import { FPS, frameRuns } from "./timeline";
import type { Format } from "./formats";

export interface VideoOptions {
  scope: "board" | "scene";
  sceneId?: number;
  overlayFrames?: boolean;
  perScene?: boolean;
}

export interface VideoProgress {
  stage: "frames" | "encoding" | "done";
  /** 0–1 */
  share: number;
  text: string;
}

/**
 * Renders a board (or one scene) to MP4 on this machine: the browser draws each distinct
 * frame from the same templates as the preview and sends it once with its run length; the
 * local backend lays the frames over your clips, mixes the sound and encodes with ffmpeg.
 * Refuses (throws) if any scene in scope is blocked.
 */
export async function renderVideo(
  board: Storyboard,
  scenes: Scene[],
  o: Omit<ExportOptions, "overlay" | "t">,
  v: VideoOptions,
  exportedAt: string,
  onProgress: (p: VideoProgress) => void = () => undefined,
  wait: (ms: number) => Promise<void> = (ms) => new Promise((r) => setTimeout(r, ms)),
): Promise<Render> {
  const inScope = v.scope === "scene" ? scenes.filter((s) => s.id === v.sceneId) : scenes;
  const blocked = inScope.filter((s) => !checkScene(s).ok);
  if (blocked.length)
    throw new Error(
      `Scenes ${blocked.map((s) => s.position + 1).join(", ")} cannot be exported yet: ${blocked
        .flatMap((s) => checkScene(s).reasons)
        .join("; ")}`,
    );
  const manifest = buildManifest(board, inScope, o.format, exportedAt);
  const render = await api.createRender({
    storyboard_id: board.id,
    storyboard_version: board.version,
    scope: v.scope,
    scene_id: v.sceneId ?? null,
    labels: Object.fromEntries(inScope.map((s) => [String(s.id), sceneLabel(s)])),
    overlay_frames: !!v.overlayFrames,
    per_scene: !!v.perScene,
    manifest,
    sources_text: sourcesText(manifest),
    captions: captionsText(board, inScope),
  });
  const byId = new Map(inScope.map((s) => [s.id, s]));
  const layers: Array<"video" | "overlay"> = render.overlay_frames
    ? ["video", "overlay"]
    : ["video"];
  const totalFrames = render.scenes.reduce((n, s) => n + s.frames, 0) * layers.length;
  let done = 0;
  for (const row of render.scenes) {
    const scene = byId.get(row.scene_id);
    if (!scene) throw new Error(`scene ${row.scene_id} is not on this board`);
    const draw = await frameDrawer(scene, o);
    for (const layer of layers) {
      // Over your clip the frame is transparent where the clip shows (the scrim and text);
      // the overlay layer never has a ground.
      const runs = frameRuns(
        row.frames,
        (k) => draw(k / FPS, layer === "overlay"),
        (svg) => svg,
      );
      for (const run of runs) {
        const png = await rasterise(run.value, o.format as Format);
        await api.putFrames(render.id, row.scene_id, layer, run.start, run.count, png);
        done += run.count;
        onProgress({
          stage: "frames",
          share: (done / totalFrames) * 0.5,
          text: `Drawing ${row.label}: frame ${run.start + run.count} of ${row.frames}`,
        });
      }
    }
  }
  let r = await api.encodeRender(render.id);
  while (r.status === "encoding" || r.status === "receiving") {
    onProgress({
      stage: "encoding",
      share: 0.5 + r.progress * 0.5,
      text: `Encoding on this machine… ${Math.round(r.progress * 100)}%`,
    });
    await wait(700);
    r = await api.getRender(render.id);
  }
  if (r.status === "failed") throw new Error(`The render failed: ${r.error ?? "unknown error"}`);
  onProgress({ stage: "done", share: 1, text: "Done" });
  return r;
}

export function renderFileUrl(render: Render, name: string): string {
  return `/api/studio/renders/${render.id}/files/${name}`;
}
