import { markerSpec, type MarkerKind } from "./statements";

export function StatementMarker({ kind }: { kind: MarkerKind }) {
  const spec = markerSpec[kind];
  return (
    <span
      className={`label inline-flex items-baseline gap-1.5 whitespace-nowrap ${spec.className}`}
      title={spec.description}
      aria-label={`${spec.label}: ${spec.description}`}
      data-statement-kind={kind}
    >
      <span aria-hidden="true">{spec.glyph}</span>
      <span aria-hidden="true">{spec.label}</span>
    </span>
  );
}
