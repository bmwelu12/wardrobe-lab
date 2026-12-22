import { Rule } from "./Rule";

export interface MastheadProps {
  experiment: string;
  /** Specimens in the archive; omit while unknown. */
  specimens?: number;
  /** Specimens whose colour has been measured. */
  measured?: number;
  /** Where the experiment's findings stand (GET /experiments/{id}/status); omit while
   * unknown. */
  findings?: { state: FindingsState; version: string | null };
}

export type FindingsState =
  "not_computed" | "computing" | "complete" | "outdated" | "incomplete" | "failed";

const FINDINGS_TEXT: Record<FindingsState, string> = {
  not_computed: "Findings not yet computed",
  computing: "Findings computing",
  complete: "Findings v{v} · complete",
  incomplete: "Findings v{v} · incomplete",
  outdated: "Findings v{v} · outdated",
  failed: "Findings failed",
};

export function findingsText(f: MastheadProps["findings"]): string | null {
  if (!f) return null;
  return FINDINGS_TEXT[f.state].replace("{v}", f.version ?? "?");
}

/** The status line states only what is true now: counts come from the API. */
export function mastheadParts({ experiment, specimens, measured, findings }: MastheadProps) {
  return [
    `Experiment ${experiment}`,
    specimens === undefined
      ? null
      : specimens === 0
        ? "No specimens yet"
        : `n = ${specimens} specimen${specimens === 1 ? "" : "s"}`,
    specimens ? `${measured ?? 0} colour-measured` : null,
    findingsText(findings),
  ].filter((p): p is string => p !== null);
}

export function Masthead(props: MastheadProps) {
  return (
    <header className="pt-10">
      <p className="font-display text-h2 uppercase leading-none tracking-[0.04em] text-black md:text-h1">
        The Wardrobe Lab
      </p>
      <Rule weight="primary" className="mt-4" />
      <p className="label mt-2 text-espresso">{mastheadParts(props).join(" · ")}</p>
    </header>
  );
}
