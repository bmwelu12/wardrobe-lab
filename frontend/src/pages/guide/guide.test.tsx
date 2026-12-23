import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Discover, Highlight, Item } from "../../api/client";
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
import { highlightCopy, SCENE_TEXT } from "./copy";
import { DiscoverStep } from "./DiscoverStep";
import { clampRect, defaultRect, fromCorners } from "./PrintSectionTool";
import { analyseStage, stage } from "./stage";
import { StyleStep } from "./StyleStep";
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

function hl(key: Highlight["key"], over: Partial<Highlight> = {}): Highlight {
  return {
    key,
    kind: "measured",
    finding: "x",
    available: true,
    reason: null,
    n: 4,
    value: 0.5,
    reference: null,
    flagged: false,
    items: [],
    colours: [],
    families: [],
    ...over,
  };
}

const piece = (id: number, name: string) => ({
  id,
  catalogue_number: id,
  name,
  type: "garment",
  category: null,
  print_family: "leopard",
  cutout: `/c/${id}`,
  measured: true,
  section: false,
});

function discover(over: Partial<Discover> = {}): Discover {
  return {
    experiment_version: "1.2.0",
    snapshot_id: 7,
    pieces_total: 4,
    print_pieces: 4,
    partner_pieces: 0,
    measured: 4,
    min_n: 3,
    needs_details: [],
    waiting: [],
    basis_note: null,
    pieces: [
      piece(1, "Coat"),
      piece(2, "Scarf"),
      piece(3, "Tote"),
      { ...piece(4, "Jacket"), section: true },
    ],
    highlights: [
      hl("common_print", {
        kind: "recorded",
        value: 0.75,
        items: [1, 3, 4],
        families: [
          { family: "leopard", count: 3, share: 0.75 },
          { family: "zebra", count: 1, share: 0.25 },
        ],
      }),
      hl("palette", {
        value: 0.97,
        colours: [
          { hex: "#C49A6E", name: "tan", share: 0.58, items: [] },
          { hex: "#171210", name: "black", share: 0.26, items: [] },
          { hex: "#F0ECE4", name: "linen", share: 0.13, items: [] },
        ],
      }),
      hl("similar_pair", { value: 0.85, reference: 0.81, flagged: true, items: [3, 4] }),
      hl("distinctive", {
        available: false,
        value: null,
        reason: "needs at least 3 measured print pieces; 2 so far",
      }),
      hl("recurring_colour", {
        value: 0.75,
        reference: 5,
        items: [1, 3, 4],
        colours: [{ hex: "#C49A6E", name: "tan", share: 0.75, items: [1, 3, 4] }],
      }),
    ],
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

describe("highlight copy", () => {
  it("says what was measured, in plain words, and nothing for an unavailable highlight", () => {
    const d = discover();
    const by = (k: Highlight["key"]) =>
      highlightCopy(
        d.highlights.find((h) => h.key === k)!,
        d.pieces,
      );
    expect(by("common_print")?.headline).toBe("Leopard leads: 3 of 4 print pieces.");
    expect(by("palette")?.headline).toBe("Tan carries 58% of the colour.");
    expect(by("palette")?.body).toMatch(/Tan, black and linen together make up 97%/);
    expect(by("similar_pair")?.headline).toBe(
      "No. 003 Tote and No. 004 Jacket are the closest match.",
    );
    expect(by("similar_pair")?.body).toMatch(/0\.85.*near-duplicate line/);
    expect(by("recurring_colour")?.body).toMatch(/3 of 4 print pieces/);
    expect(by("distinctive")).toBeNull();
  });

  it("puts no typed numbers in the exported captions", () => {
    for (const t of Object.values(SCENE_TEXT))
      expect(`${t.headline} ${t.caption}`.replace(/\{[^}]+\}/g, "")).not.toMatch(/\d/);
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
  it("shows supported findings and keeps the rest in the technical details", async () => {
    mockApi({ "GET /api/guide/discover": discover() });
    at("/discover", <DiscoverStep />);
    expect(await screen.findByTestId("highlight-common_print")).toHaveTextContent("Leopard leads");
    expect(screen.getByTestId("highlight-palette")).toBeInTheDocument();
    expect(screen.queryByTestId("highlight-distinctive")).toBeNull();
    const tech = screen.getByTestId("technical-details");
    expect(tech).toHaveTextContent("The outlier: needs at least 3 measured print pieces; 2 so far");
    expect(tech).toHaveTextContent("Measured from a rectangle of the print you chose");
    expect(screen.getByText(/1 measured from a section of the print/)).toBeInTheDocument();
  });

  it("says what is missing when nothing can be shown yet", async () => {
    const d = discover({ measured: 1 });
    d.highlights = d.highlights.map((h) => ({
      ...h,
      available: false,
      value: null,
      reason: "too few",
    }));
    mockApi({ "GET /api/guide/discover": d });
    at("/discover", <DiscoverStep />);
    expect(await screen.findByText("Not enough measured pieces yet.")).toBeInTheDocument();
    expect(screen.getByText(/at least 3 measured print pieces; 1 so far/)).toBeInTheDocument();
  });
});

describe("Style step", () => {
  it("builds the chosen outfit around a finding and saves it with plain captions", async () => {
    const d = discover({ pieces: [piece(1, "Coat"), piece(2, "Skirt"), piece(4, "Knit")] });
    d.highlights[0] = { ...d.highlights[0]!, items: [1, 2] };
    const board = makeBoard([makeScene(31, "insight"), makeScene(32, "outfit")], {
      id: 9,
      title: "T",
    });
    const { calls } = mockApi({
      "GET /api/guide/discover": d,
      "GET /api/outfits": makeOutfits(),
      "POST /api/studio/storyboards": makeBoard([], { id: 9 }),
      "POST /api/studio/storyboards/9/scenes": board,
      "PATCH /api/studio/scenes/31": board.scenes[0],
      "PATCH /api/studio/scenes/32": board.scenes[1],
      "GET /api/studio/storyboards/9": board,
    });
    at("/style?finding=common_print", <StyleStep />, "/style");
    const pieces = await screen.findByRole("radiogroup", { name: "Piece to build around" });
    expect(within(pieces).getAllByRole("radio")).toHaveLength(2);
    fireEvent.click(screen.getByTestId("suggestion-1").querySelector("button")!);
    fireEvent.click(screen.getByRole("button", { name: "Save outfit and download images" }));
    expect(await screen.findByText(/The download has started/)).toBeInTheDocument();
    const scenes = calls
      .filter((c) => c.path === "/api/studio/storyboards/9/scenes")
      .map((c) => c.body);
    expect(scenes).toEqual([
      { template: "insight", finding: "family_mix" },
      { template: "outfit", recommendation: 11 },
    ]);
    expect(calls.find((c) => c.path === "/api/studio/scenes/31")!.body).toEqual({
      text: SCENE_TEXT.common_print,
    });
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
