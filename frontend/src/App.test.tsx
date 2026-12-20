import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { App } from "./App";

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

describe("App", () => {
  beforeEach(() => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response(JSON.stringify({ status: "ok", version: "0.1.0" }))),
    );
  });
  afterEach(() => vi.unstubAllGlobals());

  it("shows the masthead, navigation and API status", async () => {
    renderAt("/");
    expect(screen.getByText("The Wardrobe Lab")).toBeInTheDocument();
    expect(screen.getByText(/No specimens analysed · Analysis not yet run/)).toBeInTheDocument();
    expect(screen.getByRole("navigation", { name: "Sections" })).toBeInTheDocument();
    expect(await screen.findByText(/connected · 0\.1\.0/)).toBeInTheDocument();
  });

  it("says when the API is not running", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Promise.reject(new TypeError("Failed to fetch"))),
    );
    renderAt("/");
    expect(await screen.findByText(/not running/)).toBeInTheDocument();
  });

  it("marks unbuilt sections with their milestone", () => {
    renderAt("/similarity");
    expect(screen.getByText(/arrives in milestone M6/)).toBeInTheDocument();
  });

  it("labels every figure and finding on the style sheet as example data", () => {
    renderAt("/style");
    expect(screen.getByRole("note")).toHaveTextContent(/example data for layout only/);
    for (const fig of screen.getAllByRole("figure")) {
      expect(fig.querySelector('[data-statement-kind="example"]')).not.toBeNull();
      expect(fig.querySelector('[data-statement-kind="measured"]')).toBeNull();
    }
  });
});
