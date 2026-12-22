import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { isolated, makeItem, makeMask, mockApi } from "../../../test/mockApi";
import { IsolationSection } from "./IsolationSection";

describe("IsolationSection", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("waits while isolation is pending", () => {
    mockApi({ "GET /api/items/3/masks": [] });
    render(<IsolationSection item={makeItem(3)} onChanged={() => {}} />);
    expect(screen.getByText(/Running automatic isolation/)).toBeInTheDocument();
  });

  it("shows the measured outline, coverage, method and warnings", async () => {
    const mask = makeMask(3, 1, {
      quality: {
        ...makeMask(3, 1).quality!,
        warnings: ["Item and backdrop are close in colour; check the outline."],
      },
    });
    mockApi({ "GET /api/items/3/masks": [mask] });
    render(<IsolationSection item={isolated(makeItem(3), mask)} onChanged={() => {}} />);
    expect(await screen.findByText("42.1 %")).toBeInTheDocument();
    expect(screen.getByRole("img", { name: "Isolation outline" })).toBeInTheDocument();
    expect(screen.getByText("Measured")).toBeInTheDocument();
    expect(screen.getByText(/segmentation.grabcut v1.0.0/)).toBeInTheDocument();
    expect(
      within(screen.getByRole("list", { name: "Isolation warnings" })).getByText(/close in colour/),
    ).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Cutout" }));
    expect(screen.getByAltText("Isolated item")).toHaveAttribute(
      "src",
      "/api/items/3/masks/1/files/cutout",
    );
  });

  it("states a failure plainly instead of showing an outline", async () => {
    const mask = makeMask(3, 1, {
      status: "failed",
      failure_reason: "item covers less than 2 % of the frame",
      quality: null,
      files: null,
      outline: [],
    });
    mockApi({ "GET /api/items/3/masks": [mask] });
    render(<IsolationSection item={isolated(makeItem(3), mask)} onChanged={() => {}} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("less than 2 %");
    expect(screen.queryByRole("img", { name: "Isolation outline" })).toBeNull();
  });

  it("says an automatic mask needs review, and confirms it on request", async () => {
    const mask = makeMask(3, 1, { confirmed_at: null });
    const { calls } = mockApi({
      "GET /api/items/3/masks": [mask],
      "PUT /api/items/3/masks/1/confirmation": { ...mask, confirmed_at: "2026-12-21T10:00:00Z" },
    });
    const onChanged = vi.fn();
    render(<IsolationSection item={isolated(makeItem(3), mask)} onChanged={onChanged} />);
    expect(await screen.findByTestId("review-status")).toHaveTextContent("Needs review");
    fireEvent.click(await screen.findByRole("button", { name: "Confirm this mask" }));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    expect(calls.some((c) => c.method === "PUT" && c.path.endsWith("/confirmation"))).toBe(true);
  });

  it("edits the garment selection with clicks and a brush, then confirms and saves", async () => {
    vi.stubGlobal(
      "URL",
      Object.assign(URL, { createObjectURL: () => "blob:mask", revokeObjectURL: () => {} }),
    );
    const mask = makeMask(3, 2, { confirmed_at: null });
    const saved = makeMask(3, 3, {
      created_by: "owner",
      method: "segmentation.interactive",
      confirmed_at: null,
    });
    const { calls } = mockApi({
      "GET /api/items/3/masks": [mask],
      "POST /api/items/3/masks/edit/preview": () =>
        new Response("png", {
          headers: {
            "Content-Type": "image/png",
            "X-Mask-Pixels": "1234",
            "X-Mask-Coverage": "0.12",
          },
        }),
      "POST /api/items/3/masks/edit": saved,
      "PUT /api/items/3/masks/3/confirmation": { ...saved, confirmed_at: "2026-12-21T10:00:00Z" },
    });
    const onChanged = vi.fn();
    render(<IsolationSection item={isolated(makeItem(3), mask)} onChanged={onChanged} />);
    fireEvent.click(await screen.findByRole("button", { name: "Edit the selection" }));

    const stage = screen.getByTestId("mask-editor-stage");
    stage.getBoundingClientRect = () =>
      ({ left: 0, top: 0, width: 384, height: 512, right: 384, bottom: 512 }) as DOMRect;

    // An include click (the default tool with a mask to start from), an exclude click…
    fireEvent.pointerDown(stage, { clientX: 100, clientY: 100, pointerId: 1, button: 0 });
    fireEvent.pointerUp(stage, { pointerId: 1 });
    fireEvent.click(screen.getByRole("radio", { name: /Exclude/ }));
    fireEvent.pointerDown(stage, { clientX: 50, clientY: 400, pointerId: 1, button: 0 });
    fireEvent.pointerUp(stage, { pointerId: 1 });
    // …a brush stroke, undone and redone.
    fireEvent.click(screen.getByRole("radio", { name: /Brush/ }));
    fireEvent.pointerDown(stage, { clientX: 10, clientY: 10, pointerId: 1, button: 0 });
    fireEvent.pointerMove(stage, { clientX: 60, clientY: 10, pointerId: 1 });
    fireEvent.pointerUp(stage, { pointerId: 1 });
    fireEvent.click(screen.getByRole("button", { name: "Undo" }));
    fireEvent.click(screen.getByRole("button", { name: "Redo" }));
    expect(screen.getAllByTestId("click-include")).toHaveLength(1);
    expect(screen.getAllByTestId("click-exclude")).toHaveLength(1);

    await waitFor(() =>
      expect(screen.getByTestId("editor-summary")).toHaveTextContent(/1,234 px selected/),
    );
    // The selection view shows the preview: the garment tinted, everything else washed out.
    expect(screen.getByTestId("selection-tint")).toBeInTheDocument();
    expect(screen.getByTestId("outside-wash")).toBeInTheDocument();
    const ops = [
      { op: "click", mode: "include", x: 200, y: 200 },
      { op: "click", mode: "exclude", x: 100, y: 800 },
      {
        op: "brush",
        mode: "add",
        width: 24,
        points: [
          [20, 20],
          [120, 20],
        ],
      },
    ];
    const previews = calls.filter((c) => c.path.endsWith("/edit/preview"));
    expect(previews[previews.length - 1]!.body).toEqual({ base_version: 2, ops });

    fireEvent.click(screen.getByRole("button", { name: "Confirm and save" }));
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    const writes = calls.filter((c) => c.method !== "GET" && !c.path.endsWith("/preview"));
    expect(writes.map((c) => `${c.method} ${c.path}`)).toEqual([
      "POST /api/items/3/masks/edit",
      "PUT /api/items/3/masks/3/confirmation",
    ]);
    expect(writes[0]!.body).toEqual({ base_version: 2, ops });
  });

  it("switches to an earlier version from the version table", async () => {
    const v1 = makeMask(3, 1, { is_current: false });
    const v2 = makeMask(3, 2, { created_by: "owner" });
    const { calls } = mockApi({
      "GET /api/items/3/masks": [v1, v2],
      "PUT /api/items/3/masks/current": { ...v1, is_current: true },
    });
    render(<IsolationSection item={isolated(makeItem(3), v2)} onChanged={() => {}} />);
    const table = await screen.findByRole("table", { name: "Mask versions" });
    fireEvent.click(within(table).getByRole("button", { name: "Use" }));
    await waitFor(() =>
      expect(
        calls.some((c) => c.method === "PUT" && (c.body as { version: number }).version === 1),
      ).toBe(true),
    );
  });
});
