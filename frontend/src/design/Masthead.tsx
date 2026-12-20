import { Rule } from "./Rule";

export interface MastheadProps {
  experiment: string;
  /** Specimens in the archive; omit while unknown. */
  specimens?: number;
  /** Specimens whose colour has been measured. */
  measured?: number;
  /** Version of the experiment's findings; omit until they have been computed. */
  findingsVersion?: string;
}

/** The status line states only what is true now: counts come from the API. */
export function mastheadParts({ experiment, specimens, measured, findingsVersion }: MastheadProps) {
  return [
    `Experiment ${experiment}`,
    specimens === undefined
      ? null
      : specimens === 0
        ? "No specimens yet"
        : `n = ${specimens} specimen${specimens === 1 ? "" : "s"}`,
    specimens ? `${measured ?? 0} colour-measured` : null,
    findingsVersion ? `Findings v${findingsVersion}` : "Findings not yet computed",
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
