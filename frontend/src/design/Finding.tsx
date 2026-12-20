import type { ReactNode } from "react";
import { StatementMarker } from "./StatementMarker";
import type { MarkerKind } from "./statements";

export function Finding({
  kind,
  statement,
  value,
  unit,
  formula,
  n,
}: {
  kind: MarkerKind;
  statement: ReactNode;
  value: string;
  unit?: string;
  formula: string;
  n?: number;
}) {
  return (
    <article className="grid grid-cols-[9rem_1fr] gap-x-6 border-t border-bone py-5">
      <div className="pt-1">
        <StatementMarker kind={kind} />
      </div>
      <div className="flex flex-col gap-2">
        <p className="max-w-measure text-lead leading-snug text-black">{statement}</p>
        <p className="font-mono text-h3 leading-none text-black">
          {value}
          {unit && <span className="ml-2 text-lead text-taupe">{unit}</span>}
        </p>
        <p className="font-mono text-label text-taupe">
          {formula}
          {n !== undefined && ` · n = ${n}`}
        </p>
      </div>
    </article>
  );
}
