import type { NavItem } from "../design";

/** Sections and the ROADMAP milestone that builds each one. */
export const sections: Array<NavItem & { milestone?: string; summary: string }> = [
  {
    to: "/archive",
    label: "Archive",
    milestone: "M2",
    summary: "The catalogue of specimens: upload, categorise, browse.",
  },
  {
    to: "/specimens",
    label: "Specimens",
    milestone: "M2–M7",
    summary: "One page per item: photograph, mask, palette, print structure, nearest neighbours.",
  },
  {
    to: "/findings",
    label: "Findings",
    milestone: "M8",
    summary: "Experiment 001: concentration, redundancy, escalation.",
  },
  {
    to: "/similarity",
    label: "Similarity",
    milestone: "M7",
    summary: "Pairwise similarity, nearest neighbours, near-duplicates.",
  },
  {
    to: "/outfits",
    label: "Outfits",
    milestone: "M9",
    summary: "Combinations from the styling rules, each with its reasons.",
  },
  {
    to: "/studio",
    label: "Studio",
    milestone: "M5, M10",
    summary: "Stills and Reels for TikTok and Instagram, built only from measured results.",
  },
  {
    to: "/sessions",
    label: "Sessions",
    milestone: "M13",
    summary: "Photographs grouped by light, each group corrected with a grey card.",
  },
  {
    to: "/methods",
    label: "Methods",
    milestone: "M4",
    summary: "Every analyzer, its version, parameters and last run.",
  },
  { to: "/style-sheet", label: "Style sheet", summary: "The design system, for review." },
];
