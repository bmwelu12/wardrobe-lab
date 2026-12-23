import { fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import { makeOutfits, mockApi } from "../../test/mockApi";
import { OutfitsPage } from "./OutfitsPage";
import { lineOffset, RulesPage } from "./RulesPage";

const renderAt = (node: JSX.Element) => render(<MemoryRouter>{node}</MemoryRouter>);

afterEach(() => {
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

describe("OutfitsPage", () => {
  it("labels every outfit as styling opinion, with its reasons and its trace", async () => {
    mockApi({ "GET /api/outfits": makeOutfits() });
    renderAt(<OutfitsPage />);
    const first = await screen.findByTestId("outfit-1");
    expect(first.querySelector('[data-statement-kind="opinion"]')).toBeInTheDocument();
    expect(
      screen.getByTestId("outfit-2").querySelector('[data-statement-kind="opinion"]'),
    ).toBeVisible();
    expect(within(first).getByTestId("outfit-score")).toHaveTextContent("0.82");
    // The opinion in words: the explanation written from this outfit's own pieces.
    expect(within(first).getByTestId("outfit-reasons")).toHaveTextContent(
      /^Leopard on leopard works here: the leopard coat and the leopard skirt.*The knitwear in tan/,
    );
    expect(
      within(screen.getByTestId("outfit-2")).getByTestId("outfit-reasons"),
    ).not.toHaveTextContent("leopard skirt");
    // The trace keeps measured and recorded values apart.
    const tonal = within(first).getByTestId("trace-tonal-print-pairing");
    expect(within(tonal).getByLabelText("measured")).toBeInTheDocument();
    expect(tonal).toHaveTextContent("No. 001 ↔ No. 002: 2.0 ΔE00 ✓");
    expect(
      within(within(first).getByTestId("trace-features-a-print")).getByLabelText("recorded"),
    ).toBeInTheDocument();
    expect(within(first).getByTestId("trace-one-statement-print")).toHaveTextContent(
      "excused by tonal-print-pairing",
    );
    expect(screen.getByTestId("outfits-meta")).toHaveTextContent(
      "4 pieces in the pool · 11 combinations · 3 pruned by constraints · 6 rejected · 2 valid · rules v1",
    );
    expect(screen.getByText(/Combinations removed by each constraint/)).toBeInTheDocument();
    expect(screen.getByText("(type not recorded)")).toBeInTheDocument();
  });

  it("records worn and rejected verdicts apart from the scores", async () => {
    const { calls } = mockApi({
      "GET /api/outfits": makeOutfits(),
      "POST /api/outfits/feedback": { kind: "recorded" },
    });
    renderAt(<OutfitsPage />);
    const first = await screen.findByTestId("outfit-1");
    fireEvent.click(within(first).getByRole("button", { name: "Worn" }));
    await waitFor(() =>
      expect(calls.find((c) => c.method === "POST")?.body).toEqual({
        item_ids: [1, 2, 4],
        verdict: "worn",
        recommendation_id: 11,
      }),
    );
    const second = screen.getByTestId("outfit-2");
    expect(second.querySelector('[data-statement-kind="recorded"]')).toBeInTheDocument();
    expect(second).toHaveTextContent("You marked this worn on 19/12/2026.");
  });

  it("explains an empty pool", async () => {
    mockApi({
      "GET /api/outfits": makeOutfits({
        outfits: [],
        stats: { ...makeOutfits().stats, pieces: 0 },
        pool: { pieces: 0, by_type: {}, prints: 0, partners: 0 },
      }),
    });
    renderAt(<OutfitsPage />);
    const empty = await screen.findByTestId("no-outfits");
    expect(empty).toHaveTextContent(/pool is empty/);
    expect(empty).toHaveTextContent(/No\. 009: type not recorded — record its type/);
  });

  it("says why a pool of several pieces gives no outfit", async () => {
    mockApi({ "GET /api/outfits": makeOutfits({ outfits: [] }) });
    renderAt(<OutfitsPage />);
    expect(await screen.findByTestId("no-outfits")).toHaveTextContent(
      "The pool holds 4 pieces (3 garments, 1 bag; 3 print, 1 partner).",
    );
  });
});

describe("RulesPage", () => {
  const saved = {
    kind: "opinion",
    id: 1,
    version: 1,
    yaml: "version: 1\nrules: []\n",
    is_default: true,
    created_at: "2026-12-20T12:00:00Z",
    size: { min: 2, max: 4 },
    show: 12,
    rules: [],
  };

  it("previews unsaved rules, points at errors, and saves a new version", async () => {
    let valid = true;
    const { calls } = mockApi({
      "GET /api/styling/rules": saved,
      "POST /api/styling/rules/preview": () =>
        valid
          ? { valid: true, errors: [], result: makeOutfits({ run_id: null }) }
          : {
              valid: false,
              errors: [{ line: 2, path: "rules", message: "List should have at least 1 item" }],
              result: null,
            },
      "PUT /api/styling/rules": { ...saved, version: 2, is_default: false },
    });
    renderAt(<RulesPage />);
    const area = await screen.findByLabelText("Styling rules (YAML)");
    expect(await screen.findByTestId("preview-meta", {}, { timeout: 2000 })).toHaveTextContent(
      "2 valid",
    );
    const save = screen.getByRole("button", { name: "Save as v2" });
    expect(save).toBeDisabled(); // nothing changed yet

    valid = false;
    fireEvent.change(area, { target: { value: "version: 1\nrules: [ ]\n" } });
    const errors = await screen.findByTestId("rule-errors", {}, { timeout: 2000 });
    expect(errors).toHaveTextContent("line 2 rules: List should have at least 1 item");
    expect(save).toBeDisabled();
    fireEvent.click(within(errors).getByRole("button", { name: "line 2" }));
    expect((area as HTMLTextAreaElement).selectionStart).toBe(11);

    valid = true;
    fireEvent.change(area, { target: { value: "version: 1\nrules: [x]\n" } });
    await waitFor(() => expect(save).toBeEnabled(), { timeout: 2000 });
    expect(document.querySelectorAll('[data-statement-kind="opinion"]').length).toBeGreaterThan(1);
    fireEvent.click(save);
    expect(await screen.findByRole("status")).toHaveTextContent("Saved as version 2");
    expect(calls.find((c) => c.method === "PUT")?.body).toEqual({
      yaml: "version: 1\nrules: [x]\n",
    });
  });

  it("finds the start of a line", () => {
    expect(lineOffset("a\nbc\nd", 1)).toBe(0);
    expect(lineOffset("a\nbc\nd", 3)).toBe(5);
    expect(lineOffset("a", 9)).toBe(1);
  });
});
