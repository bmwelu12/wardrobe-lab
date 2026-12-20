import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Item, Template } from "../../api/client";
import {
  makeBoard,
  makeFindings,
  makeItem,
  makeOutfits,
  makeScene,
  mockApi,
} from "../../test/mockApi";
import { StudioPage } from "./StudioPage";

const templates: Template[] = [
  {
    name: "title",
    label: "Title card",
    needs_item: false,
    needs_colour: false,
    needs_print: false,
    min_items: 0,
    max_items: 0,
    needs_finding: false,
    needs_outfit: false,
    animated: false,
    default_text: {},
  },
  {
    name: "specimen",
    label: "Specimen card",
    needs_item: true,
    needs_colour: false,
    needs_print: false,
    min_items: 0,
    max_items: 0,
    needs_finding: false,
    needs_outfit: false,
    animated: false,
    default_text: {},
  },
  {
    name: "colour",
    label: "Colour extraction",
    needs_item: true,
    needs_colour: true,
    needs_print: false,
    min_items: 0,
    max_items: 0,
    needs_finding: false,
    needs_outfit: false,
    animated: true,
    default_text: {},
  },
  {
    name: "closing",
    label: "Closing card",
    needs_item: false,
    needs_colour: false,
    needs_print: false,
    min_items: 0,
    max_items: 0,
    needs_finding: false,
    needs_outfit: false,
    animated: false,
    default_text: {},
  },
];

const measured = (id: number, n: number, print = true): Item => ({
  ...makeItem(id),
  catalogue_number: n,
  isolation: { state: "ok", current: null },
  analysis: {
    colour: { kind: "measured", state: "ok", result_id: id, k: 3, palette: [] },
    print: { kind: "measured", state: print ? "ok" : "waiting" },
  },
});

describe("StudioPage", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("builds the starting board from the measured specimens", async () => {
    const items = [measured(5, 5), measured(2, 2), makeItem(9), measured(4, 4), measured(7, 7)];
    let board = makeBoard([]);
    const { calls } = mockApi({
      "GET /api/studio/storyboards": () => (board.scenes.length ? [board] : []),
      "GET /api/items": items,
      "GET /api/studio/templates": templates,
      "POST /api/studio/storyboards": board,
      "GET /api/items/2/neighbours": {
        neighbours: [{ rank: 1, item: { item_id: 4 }, similarity: 0.9 }],
      },
      "GET /api/experiments/e001/findings": makeFindings(),
      "GET /api/outfits": makeOutfits(),
      "POST /api/studio/storyboards/1/scenes": ({ body }: { body: unknown }) => {
        const b = body as { template: string; item_id: number | null };
        board = makeBoard([...board.scenes, makeScene(board.scenes.length + 1, b.template)]);
        return board;
      },
    });
    render(<StudioPage />);
    fireEvent.click(await screen.findByRole("button", { name: "Start the Experiment 001 board" }));
    await screen.findByRole("list", { name: "Scenes" });
    const added = calls
      .filter((c) => c.method === "POST" && c.path.endsWith("/scenes"))
      .map((c) => c.body);
    // Lowest catalogue numbers first, unmeasured specimens skipped, three at most.
    expect(added).toEqual([
      { template: "title", item_id: null },
      { template: "colour", item_id: 2 },
      { template: "pattern", item_id: 2 },
      { template: "compare", item_ids: [2, 4] },
      { template: "specimen", item_id: 2 },
      { template: "specimen", item_id: 4 },
      { template: "specimen", item_id: 5 },
      // One collection insight per available finding (escalation is not available yet).
      { template: "insight", finding: "palette_concentration" },
      { template: "insight", finding: "intensity" },
      { template: "insight", finding: "family_mix" },
      // The rules' top outfit.
      { template: "outfit", recommendation: 11 },
      { template: "closing", item_id: null },
    ]);
  });

  it("blocks export of a scene whose source is gone, and of the bundle", async () => {
    const broken = makeScene(2, "specimen", {
      status: "broken",
      issues: [{ level: "block", message: "mask v2 of No. 003 no longer exists" }],
    });
    mockApi({
      "GET /api/studio/storyboards": [makeBoard([makeScene(1, "title"), broken])],
      "GET /api/items": [],
      "GET /api/studio/templates": templates,
    });
    render(<StudioPage />);
    // The title scene is selected first and may be exported on its own.
    expect(await screen.findByRole("button", { name: "PNG" })).toBeEnabled();
    expect(screen.getByRole("button", { name: /Bundle/ })).toBeDisabled();
    expect(screen.getByText(/Bundle blocked by scene 2/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /02 · Specimen card/ }));
    expect(screen.getByRole("button", { name: "PNG" })).toBeDisabled();
    expect(screen.getByText("Blocked: mask v2 of No. 003 no longer exists")).toBeInTheDocument();
  });

  it("offers to update a stale scene to the current measurements", async () => {
    const stale = makeScene(1, "specimen", {
      status: "stale",
      issues: [{ level: "warn", message: "mask v3 is newer" }],
    });
    const { calls } = mockApi({
      "GET /api/studio/storyboards": [makeBoard([stale])],
      "GET /api/items": [],
      "GET /api/studio/templates": templates,
      "POST /api/studio/scenes/1/update-bindings": { ...stale, status: "ok", issues: [] },
    });
    render(<StudioPage />);
    expect(await screen.findByText("Note: mask v3 is newer")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Update to the current measurements" }));
    await waitFor(() => expect(screen.queryByText("Note: mask v3 is newer")).toBeNull());
    expect(calls.some((c) => c.path === "/api/studio/scenes/1/update-bindings")).toBe(true);
  });

  it("flags a number typed into a caption", async () => {
    mockApi({
      "GET /api/studio/storyboards": [makeBoard([makeScene(1, "colour")])],
      "GET /api/items": [],
      "GET /api/studio/templates": templates,
    });
    render(<StudioPage />);
    const caption = await screen.findByLabelText("caption");
    fireEvent.change(caption, { target: { value: "About 80% tan." } });
    // Under the field, and repeated in the export panel.
    expect(screen.getByRole("note")).toHaveTextContent("“80%” typed by hand");
    expect(screen.getAllByText(/“80%” typed by hand/)).toHaveLength(2);
  });
});
