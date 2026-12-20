import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { isolated, makeItem, makeMask, mockApi } from "../../../test/mockApi";
import { IsolationSection } from "./IsolationSection";

describe("IsolationSection", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("waits while isolation is pending", () => {
    mockApi({ "GET /api/items/3/masks": [] });
    render(<IsolationSection item={makeItem(3)} onChanged={() => {}} />);
    expect(screen.getByText(/Isolating the item/)).toBeInTheDocument();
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

  it("sends a frame and strokes as a correction of the current version", async () => {
    const mask = makeMask(3, 2);
    const { calls } = mockApi({
      "GET /api/items/3/masks": [mask],
      "POST /api/items/3/masks": makeMask(3, 3, { created_by: "owner" }),
    });
    const onChanged = vi.fn();
    render(<IsolationSection item={isolated(makeItem(3), mask)} onChanged={onChanged} />);
    fireEvent.click(await screen.findByRole("button", { name: "Correct the mask" }));

    const stage = screen.getByTestId("mask-editor-stage");
    stage.getBoundingClientRect = () =>
      ({ left: 0, top: 0, width: 384, height: 512, right: 384, bottom: 512 }) as DOMRect;
    const run = screen.getByRole("button", { name: "Run isolation" });
    expect(run).toBeDisabled();

    // A keep stroke (default tool), then a frame.
    fireEvent.pointerDown(stage, { clientX: 100, clientY: 100, pointerId: 1 });
    fireEvent.pointerMove(stage, { clientX: 150, clientY: 100, pointerId: 1 });
    fireEvent.pointerUp(stage, { pointerId: 1 });
    fireEvent.click(screen.getByRole("radio", { name: "Frame" }));
    fireEvent.pointerDown(stage, { clientX: 10, clientY: 10, pointerId: 1 });
    fireEvent.pointerMove(stage, { clientX: 300, clientY: 500, pointerId: 1 });
    fireEvent.pointerUp(stage, { pointerId: 1 });

    fireEvent.click(run);
    await waitFor(() => expect(onChanged).toHaveBeenCalled());
    const post = calls.find((c) => c.method === "POST")!;
    expect(post.body).toEqual({
      base_version: 2,
      rect: { x: 20, y: 20, width: 580, height: 980 },
      strokes: [
        {
          mode: "item",
          width: 24,
          points: [
            [200, 200],
            [300, 200],
          ],
        },
      ],
    });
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
