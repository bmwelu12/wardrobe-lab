import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { Figure } from "./Figure";

function renderFigure() {
  return render(
    <Figure
      number={3}
      title="Palette"
      kind="measured"
      caption="Share of item pixels."
      method="colour.kmeans_lab v1.0.0"
      data={<table aria-label="figure data" />}
    >
      <svg aria-label="chart" />
    </Figure>,
  );
}

describe("Figure", () => {
  it("shows number, title, caption, method and statement kind", () => {
    renderFigure();
    expect(screen.getByRole("figure", { name: /Fig\. 3\s*Palette/ })).toBeInTheDocument();
    expect(screen.getByText("Share of item pixels.")).toBeInTheDocument();
    expect(screen.getByText("colour.kmeans_lab v1.0.0")).toBeInTheDocument();
    expect(document.querySelector('[data-statement-kind="measured"]')).toBeInTheDocument();
  });

  it("switches between the chart and its data table", () => {
    renderFigure();
    expect(screen.getByLabelText("chart")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "View data" }));
    expect(screen.getByLabelText("figure data")).toBeInTheDocument();
    expect(screen.queryByLabelText("chart")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "View figure" })).toHaveAttribute(
      "aria-expanded",
      "true",
    );
  });
});
