import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";
import { makeOutfits, mockApi, vocabulary } from "./test/mockApi";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

const baseRoutes = {
  "GET /api/health": { status: "ok", version: "0.1.0" },
  "GET /api/items": [],
  "GET /api/vocabulary": vocabulary,
  "GET /api/experiments/e001/status": status("not_computed", null),
};

function status(state: string, version: string | null) {
  return {
    experiment: "e001",
    state,
    version: "1.1.0",
    snapshot_id: version ? 4 : null,
    snapshot_version: version,
    computed_at: null,
    current_fingerprint: "f",
    total_items: 0,
    specimens_measured: 0,
    missing_measurements: [],
    findings: 0,
    withheld: [],
    error: null,
  };
}

describe("App", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("shows the masthead, navigation and API status", async () => {
    mockApi(baseRoutes);
    renderAt("/");
    expect(screen.getByText("The Wardrobe Lab")).toBeInTheDocument();
    expect(
      await screen.findByText("Experiment 001 · No specimens yet · Findings not yet computed"),
    ).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Sections" })).toBeInTheDocument();
    expect(await screen.findByText(/connected · 0\.1\.0/)).toBeInTheDocument();
  });

  it("reads the findings status from the API, not from the page", async () => {
    mockApi({
      ...baseRoutes,
      "GET /api/experiments/e001/status": status("complete", "1.1.0"),
    });
    renderAt("/");
    expect(
      await screen.findByText("Experiment 001 · No specimens yet · Findings v1.1.0 · complete"),
    ).toBeInTheDocument();
  });

  it("says when the API is not running", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))),
    );
    renderAt("/");
    expect(await screen.findByText(/API · not running/)).toBeInTheDocument();
    expect(await screen.findByText(/Could not reach the lab/)).toBeInTheDocument();
  });

  it("opens the Outfits section, which is built in M9", async () => {
    mockApi({ ...baseRoutes, "GET /api/outfits": makeOutfits() });
    renderAt("/outfits");
    expect(await screen.findByTestId("outfit-1")).toBeInTheDocument();
    expect(screen.queryByText(/arrives in milestone/)).toBeNull();
  });

  it("labels every figure and finding on the style sheet as example data", () => {
    mockApi(baseRoutes);
    renderAt("/style-sheet");
    expect(screen.getByRole("note")).toHaveTextContent(/example data for layout only/);
    for (const fig of screen.getAllByRole("figure")) {
      expect(fig.querySelector('[data-statement-kind="example"]')).not.toBeNull();
      expect(fig.querySelector('[data-statement-kind="measured"]')).toBeNull();
    }
  });
});
