import { fireEvent, render, screen, within } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { makeFindings, mockApi } from "../../test/mockApi";
import { FindingsPage } from "./FindingsPage";

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>;
}

function renderPage() {
  return render(
    <MemoryRouter initialEntries={["/findings"]}>
      <Routes>
        <Route path="/findings" element={<FindingsPage />} />
        <Route path="*" element={<Where />} />
      </Routes>
    </MemoryRouter>,
  );
}

afterEach(() => vi.unstubAllGlobals());

describe("FindingsPage", () => {
  it("shows the Obsession Profile with one scale per axis, never one score", async () => {
    mockApi({ "GET /api/experiments/e001/findings": makeFindings() });
    renderPage();
    expect(
      await screen.findByRole("heading", { name: /Can you quantify an obsession/ }),
    ).toBeInTheDocument();
    for (const key of ["concentration", "ground", "redundancy", "escalation", "family"])
      expect(screen.getByTestId(`axis-${key}`)).toBeInTheDocument();
    expect(within(screen.getByTestId("axis-concentration")).getByText("82")).toBeInTheDocument();
    expect(
      within(screen.getByTestId("axis-escalation")).getByText("not enough data"),
    ).toBeInTheDocument();
    expect(screen.getByText(/not combined into one score/)).toBeInTheDocument();
    expect(screen.getByTestId("findings-meta")).toHaveTextContent(
      "6 measured print pieces of 7 catalogued · 3 of 4 findings available",
    );
  });

  it("gives each finding its value, formula, n, kind and the pieces behind it", async () => {
    mockApi({ "GET /api/experiments/e001/findings": makeFindings() });
    renderPage();
    const conc = await screen.findByTestId("finding-palette_concentration");
    expect(within(conc).getByTestId("finding-palette_concentration-value")).toHaveTextContent(
      "2.4effective colours",
    );
    expect(
      within(conc).getByText(/H = Σ sᵢ²; effective number of colours = 1\/H · n = 6/),
    ).toBeInTheDocument();
    expect(conc.querySelectorAll('[data-statement-kind="measured"]').length).toBeGreaterThan(0);
    expect(within(conc).getByTestId("chart-swatches")).toBeInTheDocument();
    const pieces = within(conc).getByRole("list", { name: "Pieces behind Palette concentration" });
    expect(within(pieces).getAllByRole("link")).toHaveLength(3);

    // A recorded finding is marked recorded, not measured.
    const fam = screen.getByTestId("finding-family_mix");
    expect(fam.querySelectorAll('[data-statement-kind="recorded"]').length).toBeGreaterThan(0);
    expect(fam.querySelector('[data-statement-kind="measured"]')).toBeNull();

    // Escalation rests on both kinds and says why it is not available.
    const esc = screen.getByTestId("finding-escalation");
    expect(esc.querySelector('[data-statement-kind="measured"]')).toBeInTheDocument();
    expect(esc.querySelector('[data-statement-kind="recorded"]')).toBeInTheDocument();
    expect(within(esc).getByTestId("finding-escalation-reason")).toHaveTextContent(
      "needs at least 10 print pieces",
    );
    expect(within(esc).queryByRole("figure")).toBeNull();
  });

  it("links pieces to their specimen pages and lists exclusions", async () => {
    mockApi({ "GET /api/experiments/e001/findings": makeFindings() });
    renderPage();
    const intensity = await screen.findByTestId("finding-intensity");
    expect(within(intensity).getByText("Leopard coat")).toBeInTheDocument();
    expect(screen.getByText(/partner piece \(print family: none\)/)).toBeInTheDocument();
    fireEvent.click(within(intensity).getAllByRole("link")[0]!);
    expect(screen.getByTestId("where")).toHaveTextContent("/specimens/4");
  });

  it("shows an error when the API fails", async () => {
    mockApi({});
    renderPage();
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});
