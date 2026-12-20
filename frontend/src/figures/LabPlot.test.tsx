import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { LabPlot, labExtent } from "./LabPlot";

describe("LabPlot", () => {
  it("uses a symmetric extent that covers every point", () => {
    expect(labExtent([])).toBe(20);
    expect(labExtent([{ a: 9.6, b: 27.3 }])).toBe(40);
    expect(labExtent([{ a: -61, b: 2 }])).toBe(70);
  });

  it("draws one centre per cluster and every sample", () => {
    render(
      <LabPlot
        width={400}
        title="plot"
        centres={[
          { hex: "#C49A6C", a: 9.6, b: 27.3, share: 0.76 },
          { hex: "#1C1410", a: 2.1, b: 3.4, share: 0.24 },
        ]}
        samples={[
          { a: 9, b: 27, hex: "#C49A6C" },
          { a: 2, b: 3, hex: "#1C1410" },
          { a: 3, b: 4, hex: "#1C1410" },
        ]}
      />,
    );
    expect(screen.getAllByTestId("lab-centre").map((c) => c.getAttribute("data-hex"))).toEqual([
      "#C49A6C",
      "#1C1410",
    ]);
    expect(screen.getByTestId("lab-samples").childElementCount).toBe(3);
  });
});
