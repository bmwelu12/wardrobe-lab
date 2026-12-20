import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { mockApi } from "../../test/mockApi";
import { MethodsPage } from "./MethodsPage";

describe("MethodsPage", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("lists each method with version, parameters, limitations and runs", async () => {
    mockApi({
      "GET /api/methods": [
        {
          name: "colour.kmeans_lab",
          version: "1.0.0",
          stage: "measurement",
          summary: "Dominant colours.",
          params: { k: null, seed: 42 },
          limitations: ["Colours are as photographed."],
          runs: 3,
          last_run: "2026-12-20T09:00:00Z",
        },
      ],
    });
    render(<MethodsPage />);
    expect(
      await screen.findByRole("heading", { name: "colour.kmeans_lab v1.0.0" }),
    ).toBeInTheDocument();
    const params = screen.getByRole("table", { name: "colour.kmeans_lab parameters" });
    expect(within(params).getByText("auto")).toBeInTheDocument();
    expect(within(params).getByText("42")).toBeInTheDocument();
    expect(screen.getByText("Colours are as photographed.")).toBeInTheDocument();
    expect(screen.getByText("3 runs stored · last 2026-12-20")).toBeInTheDocument();
  });
});
