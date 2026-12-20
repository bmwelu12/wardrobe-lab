import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { StatementMarker } from "./StatementMarker";

describe("StatementMarker", () => {
  it.each([
    ["measured", "■", "Measured"],
    ["recorded", "□", "Recorded"],
    ["opinion", "◆", "Styling opinion"],
    ["example", "○", "Example data"],
  ] as const)("labels %s statements", (kind, glyph, label) => {
    const { container } = render(<StatementMarker kind={kind} />);
    const el = container.querySelector(`[data-statement-kind="${kind}"]`);
    expect(el).toHaveTextContent(`${glyph}${label}`);
    expect(screen.getByLabelText(new RegExp(`^${label}:`))).toBeInTheDocument();
  });

  it("tells screen readers that example data is not a measurement", () => {
    render(<StatementMarker kind="example" />);
    expect(screen.getByLabelText(/Not a measurement/)).toBeInTheDocument();
  });
});
