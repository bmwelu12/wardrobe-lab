import { describe, expect, it } from "vitest";
import { frameFrom, outlinePath, outsidePath, toImagePoint } from "./geometry";

describe("isolation geometry", () => {
  it("joins polygons into one path and skips degenerate ones", () => {
    expect(
      outlinePath([
        [
          [0, 0],
          [4, 0],
          [4, 4],
        ],
        [
          [1, 1],
          [2, 2],
        ],
      ]),
    ).toBe("M0,0L4,0L4,4Z");
  });

  it("covers the frame outside the outline", () => {
    expect(outsidePath(10, 20, [])).toBe("M0,0H10V20H0Z");
  });

  it("maps screen points to working-image pixels and clamps to the image", () => {
    const box = { left: 10, top: 20, width: 200, height: 400 };
    expect(toImagePoint(110, 220, box, 768, 1024)).toEqual([384, 512]);
    expect(toImagePoint(-50, 900, box, 768, 1024)).toEqual([0, 1023]);
  });

  it("normalises a dragged frame whichever way it was drawn", () => {
    expect(frameFrom([50, 80], [10, 20])).toEqual({ x: 10, y: 20, width: 40, height: 60 });
  });
});
