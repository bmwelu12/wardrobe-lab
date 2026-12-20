import { afterEach, describe, expect, it, vi } from "vitest";
import { makeBoard, makeFootageScene, makeScene, mockApi } from "../test/mockApi";

vi.mock("./export", async (orig) => {
  const real = await orig<typeof import("./export")>();
  return {
    ...real,
    // Draws a frame without fonts or photographs (no network, no canvas in jsdom).
    frameDrawer: async (scene: { id: number }) => (t: number, overlay: boolean) =>
      `${scene.id}:${overlay}:${Math.min(t, 0.2).toFixed(2)}`,
    rasterise: async (svg: string) => new Blob([svg], { type: "image/png" }),
  };
});

const { renderVideo } = await import("./video");

describe("renderVideo", () => {
  afterEach(() => vi.unstubAllGlobals());
  const opts = {
    format: "9:16" as const,
    ground: "ivory" as const,
    zone: { preset: "tiktok", top: 150, right: 130, bottom: 384, left: 60 },
    date: "2026-12-20",
  };

  it("sends each distinct frame once, then encodes and waits for the file", async () => {
    const board = makeBoard([
      makeScene(1, "title", { duration_ms: 1000 }),
      makeScene(2, "closing", { duration_ms: 1000 }),
    ]);
    let polls = 0;
    const { calls } = mockApi({
      "POST /api/studio/renders": {
        id: 5,
        status: "receiving",
        overlay_frames: false,
        scenes: [
          { scene_id: 1, label: "s01_title", frames: 30, start_frame: 0 },
          { scene_id: 2, label: "s02_closing", frames: 30, start_frame: 30 },
        ],
      },
      "PUT /api/studio/renders/5/frames": { received: 1 },
      "POST /api/studio/renders/5/encode": { id: 5, status: "encoding", progress: 0 },
      "GET /api/studio/renders/5": () =>
        ++polls < 2
          ? { id: 5, status: "encoding", progress: 0.5 }
          : { id: 5, status: "done", progress: 1, files: ["sequence.mp4"] },
    });
    const progress: string[] = [];
    const r = await renderVideo(
      board,
      board.scenes,
      opts,
      { scope: "board" },
      "2026-12-20T00:00:00Z",
      (p) => progress.push(p.stage),
      async () => undefined,
    );
    expect(r.status).toBe("done");
    const create = calls.find((c) => c.method === "POST" && c.path === "/api/studio/renders")!;
    expect(create.body).toMatchObject({
      storyboard_id: 1,
      storyboard_version: 1,
      scope: "board",
      labels: { "1": "s01_title", "2": "s02_closing" },
    });
    expect((create.body as { sources_text: string }).sources_text).toContain("THE WARDROBE LAB");
    // Frames 0–5 move (t < 0.2 s), then one settled frame covers the rest: 7 sends a scene.
    const puts = calls.filter((c) => c.method === "PUT").map((c) => c.path);
    expect(puts).toHaveLength(14);
    expect(puts[6]).toBe("/api/studio/renders/5/frames?scene_id=1&layer=video&start=6&count=24");
    expect(progress).toContain("encoding");
    expect(progress[progress.length - 1]).toBe("done");
  });

  it("refuses a board with a placeholder before asking the server", async () => {
    const board = makeBoard([makeScene(1, "title"), makeFootageScene(2, null)]);
    const { calls } = mockApi({});
    await expect(renderVideo(board, board.scenes, opts, { scope: "board" }, "now")).rejects.toThrow(
      /Scenes 2 cannot be exported yet: Your footage here/,
    );
    expect(calls).toHaveLength(0);
  });

  it("reports a failed encode", async () => {
    const board = makeBoard([makeScene(1, "title", { duration_ms: 500 })]);
    mockApi({
      "POST /api/studio/renders": {
        id: 6,
        status: "receiving",
        overlay_frames: false,
        scenes: [{ scene_id: 1, label: "s01_title", frames: 15, start_frame: 0 }],
      },
      "PUT /api/studio/renders/6/frames": { received: 1 },
      "POST /api/studio/renders/6/encode": {
        id: 6,
        status: "failed",
        error: "ffmpeg failed: x",
        progress: 0,
      },
    });
    await expect(
      renderVideo(board, board.scenes, opts, { scope: "scene", sceneId: 1 }, "now"),
    ).rejects.toThrow("The render failed: ffmpeg failed: x");
  });
});
