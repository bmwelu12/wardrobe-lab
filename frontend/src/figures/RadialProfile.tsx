import { scaleLinear } from "d3";
import { palette } from "../design/tokens";
import { useWidth } from "./useWidth";

const M = { top: 16, right: 16, bottom: 40, left: 44 };

/**
 * Radially averaged power spectrum of the analysed patch: log₁₀ power against spatial
 * frequency (cycles per pixel), with the high-frequency cutoff and the peak marked.
 */
export function RadialProfile({
  profile,
  side,
  cutoff,
  period,
  height = 200,
  title,
}: {
  profile: number[];
  side: number;
  cutoff: number;
  period: number | null;
  height?: number;
  title: string;
}) {
  const [ref, width] = useWidth<HTMLDivElement>(480);
  // Ring 0 is the mean (removed) and ring 1 is mostly the window; plot from ring 1.
  const pts = profile
    .map((p, i) => ({ f: i / side, y: Math.log10(Math.max(p, 1e-12)) }))
    .filter((_, i) => i >= 1);
  const ys = pts.map((p) => p.y);
  const lo = Math.min(...ys);
  const hi = Math.max(...ys);
  const x = scaleLinear()
    .domain([0, 0.5])
    .range([M.left, width - M.right]);
  const y = scaleLinear()
    .domain([lo, hi === lo ? lo + 1 : hi])
    .range([height - M.bottom, M.top])
    .nice();
  const d = pts.map((p, i) => `${i ? "L" : "M"}${x(p.f).toFixed(1)},${y(p.y).toFixed(1)}`).join("");
  const peakF = period ? 1 / period : null;
  return (
    <div ref={ref}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width={width}
        height={height}
        role="img"
        aria-label={title}
      >
        {x.ticks(5).map((t) => (
          <g key={t}>
            <line
              x1={x(t)}
              x2={x(t)}
              y1={M.top}
              y2={height - M.bottom}
              stroke={palette.bone}
              strokeWidth={0.5}
            />
            <text
              x={x(t)}
              y={height - M.bottom + 16}
              textAnchor="middle"
              fontFamily="IBM Plex Mono"
              fontSize={10}
              fill={palette.taupe}
            >
              {t}
            </text>
          </g>
        ))}
        {y.ticks(4).map((t) => (
          <text
            key={t}
            x={M.left - 6}
            y={y(t) + 3}
            textAnchor="end"
            fontFamily="IBM Plex Mono"
            fontSize={10}
            fill={palette.taupe}
          >
            {t}
          </text>
        ))}
        <rect
          x={x(cutoff)}
          y={M.top}
          width={x(0.5) - x(cutoff)}
          height={height - M.bottom - M.top}
          fill={palette.oxblood}
          fillOpacity={0.06}
        />
        <line
          x1={x(cutoff)}
          x2={x(cutoff)}
          y1={M.top}
          y2={height - M.bottom}
          stroke={palette.oxblood}
          strokeDasharray="4 3"
        />
        <path d={d} fill="none" stroke={palette.black} strokeWidth={1.25} />
        {peakF !== null && (
          <g>
            <circle
              cx={x(peakF)}
              cy={y(Math.log10(Math.max(profile[Math.round(peakF * side)] ?? 1e-12, 1e-12)))}
              r={4}
              fill={palette.oxblood}
            />
            <text
              x={x(peakF) + 8}
              y={M.top + 10}
              fontFamily="IBM Plex Mono"
              fontSize={10}
              fill={palette.oxblood}
            >
              PEAK · {period!.toFixed(1)} PX
            </text>
          </g>
        )}
        <line
          x1={M.left}
          x2={width - M.right}
          y1={height - M.bottom + 0.5}
          y2={height - M.bottom + 0.5}
          stroke={palette.black}
        />
        <text
          x={width - M.right}
          y={height - 4}
          textAnchor="end"
          fontFamily="IBM Plex Mono"
          fontSize={10}
          fill={palette.taupe}
        >
          cycles / px
        </text>
        <text x={4} y={M.top - 4} fontFamily="IBM Plex Mono" fontSize={10} fill={palette.taupe}>
          log₁₀ power
        </text>
      </svg>
    </div>
  );
}
