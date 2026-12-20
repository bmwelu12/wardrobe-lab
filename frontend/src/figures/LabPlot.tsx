import { format, scaleLinear, scaleSqrt } from "d3";
import { palette } from "../design/tokens";
import { useWidth } from "./useWidth";

export interface LabCentre {
  hex: string;
  a: number;
  b: number;
  share: number;
}

export interface LabSample {
  a: number;
  b: number;
  hex: string;
}

const M = { top: 16, right: 16, bottom: 44, left: 48 };
const pct = format(".0%");

/** Symmetric a* and b* extent covering every point, rounded up to 10, at least 20. */
export function labExtent(points: Array<{ a: number; b: number }>): number {
  const m = Math.max(0, ...points.flatMap((p) => [Math.abs(p.a), Math.abs(p.b)]));
  return Math.max(20, Math.ceil((m + 4) / 10) * 10);
}

/** Cluster centres (area ∝ share) over sampled item pixels, in the CIELAB a*–b* plane. */
export function LabPlot({
  centres,
  samples,
  title,
  width: fixedWidth,
}: {
  centres: LabCentre[];
  samples: LabSample[];
  title: string;
  width?: number;
}) {
  const [ref, measured] = useWidth<HTMLDivElement>(420);
  const width = Math.min(fixedWidth ?? measured, 460);
  const height = width;
  const extent = labExtent([...centres, ...samples]);
  const x = scaleLinear()
    .domain([-extent, extent])
    .range([M.left, width - M.right]);
  const y = scaleLinear()
    .domain([-extent, extent])
    .range([height - M.bottom, M.top]);
  const r = scaleSqrt()
    .domain([0, 1])
    .range([0, Math.min(28, width / 14)]);
  const ticks = x.ticks(5);
  const mono = { fontFamily: "IBM Plex Mono", fontSize: 10 };
  return (
    <div ref={ref}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width={width}
        height={height}
        role="img"
        aria-label={title}
      >
        {ticks.map((t) => (
          <g key={t}>
            <line
              x1={x(t)}
              x2={x(t)}
              y1={M.top}
              y2={height - M.bottom}
              stroke={palette.bone}
              strokeWidth={t === 0 ? 1 : 0.5}
            />
            <line
              x1={M.left}
              x2={width - M.right}
              y1={y(t)}
              y2={y(t)}
              stroke={palette.bone}
              strokeWidth={t === 0 ? 1 : 0.5}
            />
            <text
              x={x(t)}
              y={height - M.bottom + 16}
              textAnchor="middle"
              fill={palette.taupe}
              {...mono}
            >
              {t}
            </text>
            <text x={M.left - 8} y={y(t) + 3} textAnchor="end" fill={palette.taupe} {...mono}>
              {t}
            </text>
          </g>
        ))}
        <rect
          x={M.left}
          y={M.top}
          width={width - M.left - M.right}
          height={height - M.top - M.bottom}
          fill="none"
          stroke={palette.black}
        />
        <text x={width - M.right} y={height - 6} textAnchor="end" fill={palette.espresso} {...mono}>
          a* (green − / red +)
        </text>
        <text
          transform={`translate(12,${M.top}) rotate(-90)`}
          textAnchor="end"
          fill={palette.espresso}
          {...mono}
        >
          b* (blue − / yellow +)
        </text>
        <g data-testid="lab-samples">
          {samples.map((s, i) => (
            <circle key={i} cx={x(s.a)} cy={y(s.b)} r={1.6} fill={s.hex} fillOpacity={0.7} />
          ))}
        </g>
        {[...centres]
          .sort((p, q) => q.share - p.share)
          .map((c) => (
            <g key={c.hex} data-testid="lab-centre" data-hex={c.hex}>
              <circle
                cx={x(c.a)}
                cy={y(c.b)}
                r={Math.max(3, r(c.share))}
                fill={c.hex}
                stroke={palette.black}
              />
              <text
                x={x(c.a) + Math.max(3, r(c.share)) + 4}
                y={y(c.b) + 3}
                fill={palette.black}
                {...mono}
              >
                {c.hex} · {pct(c.share)}
              </text>
            </g>
          ))}
      </svg>
    </div>
  );
}
