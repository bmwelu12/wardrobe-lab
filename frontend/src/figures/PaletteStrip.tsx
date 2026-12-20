import { format, scaleLinear } from "d3";
import { palette } from "../design/tokens";
import { useWidth } from "./useWidth";

export interface PaletteCluster {
  hex: string;
  /** Share of item pixels, 0–1. Shares must sum to 1. */
  share: number;
}

const pct = format(".1%");
const SHARE_TOLERANCE = 1e-3;

/** Layout of the strip: x offset and width of each cluster, in px. */
export function layoutStrip(clusters: PaletteCluster[], width: number) {
  const total = clusters.reduce((s, c) => s + c.share, 0);
  if (clusters.length === 0 || Math.abs(total - 1) > SHARE_TOLERANCE) {
    // Shares come from measurement; a strip that does not add up is a bug to show, not hide.
    throw new Error(`palette shares must sum to 1 (got ${total.toFixed(4)})`);
  }
  const x = scaleLinear().domain([0, 1]).range([0, width]);
  let cursor = 0;
  return clusters.map((c) => {
    const segment = { ...c, x: x(cursor), width: x(cursor + c.share) - x(cursor) };
    cursor += c.share;
    return segment;
  });
}

/** Text colour that stays readable on a swatch of the given luminance. */
function labelColour(hex: string): string {
  const n = parseInt(hex.slice(1), 16);
  const lum = (0.299 * ((n >> 16) & 255) + 0.587 * ((n >> 8) & 255) + 0.114 * (n & 255)) / 255;
  return lum > 0.55 ? palette.black : palette.ivory;
}

export function PaletteStrip({
  clusters,
  width: fixedWidth,
  height = 96,
  compact = false,
  title,
}: {
  clusters: PaletteCluster[];
  /** Fixed width in px; by default the strip fills its container. */
  width?: number;
  height?: number;
  /** A thin strip without labels, for specimen plates. */
  compact?: boolean;
  title: string;
}) {
  const [ref, measured] = useWidth<HTMLDivElement>(640);
  const width = fixedWidth ?? measured;
  const segments = layoutStrip(clusters, width);
  const labelGap = compact ? 0 : 34;
  return (
    <div ref={ref}>
      <svg
        viewBox={`0 0 ${width} ${height + labelGap}`}
        width={width}
        height={height + labelGap}
        role="img"
        aria-label={title}
        className="overflow-visible"
      >
        {segments.map((s) => (
          <g key={s.hex} data-testid="palette-segment" data-hex={s.hex}>
            <rect x={s.x} y={0} width={s.width} height={height} fill={s.hex} />
            {!compact && s.width > 44 && (
              <text
                x={s.x + 6}
                y={height - 8}
                fill={labelColour(s.hex)}
                fontFamily="IBM Plex Mono"
                fontSize={11}
              >
                {pct(s.share)}
              </text>
            )}
            {!compact && (
              <text
                x={s.x}
                y={height + 16}
                fill={palette.espresso}
                fontFamily="IBM Plex Mono"
                fontSize={10}
              >
                {s.width > 52 ? s.hex.toUpperCase() : ""}
              </text>
            )}
          </g>
        ))}
        {compact ? (
          // A hairline frame, so a swatch the colour of the page (ivory, white) stays visible.
          <rect
            x={0.25}
            y={0.25}
            width={width - 0.5}
            height={height - 0.5}
            fill="none"
            stroke={palette.taupe}
            strokeWidth={0.5}
          />
        ) : (
          <line x1={0} x2={width} y1={height + 0.5} y2={height + 0.5} stroke={palette.black} />
        )}
      </svg>
    </div>
  );
}
