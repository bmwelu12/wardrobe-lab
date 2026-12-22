import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Item, PrintIndex, PrintResult } from "../../../api/client";
import { AS_PHOTOGRAPHED, isolated, makeItem, makeMask, mockApi } from "../../../test/mockApi";
import { PrintSection } from "./PrintSection";

const prov = (analyzer: string) => ({
  analyzer,
  version: "1.0.0",
  params: { canny_low: 30, canny_high: 60, blur_sigma: 1, fft_cutoff: 0.1 },
  params_hash: "a".repeat(64),
  overrides: null,
  input_hash: "b".repeat(64),
  mask_version: 1,
  basis: AS_PHOTOGRAPHED,
  duration_ms: 420,
  created_at: "2026-12-20T09:00:00Z",
});

export const printResult: PrintResult = {
  structure: {
    kind: "measured",
    id: 21,
    status: "ok",
    failure_reason: null,
    is_current: true,
    inputs: { "colour.kmeans_lab": 9 },
    provenance: prov("print.structure"),
    values: {
      n_pixels: 182334,
      ground: { cluster: 0, hex: "#C39A6D" },
      print_share: 0.236,
      motifs: {
        count: 182,
        density_per_10k: 9.982,
        min_area_px: 19,
        discarded: 4,
        area_median_px: 314,
        area_q25_px: 120,
        area_q75_px: 610,
        diameter_median_px: 20,
        columns: ["x", "y", "area"],
        rows: [
          [300, 400, 900],
          [420, 520, 400],
        ],
      },
      edges: { pixels: 20000, area_px: 162000, density: 0.1234 },
      contrast: {
        rms: 0.2134,
        michelson: 0.5521,
        l_p5: 14.2,
        l_p95: 69.1,
        ground_darkest_print: { cluster: 1, hex: "#20130B", delta_e00: 48.2 },
      },
    },
  },
  texture: {
    kind: "measured",
    id: 22,
    status: "ok",
    failure_reason: null,
    is_current: true,
    inputs: {},
    provenance: prov("texture.glcm_fft"),
    values: {
      n_pixels: 182334,
      glcm: {
        levels: 32,
        table: [],
        mean: { contrast: 3.41, homogeneity: 0.612, energy: 0.2, correlation: 0.9 },
        by_distance: {},
      },
      entropy_bits: 4.87,
      fft: {
        patch: { x: 260, y: 300, side: 8 },
        high_freq_rms: 7.42,
        ac_rms: 18.1,
        high_freq_share: 0.181,
        period_px: 38.5,
        peak_prominence: 6.2,
        profile: [0, 10, 40, 8, 3],
        note: null,
      },
    },
  },
  files: {
    edges: "/api/items/1/results/21/files/edges",
    print_layer: "/api/items/1/results/21/files/print_layer",
    spectrum: "/api/items/1/results/22/files/spectrum",
  },
};

export function printIndex(ids: number[], weights: Record<string, number> = {}): PrintIndex {
  const keys = [
    "edge_density",
    "motif_density",
    "contrast_rms",
    "entropy_bits",
    "glcm_contrast",
    "high_freq_rms",
  ];
  return {
    kind: "measured",
    weights: Object.fromEntries(keys.map((k) => [k, weights[k] ?? 1])),
    metrics: keys.map((k) => ({
      key: k,
      label: k,
      unit: "u",
      analyzer: "print.structure",
      n: ids.length,
      mean: 1,
      sd: 0.5,
    })),
    n: ids.length,
    min_n: 3,
    formula: `PII = (${keys.map((k) => `${weights[k] ?? 1}·z(${k})`).join(" + ")}) ÷ 6`,
    rows: ids.map((id, i) => ({
      item_id: id,
      catalogue_number: id,
      name: `Item ${id}`,
      print_family: "leopard",
      values: Object.fromEntries(keys.map((k) => [k, 0.5 + i * 0.5])),
      z: Object.fromEntries(keys.map((k) => [k, -1 + i])),
      index: ids.length >= 3 ? -1 + i : null,
      rank: ids.length >= 3 ? ids.length - i : null,
    })),
  };
}

function measuredItem(): Item {
  const item = isolated(makeItem(1), makeMask(1, 1));
  return {
    ...item,
    analysis: {
      colour: { kind: "measured", state: "ok", result_id: 9, k: 3, palette: [] },
      print: { kind: "measured", state: "ok", structure_id: 21, texture_id: 22 },
    },
  };
}

describe("PrintSection", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("waits for colour first", () => {
    mockApi({});
    render(<PrintSection item={makeItem(1)} onChanged={() => {}} />);
    expect(screen.getByText(/the print is measured once colour \(§ 3\) is/)).toBeInTheDocument();
  });

  it("shows the measurements, the layers and the collection", async () => {
    mockApi({
      "GET /api/items/1/print": printResult,
      "GET /api/collection/print": printIndex([1, 2, 3]),
    });
    render(<PrintSection item={measuredItem()} onChanged={() => {}} />);
    expect(await screen.findByRole("img", { name: "Print structure: edges" })).toBeInTheDocument();
    expect(screen.getByTestId("overlay-edges")).toBeInTheDocument();
    expect(screen.getByText(/12.3% of the item's pixels, outline excluded/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Motifs" }));
    expect(screen.getAllByTestId("motif")).toHaveLength(2);
    expect(screen.getByText(/182 motifs, each drawn as a circle/)).toBeInTheDocument();
    expect(screen.getByText(/largest 2 shown/)).toBeInTheDocument();
    expect(
      screen.getByRole("img", { name: "Radially averaged power spectrum" }),
    ).toBeInTheDocument();
    expect(screen.getByText(/The strongest repeat is every 38.5 px/)).toBeInTheDocument();
    const fig = await screen.findByRole("figure", { name: /Against the collection/ });
    expect(within(fig).getAllByRole("img").length).toBe(6);
    // Data view of the first figure lists every measurement.
    fireEvent.click(screen.getAllByRole("button", { name: "View data" })[0]!);
    const table = screen.getByRole("table");
    expect(within(table).getByText("Ground ↔ darkest print")).toBeInTheDocument();
    expect(within(table).getByText("48.2")).toBeInTheDocument();
    expect(within(table).getByText("#C39A6D ↔ #20130B")).toBeInTheDocument();
  });

  it("reports a failure with its reason", () => {
    mockApi({});
    const item = measuredItem();
    item.analysis.print = {
      kind: "measured",
      state: "failed",
      failure_reason: "needs a colour.kmeans_lab result, which failed: too few pixels",
    };
    render(<PrintSection item={item} onChanged={() => {}} />);
    expect(screen.getByRole("alert")).toHaveTextContent("which failed: too few pixels");
  });
});

describe("PrintIndexSection weights", () => {
  afterEach(() => {
    vi.unstubAllGlobals();
    localStorage.clear();
  });

  it("refetches with your weights and shows the formula", async () => {
    const { PrintIndexSection } = await import("../../archive/PrintIndexSection");
    const { MemoryRouter } = await import("react-router-dom");
    const { calls } = mockApi({
      "GET /api/collection/print": ({ url }: { url: URL }) => {
        const w = Object.fromEntries(
          url.searchParams.getAll("weights").map((p) => [p.split(":")[0], Number(p.split(":")[1])]),
        );
        return printIndex([1, 2, 3], w);
      },
    });
    render(
      <MemoryRouter>
        <PrintIndexSection refreshKey="a" />
      </MemoryRouter>,
    );
    expect(await screen.findByTestId("pii-formula")).toHaveTextContent("1·z(edge_density)");
    fireEvent.change(screen.getByLabelText("Weight for edge_density"), { target: { value: "3" } });
    await waitFor(() =>
      expect(screen.getByTestId("pii-formula")).toHaveTextContent("3·z(edge_density)"),
    );
    expect(calls.at(-1)!.path).toContain("weights=edge_density%3A3");
    expect(JSON.parse(localStorage.getItem("wardrobe-lab.pii-weights")!)).toEqual({
      edge_density: 3,
    });
    expect(screen.getByRole("list", { name: "Ranking" }).children).toHaveLength(3);
  });

  it("explains why there is no index below three specimens", async () => {
    const { PrintIndexSection } = await import("../../archive/PrintIndexSection");
    const { MemoryRouter } = await import("react-router-dom");
    mockApi({ "GET /api/collection/print": printIndex([1, 2]) });
    render(
      <MemoryRouter>
        <PrintIndexSection refreshKey="a" />
      </MemoryRouter>,
    );
    expect(await screen.findByText(/needs at least 3 specimens/)).toBeInTheDocument();
  });
});
