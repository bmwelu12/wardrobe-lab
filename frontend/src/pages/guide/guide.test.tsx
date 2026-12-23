import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Discover, Item } from "../../api/client";
import {
  isolated,
  makeBoard,
  makeItem,
  makeMask,
  makeOutfits,
  makeScene,
  mockApi,
  vocabulary,
} from "../../test/mockApi";
import { AnalyseStep } from "./AnalyseStep";
import { headline, OUTFIT_TEXT } from "./copy";
import { DiscoverStep, imageOf } from "./DiscoverStep";
import { clampRect, defaultRect, fromCorners } from "./PrintSectionTool";
import { analyseStage, stage } from "./stage";
import { mixOfPrints, StyleStep } from "./StyleStep";
import { UploadStep } from "./UploadStep";

vi.mock("../../studio/export", () => ({
  buildBundle: vi.fn(async () => new Blob(["zip"])),
  bundleName: () => "bundle.zip",
  download: vi.fn(),
}));

afterEach(() => vi.unstubAllGlobals());

function at(path: string, element: React.ReactElement, route = path.split("?")[0]!) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path={route} element={element} />
      </Routes>
    </MemoryRouter>,
  );
}

const described = (id: number, over: Partial<Item["record"]> = {}) =>
  makeItem(id, { type: "garment", print_family: "leopard", ...over });

function measured(id: number): Item {
  const it = isolated(described(id), makeMask(id, 1));
  return {
    ...it,
    analysis: {
      colour: {
        kind: "measured",
        state: "ok",
        palette: [{ hex: "#B8875A", share: 1, name: "tan" }],
      },
      print: { kind: "measured", state: "ok" },
    },
  } as Item;
}

const piece = (id: number, name: string, over: Partial<Discover["pieces"][number]> = {}) => ({
  id,
  catalogue_number: id,
  name,
  type: "garment",
  category: null,
  print_family: "leopard",
  cutout: `/c/${id}`,
  swatch: `/s/${id}`,
  measured: true,
  section: false,
  ...over,
});

const TAN = "#C49A6E";
const BLACK = "#171210";
const IVORY = "#F0ECE4";

function discover(over: Partial<Discover> = {}): Discover {
  return {
    pieces_total: 4,
    measured: 4,
    min_n: 3,
    needs_details: [],
    waiting: [],
    basis_note: null,
    technical: { k: 3, silhouette: { "2": 0.5, "3": 0.6 }, seed: 42, k_max: 8 },
    pieces: [
      piece(1, "Coat"),
      piece(2, "Scarf", { print_family: "zebra" }),
      piece(3, "Tote", { swatch: null }),
      piece(4, "Shorts", { category: "shorts", section: true }),
    ],
    palette: {
      kind: "measured",
      available: true,
      n: 4,
      colours: [
        { hex: TAN, name: "Tan", share: 0.58, items: [1, 3, 4] },
        { hex: BLACK, name: "Black", share: 0.29, items: [1, 2, 3] },
        { hex: IVORY, name: "Linen", share: 0.13, items: [2] },
      ],
    },
    roles: {
      kind: "measured",
      available: true,
      n: 4,
      base_share: 0.75,
      accent_share: 0.25,
      base: [
        { hex: TAN, name: "Tan", share: 0.5, items: [1, 3, 4] },
        { hex: IVORY, name: "Linen", share: 0.25, items: [2] },
      ],
      accent: [{ hex: BLACK, name: "Black", share: 0.25, items: [1, 2, 3] }],
      pieces: [
        {
          item_id: 1,
          colours: [
            { hex: TAN, name: "Tan", share: 0.6, role: "base", corrected: false },
            { hex: BLACK, name: "Black", share: 0.4, role: "accent", corrected: false },
          ],
        },
        {
          item_id: 2,
          colours: [
            { hex: IVORY, name: "Linen", share: 0.7, role: "base", corrected: false },
            { hex: BLACK, name: "Black", share: 0.3, role: "accent", corrected: true },
          ],
        },
      ],
      corrections: 1,
      stale_corrections: 0,
    },
    prints: {
      kind: "recorded",
      available: true,
      n: 4,
      families: [
        { family: "leopard", count: 3, share: 0.75, items: [1, 3, 4] },
        { family: "zebra", count: 1, share: 0.25, items: [2] },
      ],
    },
    shorts: {
      available: true,
      n: 1,
      measured: 1,
      colours: [],
      colours_reason: "needs at least 3 measured pieces; 1 so far",
      families: [{ family: "leopard", count: 1, share: 1, items: [4] }],
      pieces: [
        {
          item_id: 4,
          print_family: "leopard",
          measured: true,
          colours: [{ hex: TAN, name: "Tan", share: 1, role: "base", corrected: false }],
        },
      ],
    },
    ...over,
  } as Discover;
}

describe("stage", () => {
  it("names where a piece stands", () => {
    expect(stage(makeItem(1))).toBe("details");
    expect(analyseStage(described(1))).toBe("isolating");
    expect(analyseStage(isolated(described(1), makeMask(1, 1, { status: "failed" })))).toBe(
      "select",
    );
    expect(analyseStage(isolated(described(1), makeMask(1, 1, { confirmed_at: null })))).toBe(
      "check",
    );
    expect(analyseStage(measured(1))).toBe("done");
    const failed = measured(1);
    failed.analysis.colour = { kind: "measured", state: "failed", failure_reason: "too small" };
    expect(analyseStage(failed)).toBe("problem");
  });
});

describe("print section geometry", () => {
  it("draws, clamps and centres rectangles in photograph pixels", () => {
    expect(fromCorners([50, 80], [10, 20])).toEqual({ x: 10, y: 20, width: 40, height: 60 });
    expect(clampRect({ x: 700, y: -5, width: 200, height: 3 }, 768, 1024)).toEqual({
      x: 568,
      y: 0,
      width: 200,
      height: 16,
    });
    expect(defaultRect(1000, 1000)).toEqual({ x: 300, y: 350, width: 400, height: 300 });
  });
});

describe("finding copy", () => {
  it("leads with percentages and never speaks of wearing", () => {
    const d = discover();
    expect(headline(d, "palette")).toBe(
      "Your largest colour, tan, makes up 58% of the colour across your pieces.",
    );
    expect(headline(d, "roles")).toBe("Base colours make up 75% of your colour; accents 25%.");
    expect(headline(d, "prints")).toBe("75% of your printed pieces are leopard: 3 of 4.");
    expect(headline(d, "shorts")).toBe("1 pair of shorts in your wardrobe.");
    for (const k of ["palette", "roles", "prints", "shorts"] as const)
      expect(headline(d, k)).not.toMatch(/wear|worn|tiktok/i);
  });

  it("exports each finding with its own swatches, crops and percentages", () => {
    const d = discover();
    const palette = imageOf(d, "palette");
    expect(palette.groups[0]!.tiles.map((t) => [t.hex, t.big, t.small])).toEqual([
      [TAN, "58%", "Tan"],
      [BLACK, "29%", "Black"],
      [IVORY, "13%", "Linen"],
    ]);
    const roles = imageOf(d, "roles");
    expect(roles.groups.map((g) => g.heading)).toEqual([
      "Base colours · 75%",
      "Accent colours · 25%",
    ]);
    const prints = imageOf(d, "prints").groups[0]!.tiles;
    expect(prints.map((t) => [t.image, t.big, t.small])).toEqual([
      ["/s/1", "75%", "Leopard · 3 of 4"],
      ["/s/2", "25%", "Zebra · 1 of 4"],
    ]);
  });
});

describe("Upload step", () => {
  it("saves type and print in order, even when leaving the name field for a button", async () => {
    let rec = makeItem(1).record;
    const order: string[] = [];
    const { calls } = mockApi({
      "GET /api/items": [makeItem(1)],
      "GET /api/vocabulary": vocabulary,
      "PATCH /api/items/1": ({ body }: { body: Record<string, unknown> }) => {
        order.push(Object.keys(body).join());
        rec = { ...rec, ...body } as Item["record"];
        return { ...makeItem(1), record: rec };
      },
    });
    at("/upload", <UploadStep />);
    const card = await screen.findByTestId("piece-1");
    fireEvent.change(within(card).getByLabelText("Name (optional)"), { target: { value: "Coat" } });
    fireEvent.blur(within(card).getByLabelText("Name (optional)"));
    fireEvent.click(within(card).getByRole("button", { name: "Clothing" }));
    fireEvent.click(within(card).getByRole("button", { name: "Leopard" }));
    await within(card).findByText("Details saved");
    expect(order).toEqual(["name", "type", "print_family"]);
    expect(calls.filter((c) => c.method === "PATCH")).toHaveLength(3);
    expect(screen.getByRole("link", { name: "Next: Analyse →" })).toBeInTheDocument();
  });
});

describe("Analyse step", () => {
  it("confirms a cut-out and measures, or measures a chosen print section", async () => {
    const check = isolated(described(1), makeMask(1, 1, { confirmed_at: null }));
    const failed = isolated(described(2), makeMask(2, 1, { status: "failed" }));
    const { calls } = mockApi({
      "GET /api/items": [check, failed, measured(3)],
      "PUT /api/items/1/masks/1/confirmation": makeMask(1, 1),
      "POST /api/items/2/masks/edit": makeMask(2, 2, { created_by: "owner" }),
      "PUT /api/items/2/masks/2/confirmation": makeMask(2, 2),
    });
    at("/analyse", <AnalyseStep />);
    expect(await screen.findByTestId("analyse-progress")).toHaveTextContent(
      "1 of 3 measured · 2 need you",
    );
    fireEvent.click(
      within(screen.getByTestId("analyse-1")).getByRole("button", {
        name: "Yes, confirm and measure",
      }),
    );
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === "PUT" && c.path === "/api/items/1/masks/1/confirmation"),
      ).toBe(true),
    );

    const card = screen.getByTestId("analyse-2");
    expect(card).toHaveTextContent("Choose a print section");
    fireEvent.click(within(card).getByRole("button", { name: "Use this section and measure" }));
    await waitFor(() =>
      expect(calls.some((c) => c.path === "/api/items/2/masks/2/confirmation")).toBe(true),
    );
    const edit = calls.find((c) => c.path === "/api/items/2/masks/edit")!;
    expect(edit.body).toEqual({
      base_version: null,
      ops: [{ op: "area", ...defaultRect(768, 1024) }],
    });
  });
});

describe("Discover step", () => {
  it("shows the four findings as swatches and percentages, the method hidden", async () => {
    mockApi({ "GET /api/guide/discover": discover() });
    at("/discover", <DiscoverStep />);
    const palette = await screen.findByTestId("finding-palette");
    expect(
      within(palette)
        .getAllByTestId("colour-tile")
        .map((t) => t.textContent),
    ).toEqual([
      expect.stringContaining("58%Tan"),
      expect.stringContaining("29%Black"),
      expect.stringContaining("13%Linen"),
    ]);
    expect(palette).toHaveTextContent("Across all your photographs · each piece counts equally");
    expect(palette).toHaveTextContent("It is not how often you wear it.");
    expect(within(screen.getByTestId("base-palette")).getAllByTestId("colour-tile")).toHaveLength(
      2,
    );
    expect(screen.getByTestId("accent-palette")).toHaveTextContent("25%");
    const prints = screen.getByTestId("finding-prints");
    expect(prints).toHaveTextContent("Counted by piece · each piece once");
    expect(
      within(prints)
        .getAllByRole("img", { name: /The print of/ })
        .map((i) => i.getAttribute("src")),
    ).toEqual(["/s/1", "/s/4", "/s/2"]); // No. 003 has no confirmed cut-out to crop
    expect(screen.getByTestId("shorts-4")).toHaveTextContent("100%");
    const tech = screen.getByTestId("technical-details");
    expect(tech).not.toHaveAttribute("open");
    expect(tech).toHaveTextContent("k = 3 here");
    expect(tech).toHaveTextContent(
      "Colours of your shorts together: needs at least 3 measured pieces",
    );
    expect(screen.getByText(/1 measured from a section of the print/)).toBeInTheDocument();
    expect(document.body.textContent).not.toMatch(/tiktok|wear frequency|most worn/i);
    expect(palette.textContent).not.toMatch(/#[0-9A-F]{6}/i); // names, not codes
  });

  it("corrects a colour to base and undoes a correction", async () => {
    const { calls } = mockApi({
      "GET /api/guide/discover": discover(),
      "PUT /api/guide/colour-roles/1": undefined,
      "PUT /api/guide/colour-roles/2": undefined,
    });
    at("/discover", <DiscoverStep />);
    const row = await screen.findByTestId("roles-1");
    fireEvent.click(
      within(row).getByRole("button", { name: /Black, 40% of the piece, accent: make it base/ }),
    );
    await waitFor(() => expect(calls.some((c) => c.method === "PUT")).toBe(true));
    expect(calls.find((c) => c.method === "PUT")).toMatchObject({
      path: "/api/guide/colour-roles/1",
      body: { hex: BLACK, role: "base" },
    });
    fireEvent.click(
      within(await screen.findByTestId("roles-2")).getByRole("button", { name: "Undo" }),
    );
    await waitFor(() => expect(calls.filter((c) => c.method === "PUT")).toHaveLength(2));
    expect(calls.filter((c) => c.method === "PUT")[1]!.body).toEqual({ hex: BLACK, role: null });
  });

  it("says what is missing when nothing can be shown yet", async () => {
    const off = { available: false, reason: "needs at least 3 measured pieces; 1 so far" };
    const d = discover({ measured: 1 });
    d.palette = { ...d.palette, ...off, colours: [] };
    d.roles = { ...d.roles, ...off, base: [], accent: [] };
    d.prints = {
      ...d.prints,
      available: false,
      reason: "needs at least 3 printed pieces; 1 so far",
      families: [],
    };
    d.shorts = { ...d.shorts, available: false, reason: 'no piece has the category "shorts" yet' };
    mockApi({ "GET /api/guide/discover": d });
    at("/discover", <DiscoverStep />);
    expect(await screen.findByText("Not enough measured pieces yet.")).toBeInTheDocument();
    expect(screen.getByTestId("technical-details")).toHaveTextContent(
      "My animal prints: needs at least 3 printed pieces",
    );
  });
});

describe("Style step", () => {
  it("builds the chosen outfit around a finding and saves it without platform names", async () => {
    const d = discover({ pieces: [piece(1, "Coat"), piece(2, "Skirt"), piece(4, "Knit")] });
    const board = makeBoard([makeScene(32, "outfit")], { id: 9, title: "T" });
    const { calls } = mockApi({
      "GET /api/guide/discover": d,
      "GET /api/outfits": makeOutfits(),
      "POST /api/studio/storyboards": makeBoard([], { id: 9 }),
      "POST /api/studio/storyboards/9/scenes": board,
      "PATCH /api/studio/scenes/32": board.scenes[0],
      "GET /api/studio/storyboards/9": board,
    });
    at("/style?finding=prints", <StyleStep />, "/style");
    const findings = await screen.findByRole("radiogroup", { name: "Finding" });
    expect(
      within(findings)
        .getAllByRole("radio")
        .map((r) => r.getAttribute("aria-checked")),
    ).toEqual(["false", "false", "true", "false"]);
    const pieces = screen.getByRole("radiogroup", { name: "Piece to build around" });
    // Pieces of the finding that are in the outfit pool, its largest row first: leopard, then zebra.
    expect(
      within(pieces)
        .getAllByRole("radio")
        .map((r) => r.textContent),
    ).toEqual(["No. 001 piece 1", "No. 004 piece 4", "No. 002 piece 2"]);
    expect(screen.getByTestId("style-technical")).not.toHaveAttribute("open");
    // Each suggestion explains itself from its own pieces; the numbers stay in Technical details.
    expect(screen.getByTestId("suggestion-1")).toHaveTextContent(
      "the leopard skirt share a close tan",
    );
    expect(screen.getByTestId("suggestion-2")).not.toHaveTextContent("leopard skirt");
    expect(screen.getByTestId("suggestion-1")).not.toHaveTextContent("ΔE");
    fireEvent.click(screen.getByTestId("suggestion-1").querySelector("button")!);
    expect(screen.getByText("Save and export")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Save outfit and download images" }));
    expect(await screen.findByText(/The download has started/)).toBeInTheDocument();
    expect(calls.find((c) => c.path === "/api/studio/storyboards")!.body).toMatchObject({
      title: "Experiment 001 · Styled around No. 001 piece 1",
    });
    const scenes = calls
      .filter((c) => c.path === "/api/studio/storyboards/9/scenes")
      .map((c) => c.body);
    expect(scenes).toEqual([{ template: "outfit", recommendation: 11 }]);
    expect(calls.find((c) => c.path === "/api/studio/scenes/32")!.body).toEqual({
      text: OUTFIT_TEXT,
    });
    expect(document.body.textContent).not.toMatch(/tiktok/i);
  });
});

describe("mixOfPrints", () => {
  const prints = (x: number) => x; // each outfit here is just its number of prints
  it("keeps a single-print and a mixed-print outfit when the ranked list has both", () => {
    expect(mixOfPrints([1, 1, 1, 1, 1, 2], prints)).toEqual([1, 1, 1, 2]);
    expect(mixOfPrints([2, 2, 2, 2, 1], prints)).toEqual([2, 2, 2, 1]);
    expect(mixOfPrints([2, 1, 1, 1, 1], prints)).toEqual([2, 1, 1, 1]);
  });
  it("adds nothing that is not there", () => {
    expect(mixOfPrints([1, 1, 1, 1, 1], prints)).toEqual([1, 1, 1, 1]);
    expect(mixOfPrints([2], prints)).toEqual([2]);
  });
});

describe("Replacing and deleting a piece", () => {
  it("replaces the photograph after confirming, keeping the record", async () => {
    const before = described(1, { name: "Coat" });
    const withNew = {
      ...before,
      photos: [...before.photos, { ...before.photos[0]!, id: 50, is_primary: false }],
    };
    const after = { ...before, primary_photo_id: 50, photos: [{ ...before.photos[0]!, id: 50 }] };
    let listed: Item[] = [before];
    const { calls } = mockApi({
      "GET /api/items": () => listed,
      "GET /api/vocabulary": vocabulary,
      "POST /api/items/1/photos": withNew,
      "PATCH /api/photos/50": withNew,
      "DELETE /api/photos/1": () => {
        listed = [after];
        return after;
      },
    });
    at("/upload", <UploadStep />);
    fireEvent.click(await screen.findByRole("button", { name: "Change, replace or delete" }));
    const actions = await screen.findByTestId("actions-1");
    const file = new File(["x"], "better.jpg", { type: "image/jpeg" });
    fireEvent.change(within(actions).getByLabelText("New photograph"), {
      target: { files: [file] },
    });
    expect(within(actions).getByRole("alertdialog")).toHaveTextContent(
      "Replace the photograph with better.jpg?",
    );
    expect(calls.some((c) => c.method === "POST")).toBe(false);
    fireEvent.click(within(actions).getByRole("button", { name: "Replace photograph" }));
    await waitFor(() =>
      expect(screen.getByRole("img", { name: /No\. 001 Coat/ })).toHaveAttribute(
        "src",
        expect.stringContaining("v=50"),
      ),
    );
    const writes = calls.filter((c) => c.method !== "GET").map((c) => `${c.method} ${c.path}`);
    expect(writes).toEqual([
      "POST /api/items/1/photos",
      "PATCH /api/photos/50",
      "DELETE /api/photos/1",
    ]);
    expect(calls.find((c) => c.method === "PATCH")!.body).toEqual({ is_primary: true });
  });

  it("deletes a piece only after confirming", async () => {
    let listed: Item[] = [
      isolated(described(1), makeMask(1, 1, { confirmed_at: null })),
      measured(2),
    ];
    const { calls } = mockApi({
      "GET /api/items": () => listed,
      "DELETE /api/items/1": () => {
        listed = [measured(2)];
      },
    });
    at("/analyse", <AnalyseStep />);
    const actions = await screen.findByTestId("actions-1");
    fireEvent.click(within(actions).getByRole("button", { name: "Delete piece" }));
    expect(calls.some((c) => c.method === "DELETE")).toBe(false);
    fireEvent.click(within(actions).getByRole("button", { name: "Delete permanently" }));
    await waitFor(() => expect(screen.queryByTestId("analyse-1")).toBeNull());
    expect(calls.filter((c) => c.method === "DELETE").map((c) => c.path)).toEqual(["/api/items/1"]);
  });
});
