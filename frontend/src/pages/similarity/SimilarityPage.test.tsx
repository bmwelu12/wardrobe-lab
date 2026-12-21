import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { Compare, Neighbours } from "../../api/client";
import { makeSimilarity, mockApi } from "../../test/mockApi";
import { NeighboursSection } from "../specimen/neighbours/NeighboursSection";
import { ComparePage } from "./ComparePage";
import { SimilarityPage } from "./SimilarityPage";

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>;
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <Routes>
        <Route path="/similarity" element={<SimilarityPage />} />
        <Route path="/similarity/compare/:a/:b" element={<ComparePage />} />
        <Route path="*" element={<Where />} />
      </Routes>
      <Where />
    </MemoryRouter>,
  );
}

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear();
});

describe("SimilarityPage", () => {
  it("draws the matrix with near-duplicates outlined, and a cell opens the comparison", async () => {
    mockApi({ "GET /api/similarity": makeSimilarity() });
    renderAt("/similarity");
    const cell = await screen.findByTestId("cell-0-1");
    expect(cell.getAttribute("stroke")).not.toBe("none"); // 1 and 2 are flagged
    expect(screen.getByTestId("cell-0-2").getAttribute("stroke")).toBe("none");
    expect(screen.getByRole("list", { name: "Near-duplicate pairs" })).toHaveTextContent(
      "No. 001 · No. 002",
    );
    expect(screen.getByText(/upper Tukey fence of all 3 pair similarities/)).toBeInTheDocument();
    expect(screen.getByText(/print not measured/)).toBeInTheDocument();
    fireEvent.click(cell);
    await waitFor(() =>
      expect(screen.getAllByTestId("where")[0]).toHaveTextContent("/similarity/compare/1/2"),
    );
  });

  it("says when the 95th percentile replaces a fence no pair can reach", async () => {
    const base = makeSimilarity();
    mockApi({
      "GET /api/similarity": makeSimilarity({
        threshold: {
          ...base.threshold!,
          value: 0.95,
          auto: 0.95,
          auto_rule: "p95",
          fence: 1.4,
          p95: 0.95,
        },
      }),
    });
    renderAt("/similarity");
    expect(
      await screen.findByText(/the 95th percentile of all 3 pair similarities/),
    ).toBeInTheDocument();
    expect(screen.getByText(/= 1\.400\), is above 1/)).toBeInTheDocument();
  });

  it("sends new weights and an owner threshold, and keeps them", async () => {
    const { calls } = mockApi({
      "GET /api/similarity": ({ url }: { url: URL }) =>
        makeSimilarity({
          weights: {
            palette: Number(url.searchParams.get("palette") ?? 0.6),
            texture: Number(url.searchParams.get("texture") ?? 0.4),
          },
          threshold: url.searchParams.has("threshold")
            ? {
                ...makeSimilarity().threshold!,
                value: Number(url.searchParams.get("threshold")),
                rule: "owner",
              }
            : makeSimilarity().threshold,
        }),
    });
    renderAt("/similarity");
    fireEvent.change(await screen.findByLabelText("Palette weight"), { target: { value: "1" } });
    await waitFor(() => expect(calls.at(-1)!.path).toBe("/api/similarity?palette=1"));
    fireEvent.click(screen.getByLabelText(/Automatic/));
    await waitFor(() => expect(calls.at(-1)!.path).toBe("/api/similarity?palette=1&threshold=0.9"));
    fireEvent.change(await screen.findByLabelText("Threshold"), { target: { value: "0.5" } });
    await waitFor(() => expect(calls.at(-1)!.path).toBe("/api/similarity?palette=1&threshold=0.5"));
    expect(JSON.parse(localStorage.getItem("wardrobe-lab.similarity")!)).toEqual({
      palette: 1,
      threshold: 0.5,
    });
  });

  it("says how many specimens are still needed", async () => {
    mockApi({
      "GET /api/similarity": makeSimilarity({ ready: false, n: 2, items: [], threshold: null }),
    });
    renderAt("/similarity");
    expect(await screen.findByText(/at least 3 specimens/)).toHaveTextContent("2 have them so far");
  });
});

const compare: Compare = {
  kind: "measured",
  snapshot_id: 7,
  weights: { palette: 0.6, texture: 0.4 },
  formula: "S = …",
  a: makeSimilarity().items[0]!,
  b: makeSimilarity().items[1]!,
  similarity: 0.97,
  palette_distance: 1.1,
  palette_norm: 1.1 / 30,
  texture_distance: 0.4,
  texture_norm: 0.1,
  rank_of_b_for_a: 1,
  rank_of_a_for_b: 1,
  n: 3,
  threshold: 0.9,
  threshold_rule: "Q3 + 1.5 × IQR of pair similarities (0.900)",
  near_duplicate: true,
  flows: [
    { a: 0, b: 0, mass: 0.8, delta_e00: 0.6 },
    { a: 1, b: 1, mass: 0.2, delta_e00: 0.1 },
  ],
  shared: [
    { a: 0, b: 0, mass: 0.8, delta_e00: 0.6 },
    { a: 1, b: 1, mass: 0.2, delta_e00: 0.1 },
  ],
  shared_delta_e00: 5,
  texture: [
    {
      key: "edge_density",
      label: "Edge density",
      unit: "edge px ÷ item px",
      a: 0.08,
      b: 0.077,
      z_a: 1,
      z_b: 0.9,
    },
    {
      key: "high_freq_rms",
      label: "High-frequency energy",
      unit: "RMS at photo scale",
      a: null,
      b: 0.2,
      z_a: null,
      z_b: 0.3,
    },
  ],
};

describe("ComparePage", () => {
  it("shows what the similarity is made of", async () => {
    mockApi({ "GET /api/similarity/compare": compare });
    renderAt("/similarity/compare/1/2");
    expect(await screen.findByTestId("similarity")).toHaveTextContent("0.97");
    expect(screen.getByText(/Near-duplicate/)).toBeInTheDocument();
    expect(screen.getByText("1.1 ΔE00")).toBeInTheDocument();
    // 0.6 × (1.1 ÷ 30) ÷ 1 = 0.022
    expect(screen.getByText(/0\.037 → 0\.022/)).toBeInTheDocument();
    expect(screen.getByText(/No. 002 is No. 001's 1st most similar/)).toBeInTheDocument();
    const shared = screen.getByRole("list", { name: "Shared colours" });
    expect(within(shared).getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByRole("img", { name: /Palette flow/ }).querySelectorAll("path")).toHaveLength(
      2,
    );
  });

  it("shows an unmeasured texture feature as not measured, never as zero", async () => {
    mockApi({ "GET /api/similarity/compare": compare });
    renderAt("/similarity/compare/1/2");
    const table = await screen.findByRole("table", { name: "Texture features compared" });
    const row = within(table)
      .getByText(/High-frequency energy/)
      .closest("tr")!;
    expect(row).toHaveTextContent("not measured");
    expect(row).toHaveTextContent("left out");
  });
});

describe("NeighboursSection", () => {
  it("lists the nearest specimens, each linking to the comparison", async () => {
    const sim = makeSimilarity();
    const nb: Neighbours = {
      kind: "measured",
      snapshot_id: 7,
      item_id: 1,
      weights: { palette: 0.6, texture: 0.4 },
      n: 3,
      threshold: 0.9,
      threshold_rule: "Q3 + 1.5 × IQR of pair similarities (0.900)",
      neighbours: [
        {
          rank: 1,
          item: sim.items[1]!,
          similarity: 0.97,
          palette_distance: 1.1,
          texture_distance: 0.4,
        },
        {
          rank: 2,
          item: sim.items[2]!,
          similarity: 0.2,
          palette_distance: 30,
          texture_distance: 4,
        },
      ],
    };
    mockApi({ "GET /api/items/1/neighbours": nb });
    const item = {
      id: 1,
      analysis: { print: { state: "ok", structure_id: 11, texture_id: 12 } },
    } as unknown as Parameters<typeof NeighboursSection>[0]["item"];
    render(
      <MemoryRouter>
        <NeighboursSection item={item} />
      </MemoryRouter>,
    );
    const list = await screen.findByRole("list", { name: "Nearest neighbours" });
    expect(within(list).getAllByRole("listitem")).toHaveLength(2);
    expect(screen.getByRole("link", { name: "Compare with No. 002" })).toHaveAttribute(
      "href",
      "/similarity/compare/1/2",
    );
    expect(within(list).getAllByText("Near-duplicate")).toHaveLength(1);
  });
});
