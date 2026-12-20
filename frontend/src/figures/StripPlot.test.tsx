import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StripPlot } from "./StripPlot";

describe("StripPlot", () => {
  it("places points on a linear scale between the margins", () => {
    render(
      <StripPlot
        title="t"
        unit="u"
        domain={[0, 1]}
        width={248}
        points={[
          { id: "lo", label: "lo", value: 0 },
          { id: "mid", label: "mid", value: 0.5 },
          { id: "hi", label: "hi", value: 1 },
        ]}
      />,
    );
    const xs = screen.getAllByTestId("strip-point").map((g) => Number(g.getAttribute("data-x")));
    expect(xs).toEqual([24, 124, 224]);
  });

  it("labels only the highlighted point", () => {
    render(
      <StripPlot
        title="t"
        unit="u"
        domain={[0, 1]}
        highlightId="b"
        points={[
          { id: "a", label: "first", value: 0.2 },
          { id: "b", label: "second", value: 0.4 },
        ]}
      />,
    );
    expect(screen.getByText("SECOND")).toBeInTheDocument();
    expect(screen.queryByText("FIRST")).not.toBeInTheDocument();
  });
});
