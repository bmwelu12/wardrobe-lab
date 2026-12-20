import { Rule } from "./Rule";

export interface MastheadProps {
  experiment: string;
  /** Number of analysed specimens; omit until analysis exists. */
  n?: number;
  analysisVersion?: string;
  date?: string;
}

export function Masthead({ experiment, n, analysisVersion, date }: MastheadProps) {
  const parts = [
    `Experiment ${experiment}`,
    n === undefined ? "No specimens analysed" : `n = ${n} specimens`,
    analysisVersion ? `Analysis v${analysisVersion}` : "Analysis not yet run",
    date,
  ].filter(Boolean);
  return (
    <header className="pt-10">
      <p className="font-display text-h2 uppercase leading-none tracking-[0.04em] text-black md:text-h1">
        The Wardrobe Lab
      </p>
      <Rule weight="primary" className="mt-4" />
      <p className="label mt-2 text-espresso">{parts.join(" · ")}</p>
    </header>
  );
}
