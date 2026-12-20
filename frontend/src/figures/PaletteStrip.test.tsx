import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { PaletteStrip, layoutStrip } from "./PaletteStrip";

describe("layoutStrip", () => {
  it("gives each cluster a width proportional to its share", () => {
    const segs = layoutStrip(
      [
        { hex: "#000000", share: 0.5 },
        { hex: "#808080", share: 0.3 },
        { hex: "#FFFFFF", share: 0.2 },
      ],
      1000,
    );
    expect(segs.map((s) => [s.x, s.width])).toEqual([
      [0, 500],
      [500, 300],
      [800, 200],
    ]);
  });

  it("refuses shares that do not add up to 1", () => {
    expect(() => layoutStrip([{ hex: "#000000", share: 0.7 }], 100)).toThrow(/sum to 1/);
    expect(() => layoutStrip([], 100)).toThrow(/sum to 1/);
  });
});

describe("PaletteStrip", () => {
  it("labels segments with share and HEX", () => {
    render(
      <PaletteStrip
        title="test palette"
        clusters={[
          { hex: "#c49a6c", share: 0.6 },
          { hex: "#3b2a20", share: 0.4 },
        ]}
      />,
    );
    expect(screen.getByRole("img", { name: "test palette" })).toBeInTheDocument();
    expect(screen.getAllByTestId("palette-segment")).toHaveLength(2);
    expect(screen.getByText("60.0%")).toBeInTheDocument();
    expect(screen.getByText("#C49A6C")).toBeInTheDocument();
  });
});
