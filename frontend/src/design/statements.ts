import type { components } from "../api/schema";

/** Statement kinds come from the API schema, so both sides share one definition. */
export type StatementKind = components["schemas"]["StatementKind"];

/**
 * "example" marks layout-only sample content (the style sheet). It is never a
 * measurement, and the interface says so wherever it appears. "choice" marks an outfit
 * the owner picked over the rules' recommendation (a manual override). "footage" marks
 * the owner's own clip or photo in the Studio.
 */
export type MarkerKind = StatementKind | "example" | "choice" | "footage";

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
  choice: {
    glyph: "◇",
    label: "Your choice",
    description: "Picked by the owner, not by the styling rules.",
    className: "text-espresso",
  },
  footage: {
    glyph: "▷",
    label: "Your footage",
    description: "Your own clip or photo. It shows; it measures nothing.",
    className: "text-espresso",
  },
  example: {
    glyph: "○",
    label: "Example data",
    description: "Sample values for layout only. Not a measurement.",
    className: "text-taupe",
  },
};
