import { describe, expect, it } from "vitest";
import tailwindConfig from "../../tailwind.config";
import { contrastRatio, palette, relativeLuminance, textPairings } from "./tokens";

describe("contrast maths", () => {
  it("matches the WCAG reference values", () => {
    expect(relativeLuminance("#FFFFFF")).toBeCloseTo(1, 6);
    expect(relativeLuminance("#000000")).toBe(0);
    expect(contrastRatio("#000000", "#FFFFFF")).toBeCloseTo(21, 6);
    expect(contrastRatio("#777777", "#FFFFFF")).toBeCloseTo(4.48, 2);
  });
});

describe("palette", () => {
  it.each(textPairings)("%s text on %s reaches 4.5 : 1", (fg, bg) => {
    expect(contrastRatio(palette[fg], palette[bg])).toBeGreaterThanOrEqual(4.5);
  });
});

describe("tailwind theme enforces DESIGN.md", () => {
  it("has only the palette colours", () => {
    const colours = Object.keys(tailwindConfig.theme.colors).filter(
      (c) => c !== "transparent" && c !== "current",
    );
    expect(colours.sort()).toEqual(Object.keys(palette).sort());
  });

  it("has square corners except the circular swatch radius", () => {
    expect(tailwindConfig.theme.borderRadius).toEqual({ none: "0", DEFAULT: "0", full: "9999px" });
  });

  it("disables shadows and gradients", () => {
    const off = tailwindConfig.corePlugins;
    expect(off.boxShadow).toBe(false);
    expect(off.dropShadow).toBe(false);
    expect(off.gradientColorStops).toBe(false);
    expect(off.backgroundImage).toBe(false);
  });
});
