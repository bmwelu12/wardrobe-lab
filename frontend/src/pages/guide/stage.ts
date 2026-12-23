import type { Item } from "../../api/client";

/** Where a piece stands in the guided workflow, in the owner's words. */
export type Stage =
  | "details" // type or print family not recorded yet
  | "isolating" // the automatic cut-out is still running
  | "select" // no usable automatic cut-out: choose a section of the print
  | "check" // a cut-out is ready for the owner to check
  | "measuring" // confirmed; measurements are running
  | "remeasure" // measured with an older method: run the measurements again
  | "problem" // a measurement failed on this selection
  | "done"; // measured and counted in the findings

export const STAGE_LABEL: Record<Stage, string> = {
  details: "Needs details",
  isolating: "Finding the piece…",
  select: "Choose a print section",
  check: "Ready to check",
  measuring: "Measuring…",
  remeasure: "Measure again",
  problem: "Try a print section",
  done: "Measured",
};

export function needsDetails(item: Item): boolean {
  return !item.record.type || !item.record.print_family;
}

/** The isolation and measurement stage of the primary photograph. */
export function analyseStage(item: Item): Exclude<Stage, "details"> {
  const iso = item.isolation;
  const colour = item.analysis.colour.state;
  const print = item.analysis.print.state;
  if (iso.state === "pending") return "isolating";
  if (iso.review === "awaiting_isolation" || iso.current?.status !== "ok") return "select";
  if (iso.review === "needs_review" || iso.review === "manually_corrected") return "check";
  if (colour === "failed" || print === "failed") return "problem";
  if (iso.review === "reanalysis_required") return "remeasure";
  if (iso.review === "analysis_complete" && colour === "ok") return "done";
  return "measuring";
}

export function stage(item: Item): Stage {
  return needsDetails(item) ? "details" : analyseStage(item);
}

/** True while the API is still working on a piece (worth polling). */
export function busy(item: Item): boolean {
  const s = analyseStage(item);
  return s === "isolating" || s === "measuring";
}

/** A section of the print chosen as a rectangle (segmentation.interactive `area`). */
export function isPrintSection(corrections: unknown): boolean {
  const ops = (corrections as { ops?: Array<{ op?: string }> } | null)?.ops ?? [];
  return ops.some((o) => o.op === "area");
}

export function pieceName(p: { catalogue_number: number; name?: string | null }): string {
  const no = `No. ${String(p.catalogue_number).padStart(3, "0")}`;
  return p.name ? `${no} ${p.name}` : no;
}
