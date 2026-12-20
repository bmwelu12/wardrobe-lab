import type { components } from "../api/schema";

/** Statement kinds come from the API schema, so both sides share one definition. */
export type StatementKind = components["schemas"]["StatementKind"];

/**
 * "example" marks layout-only sample content (the style sheet). It is never a
 * measurement, and the interface says so wherever it appears.
 */
export type MarkerKind = StatementKind | "example";

export const markerSpec: Record<
  MarkerKind,
  { glyph: string; label: string; description: string; className: string }
> = {
  measured: {
    glyph: "■",
    label: "Measured",
    description: "Computed from the photograph by a versioned, deterministic method.",
    className: "text-black",
  },
  recorded: {
    glyph: "□",
    label: "Recorded",
    description: "Entered by the owner.",
    className: "text-espresso",
  },
  opinion: {
    glyph: "◆",
    label: "Styling opinion",
    description: "Produced by the styling rules; a subjective recommendation.",
    className: "text-oxblood",
  },
  example: {
    glyph: "○",
    label: "Example data",
    description: "Sample values for layout only. Not a measurement.",
    className: "text-taupe",
  },
};
