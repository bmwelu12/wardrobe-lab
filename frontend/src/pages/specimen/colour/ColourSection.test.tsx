import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { coloured, isolated, makeColour, makeItem, makeMask, mockApi } from "../../../test/mockApi";
import { ColourSection } from "./ColourSection";

const base = isolated(makeItem(4), makeMask(4, 1));

describe("ColourSection", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("waits for a usable mask before measuring", () => {
    mockApi({});
    render(<ColourSection item={makeItem(4)} onChanged={() => {}} />);
    expect(screen.getByText(/once § 2 has a usable mask/)).toBeInTheDocument();
  });

  it("says when colour is being measured", () => {
    mockApi({});
    const item = {
      ...base,
      analysis: {
        ...base.analysis,
        colour: { kind: "measured" as const, state: "pending" as const },
      },
    };
    render(<ColourSection item={item} onChanged={() => {}} />);
    expect(screen.getByText("Measuring colour…")).toBeInTheDocument();
  });

  it("shows the measured palette, the a*–b* plot, the table and how k was chosen", async () => {
    const result = makeColour(4, 9);
    mockApi({ "GET /api/items/4/colour": result });
    render(<ColourSection item={coloured(base, result)} onChanged={() => {}} />);
    const strip = await screen.findByRole("img", { name: "Palette strip" });
    expect(
      within(strip)
        .getAllByTestId("palette-segment")
        .map((s) => s.getAttribute("data-hex")),
    ).toEqual(["#C49A6C", "#1C1410", "#78502F"]);
    const plot = screen.getByRole("img", { name: "Colour positions in CIELAB a*–b*" });
    expect(within(plot).getAllByTestId("lab-centre")).toHaveLength(3);
    expect(screen.getByText("k = 3")).toBeInTheDocument();
    expect(screen.getByText(/within 5 % of the best/)).toBeInTheDocument();
    const scores = screen.getByRole("table", { name: "Silhouette score by k" });
    expect(within(scores).getByText("0.877 ←")).toBeInTheDocument();
    expect(screen.getAllByText("peru (4.2)").length).toBeGreaterThan(0);
    expect(screen.getAllByText(/colour.kmeans_lab v1.0.0/).length).toBe(2);
    expect(screen.getAllByText("Measured").length).toBeGreaterThan(0);
  });

  it("re-measures with the owner's k, and back to automatic", async () => {
    const result = makeColour(4, 9);
    const owner = makeColour(
      4,
      10,
      { provenance: { ...result.provenance, overrides: { k: 2 } } },
      { k: 2, k_fitted: 2, k_method: "owner", silhouette: {} },
    );
    const { calls } = mockApi({
      "GET /api/items/4/colour": result,
      "POST /api/items/4/colour": ({ body }: { body: unknown }) =>
        (body as { k: number | null }).k ? owner : result,
    });
    const onChanged = vi.fn();
    render(<ColourSection item={coloured(base, result)} onChanged={onChanged} />);
    const select = await screen.findByLabelText("Set k yourself");
    fireEvent.change(select, { target: { value: "2" } });
    expect(await screen.findByText("Set by you (2 clusters fitted).")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Set k yourself"), { target: { value: "" } });
    await waitFor(() => expect(screen.getByText("k = 3")).toBeInTheDocument());
    expect(calls.filter((c) => c.method === "POST").map((c) => c.body)).toEqual([
      { k: 2 },
      { k: null },
    ]);
    expect(onChanged).toHaveBeenCalledTimes(2);
  });

  it("warns when the mask it measured has isolation warnings", async () => {
    const result = makeColour(4, 9);
    const mask = makeMask(4, 1);
    const flagged = isolated(makeItem(4), {
      ...mask,
      quality: { ...mask.quality!, warnings: ["parts of the item may be missing"] },
    });
    mockApi({ "GET /api/items/4/colour": result });
    render(<ColourSection item={coloured(flagged, result)} onChanged={() => {}} />);
    expect(await screen.findByRole("note")).toHaveTextContent(
      "Measured on a mask with isolation warnings",
    );
  });

  it("lists merged clusters with the reason", async () => {
    const result = makeColour(
      4,
      9,
      {},
      {
        k_fitted: 4,
        merges: [
          { colours: ["#131612", "#141215"], reason: "no_gap", delta_e00: 5.98, gap_ratio: 1.5 },
        ],
      },
    );
    mockApi({ "GET /api/items/4/colour": result });
    render(<ColourSection item={coloured(base, result)} onChanged={() => {}} />);
    const merges = await screen.findByRole("list", { name: "Merged clusters" });
    expect(merges).toHaveTextContent("#131612 + #141215 · no gap between them (ΔE₀₀ 6.0)");
  });

  it("states a failure plainly", async () => {
    const result = makeColour(4, 9, {
      status: "failed",
      failure_reason: "too few item pixels",
      values: null,
      files: null,
    });
    mockApi({ "GET /api/items/4/colour": result });
    render(<ColourSection item={coloured(base, result)} onChanged={() => {}} />);
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Colour could not be measured: too few item pixels.",
    );
  });
});
