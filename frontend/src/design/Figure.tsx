import { useId, useState, type ReactNode } from "react";
import { StatementMarker } from "./StatementMarker";
import type { MarkerKind } from "./statements";

export interface FigureProps {
  number: number;
  title: string;
  caption: ReactNode;
  /** Method note: analyzer, parameters, version. Required for measured figures. */
  method: string;
  kind: MarkerKind;
  children: ReactNode;
  /** Text alternative for the chart (DESIGN.md, "every chart has a data table"). */
  data: ReactNode;
}

export function Figure({ number, title, caption, method, kind, children, data }: FigureProps) {
  const [showData, setShowData] = useState(false);
  const titleId = useId();
  const dataId = useId();
  return (
    <figure aria-labelledby={titleId} className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between gap-4 border-b border-bone pb-2">
        <p id={titleId} className="flex items-baseline gap-3">
          <span className="label text-black">Fig. {number}</span>
          <span className="font-display text-lead italic text-black">{title}</span>
        </p>
        <StatementMarker kind={kind} />
      </div>
      <div>{showData ? <div id={dataId}>{data}</div> : children}</div>
      <figcaption className="flex flex-col gap-1">
        <span className="max-w-measure text-caption text-espresso">{caption}</span>
        <span className="font-mono text-label text-taupe">{method}</span>
      </figcaption>
      <button
        type="button"
        className="label self-start text-oxblood underline underline-offset-4 hover:text-oxblood-deep"
        aria-expanded={showData}
        aria-controls={dataId}
        onClick={() => setShowData((s) => !s)}
      >
        {showData ? "View figure" : "View data"}
      </button>
    </figure>
  );
}
