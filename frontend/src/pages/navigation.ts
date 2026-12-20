import type { NavItem } from "../design";

/** Sections and the ROADMAP milestone that builds each one. */
export const sections: Array<NavItem & { milestone?: string; summary: string }> = [
  {
    to: "/",
    label: "Archive",
    milestone: "M2",
    summary: "The catalogue of specimens: upload, categorise, browse.",
  },
  {
    to: "/specimens",
    label: "Specimens",
    milestone: "M2–M5",
    summary: "One page per item: photograph, mask, palette, print structure.",
  },
  {
    to: "/findings",
    label: "Findings",
    milestone: "M7",
    summary: "Experiment 001: concentration, redundancy, escalation.",
  },
  {
    to: "/similarity",
    label: "Similarity",
    milestone: "M6",
    summary: "Pairwise similarity, nearest neighbours, near-duplicates.",
  },
  {
    to: "/outfits",
    label: "Outfits",
    milestone: "M8",
    summary: "Combinations from the styling rules, each with its reasons.",
  },
  {
    to: "/exports",
    label: "Exports",
    milestone: "M9",
    summary: "Editorial graphics for TikTok and Instagram.",
  },
  {
    to: "/methods",
    label: "Methods",
    milestone: "M4",
    summary: "Every analyzer, its version, parameters and last run.",
  },
  { to: "/style", label: "Style sheet", summary: "The design system, for review." },
];
