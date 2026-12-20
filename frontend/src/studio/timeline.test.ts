import { describe, expect, it } from "vitest";
import { makeBoard, makeFootageScene, makeMedia, makeScene } from "../test/mockApi";
import { clipTime, frameRuns, layersAt, lengthReading } from "./timeline";

describe("board timeline", () => {
  const a = makeScene(1, "title", { duration_ms: 1000 });
  const b = makeScene(2, "closing", { duration_ms: 1000, transition: "dissolve" });
  const c = makeScene(3, "closing", { duration_ms: 2000, transition: "wipe" });
  const board = makeBoard([a, b, c]);

  it("overlaps transitions exactly as the export does", () => {
    // 30 + 30 + 60 frames, two 12-frame overlaps... capped at half of a 30-frame scene: 12.
    expect(board.timeline.scenes.map((r) => [r.start_frame, r.transition_frames])).toEqual([
      [0, 0],
      [18, 12],
      [36, 12],
    ]);
    expect(layersAt(board, board.scenes, 10).map((l) => l.scene.id)).toEqual([1]);
    const mid = layersAt(board, board.scenes, 24);
    expect(mid.map((l) => [l.scene.id, l.frame])).toEqual([
      [1, 24],
      [2, 6],
    ]);
    expect(mid[1]!.enter).toBeCloseTo(0.5);
    expect(mid[1]!.transition).toBe("dissolve");
    expect(layersAt(board, board.scenes, 30).map((l) => l.scene.id)).toEqual([2]);
    // Past the end: the last frame.
    const end = layersAt(board, board.scenes, 999);
    expect(end.map((l) => [l.scene.id, l.frame])).toEqual([[3, 59]]);
  });

  it("reads the length against 30–60 s", () => {
    expect(lengthReading(board.timeline)).toMatchObject({ verdict: "short", frames: 96 });
    const long = makeBoard(
      Array.from({ length: 5 }, (_, i) => makeScene(i + 1, "closing", { duration_ms: 15000 })),
    );
    expect(lengthReading(long.timeline).text).toBe(
      "75.0 s · 2250 frames at 30 fps · 15.0 s over the 30–60 s range",
    );
    const ok = makeBoard(
      Array.from({ length: 4 }, (_, i) => makeScene(i + 1, "closing", { duration_ms: 10000 })),
    );
    expect(lengthReading(ok.timeline).verdict).toBe("ok");
    expect(lengthReading(makeBoard([]).timeline).verdict).toBe("empty");
  });

  it("groups identical frames so each is sent once", () => {
    const drawn = [0, 1, 2, 2, 2, 2, 3, 3];
    const runs = frameRuns(
      drawn.length,
      (k) => `f${drawn[k]}`,
      (v) => v,
    );
    expect(runs.map((r) => [r.start, r.count, r.value])).toEqual([
      [0, 1, "f0"],
      [1, 1, "f1"],
      [2, 4, "f2"],
      [6, 2, "f3"],
    ]);
    expect(runs.reduce((n, r) => n + r.count, 0)).toBe(drawn.length);
  });

  it("plays the trimmed part of your clip and holds its last frame", () => {
    const s = { ...makeFootageScene(1, makeMedia(7)), trim_in_ms: 500, trim_out_ms: 1500 };
    expect(clipTime(s, 0)).toBeCloseTo(0.5);
    expect(clipTime(s, 0.5)).toBeCloseTo(1.0);
    expect(clipTime(s, 3)).toBeCloseTo(1.5 - 1 / 30);
    expect(clipTime(makeScene(2, "title"), 1)).toBeNull();
  });
});
