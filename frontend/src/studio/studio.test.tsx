import { describe, expect, it } from "vitest";
import { render } from "@testing-library/react";
import {
  makeBoard,
  makeFootageScene,
  makeInsightScene,
  makeMedia,
  makeOutfitScene,
  makeScene,
} from "../test/mockApi";
import { defaultZone, FORMATS, inside, safeRect, type Format } from "./formats";
import { buildManifest, checkScene, sourcesText } from "./manifest";
import { renderScene } from "./SceneSvg";
import { stripSegments } from "./templates/swatches";
import { provenanceKind, sceneKinds } from "./templates/frame";
import { sceneImages } from "./export";
import { fillTokens, lintText } from "./tokens";

const date = "2026-12-20";

describe("formats", () => {
  it("has the exact platform sizes", () => {
    expect(FORMATS["9:16"]).toMatchObject({ width: 1080, height: 1920 });
    expect(FORMATS["4:5"]).toMatchObject({ width: 1080, height: 1350 });
    expect(FORMATS["1:1"]).toMatchObject({ width: 1080, height: 1080 });
  });

  it("derives the safe rectangle from the margins", () => {
    const z = defaultZone("9:16");
    expect(safeRect("9:16", z)).toEqual({
      x: z.left,
      y: z.top,
      width: 1080 - z.left - z.right,
      height: 1920 - z.top - z.bottom,
    });
    expect(
      inside({ x: 10, y: 10, width: 5, height: 5 }, { x: 0, y: 0, width: 20, height: 20 }),
    ).toBe(true);
    expect(
      inside({ x: 10, y: 10, width: 15, height: 5 }, { x: 0, y: 0, width: 20, height: 20 }),
    ).toBe(false);
  });
});

describe("tokens", () => {
  const tokens = makeScene(1, "colour").tokens;

  it("fills known tokens and reports unknown ones", () => {
    const f = fillTokens("{k} colours, {share.1} {nope}", tokens);
    expect(f.text).toBe("3 colours, 76.4% {nope}");
    expect(f.used).toEqual(["k", "share.1"]);
    expect(f.unknown).toEqual(["nope"]);
  });

  it("blocks unknown tokens and flags numbers typed by hand", () => {
    expect(lintText("caption", "{share.1} of the coat", tokens)).toEqual([]);
    const issues = lintText("caption", "{bogus} and 80% tan, 3 times", tokens);
    expect(issues.filter((i) => i.level === "block")).toHaveLength(1);
    const warn = issues.find((i) => i.level === "warn")!;
    expect(warn.message).toContain("“80%”");
    expect(warn.message).toContain("“3”");
  });

  it("does not flag digits inside tokens", () => {
    expect(lintText("caption", "{colour.1} {hex.1}", tokens)).toEqual([]);
  });
});

describe("export checks and manifest", () => {
  it("blocks missing and broken scenes but lets stale ones through with a note", () => {
    const missing = makeScene(1, "specimen", {
      status: "missing",
      issues: [{ level: "block", message: "not measured" }],
    });
    const stale = makeScene(2, "specimen", {
      status: "stale",
      issues: [{ level: "warn", message: "newer mask" }],
    });
    expect(checkScene(missing).ok).toBe(false);
    expect(checkScene(stale)).toMatchObject({ ok: true, warnings: ["newer mask"] });
  });

  it("blocks a scene whose text has an unknown token", () => {
    const s = makeScene(1, "colour", { text: { headline: "x", caption: "{share.9}" } });
    expect(checkScene(s).ok).toBe(false);
  });

  it("lists every token used in text, and every value drawn, with its source", () => {
    const scenes = [
      makeScene(1, "title"),
      makeScene(2, "colour"),
      makeScene(3, "specimen"),
      makeScene(4, "closing"),
    ];
    const board = makeBoard(scenes);
    const m = buildManifest(board, board.scenes, "9:16", "2026-12-20T09:00:00Z");
    const colour = m.scenes[1]!;
    expect(Object.keys(colour.values_in_text).sort()).toEqual(["colour.1", "k", "share.1"]);
    expect(colour.values_in_text["share.1"]).toMatchObject({ value: "76.4%", kind: "measured" });
    expect(colour.values_shown["colour 1"]).toBe("#C39A6D 76.4% tan");
    expect(colour.values_shown.coverage).toBe("41.2%");
    expect(m.scenes[0]!.values_in_text.number!.value).toBe("001");
    // Every {token} in any text field is in the manifest.
    for (const [i, s] of board.scenes.entries())
      for (const text of Object.values(s.text))
        for (const [, name] of text.matchAll(/\{([a-z_.0-9]+)\}/g))
          expect(m.scenes[i]!.values_in_text).toHaveProperty([name!]);
    const txt = sourcesText(m);
    expect(txt).toContain("{share.1} = 76.4% · measured · colour.kmeans_lab v1.0.0 · result 11");
    expect(txt).toContain("params ffffffffffff");
  });

  it("refuses to build a manifest with a blocked scene", () => {
    const board = makeBoard([
      makeScene(1, "specimen", { status: "broken", issues: [{ level: "block", message: "gone" }] }),
    ]);
    expect(() => buildManifest(board, board.scenes, "9:16", "x")).toThrow(/cannot be exported/);
  });
});

describe("scene rendering", () => {
  const formats: Format[] = ["9:16", "4:5", "1:1"];

  it.each(formats)(
    "renders %s at its exact size with every element inside the safe area",
    (format) => {
      for (const template of [
        "title",
        "specimen",
        "colour",
        "pattern",
        "compare",
        "insight",
        "insight-bars",
        "insight-recorded",
        "outfit",
        "outfit-choice",
        "closing",
      ]) {
        const scene =
          template === "outfit"
            ? makeOutfitScene(1)
            : template === "outfit-choice"
              ? makeOutfitScene(1, true)
              : template === "insight"
                ? makeInsightScene(1)
                : template === "insight-bars"
                  ? makeInsightScene(1, "intensity")
                  : template === "insight-recorded"
                    ? makeInsightScene(1, "family_mix")
                    : makeScene(1, template);
        const r = renderScene({
          scene,
          format,
          ground: "ivory",
          zone: defaultZone(format),
          date,
        });
        const { container } = render(r.node);
        const svg = container.querySelector("svg")!;
        expect(svg.getAttribute("width")).toBe(String(FORMATS[format].width));
        expect(svg.getAttribute("height")).toBe(String(FORMATS[format].height));
        expect(r.outside.map((b) => `${template}: ${b.label}`)).toEqual([]);
      }
    },
  );

  it("leaves out the ground in overlays", () => {
    const scene = makeScene(1, "specimen");
    const zone = defaultZone("9:16");
    const full = render(
      renderScene({ scene, format: "9:16", ground: "espresso", zone, date }).node,
    );
    expect(full.container.querySelector('[data-part="ground"]')).toHaveAttribute("fill", "#3A2A21");
    full.unmount();
    const over = render(
      renderScene({ scene, format: "9:16", ground: "espresso", zone, date, overlay: true }).node,
    );
    expect(over.container.querySelector('[data-part="ground"]')).toBeNull();
  });

  it("flags elements that leave the safe area", () => {
    const zone = { preset: "custom", top: 900, right: 500, bottom: 900, left: 500 };
    const r = renderScene({
      scene: makeScene(1, "title"),
      format: "9:16",
      ground: "ivory",
      zone,
      date,
    });
    expect(r.outside.length).toBeGreaterThan(0);
  });

  it("draws the palette strip at the exact measured shares", () => {
    const clusters = makeScene(1, "colour").data.colour!.clusters;
    const segs = stripSegments(clusters, { x: 60, y: 0, width: 1000, height: 40 });
    expect(segs.map((s) => s.width)).toEqual([764, 194, 42]);
    expect(segs[2]!.x + segs[2]!.width).toBeCloseTo(1060);
  });

  it("animates the samples from the photograph into the strip and settles on the final frame", () => {
    const scene = makeScene(1, "colour");
    const opts = {
      scene,
      format: "9:16" as const,
      ground: "ivory" as const,
      zone: defaultZone("9:16"),
      date,
    };
    const mid = render(renderScene({ ...opts, t: 2.4 }).node);
    expect(mid.container.querySelectorAll('[data-part="samples"] circle')).toHaveLength(60);
    mid.unmount();
    const end = render(renderScene(opts).node);
    expect(end.container.querySelector('[data-part="samples"]')).toBeNull();
    // Numbers are complete whenever they show (no counting up).
    expect(end.container.textContent).toContain("76.4%");
    expect(end.container.textContent).toContain("3 colours. The ground, tan, covers 76.4%.");
  });

  it("puts the provenance line in every scene", () => {
    const r = render(
      renderScene({
        scene: makeScene(1, "specimen"),
        format: "1:1",
        ground: "ivory",
        zone: defaultZone("1:1"),
        date,
      }).node,
    );
    const tspans = r.container.querySelectorAll('[data-label="provenance"] tspan');
    const text = [...tspans]
      .map((t) => t.textContent)
      .join(" ")
      .replace(/\s+/g, " ");
    expect(text).toContain(
      "No. 003 · Measured · segmentation.grabcut v1.0.0 · mask v2 · colour.kmeans_lab v1.0.0 · result 11 · print.structure v1.0.0 · result 12 · texture.glcm_fft v1.0.0 · result 13 · 2026-12-20",
    );
  });

  it("marks the owner's note as opinion", () => {
    const scene = makeScene(1, "specimen", { text: { annotation: "The one I reach for." } });
    const r = render(
      renderScene({ scene, format: "9:16", ground: "ivory", zone: defaultZone("9:16"), date }).node,
    );
    expect(r.container.textContent).toContain("OWNER'S NOTE · OPINION");
  });
});

describe("pattern analysis", () => {
  const opts = (t?: number) => ({
    scene: makeScene(1, "pattern"),
    format: "9:16" as const,
    ground: "ivory" as const,
    zone: defaultZone("9:16"),
    date,
    t,
  });

  it("wipes the edge map in, rings the motifs, then settles with every value complete", () => {
    const early = render(renderScene(opts(0.3)).node);
    expect(early.container.querySelector('[data-part="edges"]')).toBeNull();
    early.unmount();
    const mid = render(renderScene(opts(1.8)).node);
    expect(mid.container.querySelector('[data-part="edges"]')).not.toBeNull();
    mid.unmount();
    const end = render(renderScene(opts()).node);
    expect(end.container.querySelectorAll('[data-part="motifs"] circle')).toHaveLength(3);
    expect(end.container.querySelector('[data-part="loupe"]')).not.toBeNull();
    const text = end.container.textContent!;
    expect(text).toContain("182 · 9.98 per 10k px");
    expect(text).toContain("12.3%");
    expect(text).toContain("4.87 bits");
    expect(text).toContain("38.5 px");
    expect(text).toContain("182 motifs. Edges cover 12.3%.");
  });

  it("says when there is no clear repeat instead of printing a weak period", () => {
    const s = makeScene(1, "pattern");
    s.data.texture!.peak_prominence = 1.4;
    const r = render(renderScene({ ...opts(), scene: s }).node);
    expect(r.container.textContent).toContain("no clear repeat");
    expect(r.container.textContent).not.toContain("38.5 px");
  });

  it("lists the drawn measurements in the manifest and embeds the edge map on export", () => {
    const board = makeBoard([makeScene(1, "pattern"), makeScene(2, "specimen")]);
    const m = buildManifest(board, board.scenes, "9:16", "x");
    expect(m.scenes[0]!.values_shown["edge density"]).toBe("12.3%");
    expect(m.scenes[0]!.values_shown.period).toBe("38.5 px");
    expect(m.scenes[1]!.values_shown.print).toBe(
      "182 motifs · edge density 12.3% · entropy 4.87 bits",
    );
    expect(sceneImages(board.scenes[0]!)).toEqual([
      "/api/items/3/masks/2/files/cutout",
      "/api/items/3/results/12/files/edges",
    ]);
  });

  it("puts the print line on specimen cards", () => {
    const r = render(renderScene({ ...opts(), scene: makeScene(1, "specimen") }).node);
    expect(r.container.textContent).toContain(
      "182 motifs · edge density 12.3% · entropy 4.87 bits",
    );
  });
});

describe("garment comparison", () => {
  const opts = (format: Format = "9:16") => ({
    scene: makeScene(1, "compare"),
    format,
    ground: "ivory" as const,
    zone: defaultZone(format),
    date,
  });

  it("draws both specimens, the palette flow and the measured distances", () => {
    const r = render(renderScene(opts()).node);
    const text = r.container.textContent!;
    expect(text).toContain("NO. 001");
    expect(text).toContain("NO. 004");
    expect(text).toContain("0.95");
    expect(text).toContain("1.5 ΔE00");
    expect(text).toContain("2nd of 5");
    const lines = Array.from(r.container.querySelectorAll("text"))
      .map((t) => Array.from(t.querySelectorAll("tspan"), (x) => x.textContent).join(" "))
      .join("\n");
    expect(lines).toContain("No. 001 and No. 004: similarity 0.95, 2 shared colours.");
    expect(r.container.querySelectorAll('[data-part="flow"] path')).toHaveLength(2);
    expect(text).toContain("snapshot 7");
  });

  it("lists pairs instead of a flow for three or more specimens", () => {
    const s = makeScene(1, "compare");
    const d = s.data.compare!;
    d.items.push({ ...d.items[0]!, id: 6, catalogue_number: 6 });
    d.pairs.push(
      { ...d.pairs[0]!, a: 0, b: 2, similarity: 0.41 },
      { ...d.pairs[0]!, a: 1, b: 2, similarity: 0.38 },
    );
    const r = render(renderScene({ ...opts(), scene: s }).node);
    expect(r.container.querySelector('[data-part="flow"]')).toBeNull();
    expect(r.container.textContent).toContain("NO. 001 · NO. 006");
    expect(r.container.textContent).toContain("0.41");
  });

  it("lists the drawn values in the manifest and embeds both photographs", () => {
    const board = makeBoard([makeScene(1, "compare")]);
    const m = buildManifest(board, board.scenes, "9:16", "x");
    expect(m.scenes[0]!.values_shown.similarity).toBe("0.95");
    expect(m.scenes[0]!.values_shown["palette 2"]).toBe("#C49A6C 76.0%, #1C1410 24.0%");
    expect(sceneImages(board.scenes[0]!)).toEqual([
      "/api/items/1/masks/1/files/cutout",
      "/api/items/4/masks/1/files/cutout",
    ]);
  });
});

describe("collection insight", () => {
  const opts = (scene = makeInsightScene(1), format: Format = "9:16") => ({
    scene,
    format,
    ground: "ivory" as const,
    zone: defaultZone(format),
    date,
  });
  const lines = (c: HTMLElement) =>
    Array.from(c.querySelectorAll("text"))
      .map((t) => {
        const spans = t.querySelectorAll("tspan");
        return spans.length ? Array.from(spans, (x) => x.textContent).join(" ") : t.textContent;
      })
      .join("\n");

  it("draws the finding's value, its percentile against chance and its chart", () => {
    const r = render(renderScene(opts()).node);
    const text = lines(r.container);
    expect(text).toContain("FINDING 03 · EXPERIMENT 001");
    // The masthead names the experiment, never the finding's number.
    expect(r.container.textContent).toContain("EXPERIMENT 001");
    expect(r.container.textContent).not.toContain("EXPERIMENT 03");
    expect(text).toContain("Palette concentration");
    expect(text).toContain("2.4");
    expect(text).toContain("effective colours · percentile 82 against chance");
    expect(text).toContain("H = Σ sᵢ²; effective number of colours = 1/H · n = 6");
    // One swatch per collection colour, as wide as its share.
    const strip = r.container.querySelector('[data-part="chart-strip"]')!;
    const widths = Array.from(
      strip.querySelectorAll("rect[fill^='#C4'], rect[fill^='#1C'], rect[fill^='#F0']"),
      (x) => Number(x.getAttribute("width")),
    );
    expect(widths[0]! / widths[1]!).toBeCloseTo(0.55 / 0.3, 5);
    expect(r.container.textContent).toContain("Measured");
  });

  it("labels a recorded finding as recorded in the provenance line", () => {
    const r = render(renderScene(opts(makeInsightScene(1, "family_mix"))).node);
    const text = r.container.textContent!;
    expect(text).toContain("Recorded");
    expect(text).not.toContain("Measured");
    expect(text).toContain("Exp 001");
    expect(r.container.querySelectorAll('[data-part="chart-bars"] rect')).toHaveLength(2);
  });

  it("blocks export of a finding that is not available yet", () => {
    const s = makeInsightScene(1, "escalation");
    expect(checkScene(s).ok).toBe(false);
    const r = render(renderScene(opts(s)).node);
    expect(r.container.textContent).toContain("NOT AVAILABLE YET");
  });

  it("lists the drawn values and the chart in the manifest", () => {
    const board = makeBoard([makeInsightScene(1, "intensity")]);
    const m = buildManifest(board, board.scenes, "9:16", "x");
    const shown = m.scenes[0]!.values_shown;
    expect(m.scenes[0]!.file).toBe("s01_insight_intensity");
    expect(shown["print intensity index"]).toBe("No. 004 boldest piece");
    expect(shown.n).toBe("6");
    expect(shown.chart).toBe("No. 004 = 0.9; No. 001 = 0.1; No. 002 = -1");
    expect(sourcesText(m)).toContain("snapshot 9");
  });
});

describe("statement kinds of a scene", () => {
  it("follows the finding for insights and the sources otherwise", () => {
    expect(sceneKinds(makeInsightScene(1))).toEqual(["measured"]);
    expect(sceneKinds(makeInsightScene(1, "family_mix"))).toEqual(["recorded"]);
    expect(provenanceKind(makeInsightScene(1, "escalation"))).toBe("Measured × recorded");
    // A comparison rests on a similarity snapshot: measured, not recorded.
    expect(sceneKinds(makeScene(1, "compare"))).toEqual(["measured"]);
    expect(sceneKinds(makeScene(1, "closing"))).toEqual(["recorded"]);
    expect(provenanceKind(makeOutfitScene(1))).toBe("Styling opinion");
  });
});

describe("outfit application", () => {
  const opts = (scene = makeOutfitScene(1), format: Format = "9:16") => ({
    scene,
    format,
    ground: "ivory" as const,
    zone: defaultZone(format),
    date,
  });

  it("draws the pieces and why this outfit works, marked styling opinion", () => {
    const r = render(renderScene(opts()).node);
    const text = r.container.textContent!;
    expect(text).toContain("◆ STYLING OPINION");
    expect(text).toContain("Outfit 01");
    // The outfit's own explanation, not the rules' generic descriptions or their weights.
    expect(text).toContain("Leopard on leopard works here: the leopard coat");
    expect(text).not.toContain("+0.36");
    expect(text).not.toContain("excused by");
    expect(text).toContain("Styling opinion");
    expect(text).not.toContain("Measured");
    expect(r.container.querySelectorAll('[data-template="outfit"] image')).toHaveLength(3);
  });

  it("marks a manual override as your choice", () => {
    const s = makeOutfitScene(1, true);
    expect(sceneKinds(s)).toEqual(["choice", "opinion"]);
    const r = render(renderScene(opts(s)).node);
    expect(r.container.textContent).toContain("◇ YOUR CHOICE · ◆ STYLING OPINION");
    expect(r.container.textContent).toContain("Your choice · rules: styling opinion");
  });

  it("lists the outfit and its rules in the manifest", () => {
    const board = makeBoard([makeOutfitScene(1)]);
    const m = buildManifest(board, board.scenes, "9:16", "x");
    const shown = m.scenes[0]!.values_shown;
    expect(m.scenes[0]!.file).toBe("s01_outfit_no001-no002-no004");
    // The photographs are embedded in exports, like every other image a scene draws.
    expect(sceneImages(board.scenes[0]!)).toEqual([
      "/api/items/1/masks/1/files/cutout",
      "/api/items/2/masks/1/files/cutout",
      "/api/items/4/masks/1/files/cutout",
    ]);
    expect(shown.kind).toBe("styling opinion");
    expect(shown.score).toBe("0.82");
    expect(shown.pieces).toBe("No. 001, No. 002, No. 004");
    expect(shown["why 2"]).toBe(
      "The knitwear in tan repeats the tan background of the leopard coat.",
    );
    expect(sourcesText(m)).toContain("Outfits are styling opinions, never measurements.");
  });
});

describe("your footage", () => {
  const zone = defaultZone("9:16");
  const draw = (scene: ReturnType<typeof makeScene>, overlay = false) =>
    render(renderScene({ scene, format: "9:16", ground: "ivory", zone, date, overlay }).node)
      .container;

  it("is a placeholder until a clip or photo is chosen, and blocks export", () => {
    const s = makeFootageScene(1, null);
    const svg = draw(s);
    expect(svg.querySelector("[data-placeholder]")).not.toBeNull();
    expect(svg.textContent).toContain("YOUR FOOTAGE HERE");
    expect(checkScene(s).ok).toBe(false);
    expect(checkScene(s).reasons[0]).toMatch(/^Your footage here/);
  });

  it("lays the frame over your clip: no ground, a light espresso scrim, your caption", () => {
    const s = { ...makeFootageScene(1, makeMedia(7)), text: { caption: "Thirty-one pieces." } };
    const svg = draw(s);
    expect(svg.querySelector('[data-part="ground"]')).toBeNull();
    const scrim = svg.querySelector('[data-part="scrim"]')!;
    expect(scrim.getAttribute("fill")).toBe("#3A2A21");
    expect(Number(scrim.getAttribute("fill-opacity"))).toBeLessThan(0.3);
    expect(svg.textContent).toContain("Thirty-one pieces.");
    expect(sceneKinds(s)).toEqual(["footage"]);
    expect(provenanceKind(s)).toBe("Your footage");
    // The provenance line names your clip, never its file name.
    expect(svg.textContent).toContain("Your clip");
    expect(svg.textContent).not.toContain("IMG_0042");
  });

  it("draws your photo under a template, with the espresso inks", () => {
    const photo = makeMedia(8, "photo");
    const s = makeScene(1, "title", {
      media_id: 8,
      data: { ...makeScene(1, "title").data, media: makeFootageScene(9, photo).data.media },
    });
    const svg = draw(s);
    const img = svg.querySelector('[data-part="photo"]')!;
    expect(img.getAttribute("href")).toBe("/api/studio/media/8/photo");
    expect(img.getAttribute("preserveAspectRatio")).toBe("xMidYMid slice");
    expect(Number(svg.querySelector('[data-part="scrim"]')!.getAttribute("fill-opacity"))).toBe(
      0.6,
    );
    // Ivory text on the espresso scrim.
    expect(svg.querySelector('[data-label="masthead"]')!.getAttribute("fill")).toBe("#F5F0E6");
    expect(sceneImages(s)).toContain("/api/studio/media/8/photo");
    // A transparent overlay leaves out the photo and the scrim too.
    const over = draw(s, true);
    expect(over.querySelector('[data-part="photo"]')).toBeNull();
    expect(over.querySelector('[data-part="scrim"]')).toBeNull();
  });
});
