import { scaleLinear } from "d3";
import { palette } from "../design/tokens";
import { useWidth } from "./useWidth";

export interface StripPoint {
  id: string;
  label: string;
  value: number;
}

const MARGIN = { top: 28, right: 24, bottom: 36, left: 24 };

export function StripPlot({
  points,
  domain,
  unit,
  highlightId,
  width: fixedWidth,
  height = 120,
  title,
}: {
  points: StripPoint[];
  domain: [number, number];
  unit: string;
  highlightId?: string;
  /** Fixed width in px; by default the plot fills its container. */
  width?: number;
  height?: number;
  title: string;
}) {
  const [ref, measured] = useWidth<HTMLDivElement>(640);
  const width = fixedWidth ?? measured;
  const x = scaleLinear()
    .domain(domain)
    .range([MARGIN.left, width - MARGIN.right]);
  const baseline = height - MARGIN.bottom;
  const ticks = x.ticks(5);
  const fmt = x.tickFormat(5);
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
          <g key={t} transform={`translate(${x(t)},0)`}>
            <line y1={MARGIN.top - 8} y2={baseline} stroke={palette.bone} strokeWidth={0.5} />
            <text
              y={baseline + 18}
              textAnchor="middle"
              fill={palette.taupe}
              fontFamily="IBM Plex Mono"
              fontSize={10}
            >
              {fmt(t)}
            </text>
          </g>
        ))}
        <line
          x1={MARGIN.left}
          x2={width - MARGIN.right}
          y1={baseline + 0.5}
          y2={baseline + 0.5}
          stroke={palette.black}
        />
        <text
          x={width - MARGIN.right}
          y={height - 4}
          textAnchor="end"
          fill={palette.taupe}
          fontFamily="IBM Plex Mono"
          fontSize={10}
        >
          {unit}
        </text>
        {points.map((p) => {
          const isHighlight = p.id === highlightId;
          return (
            <g key={p.id} data-testid="strip-point" data-x={x(p.value)}>
              <circle
                cx={x(p.value)}
                cy={baseline - 22}
                r={isHighlight ? 6 : 4.5}
                fill={isHighlight ? palette.oxblood : palette.espresso}
                fillOpacity={isHighlight ? 1 : 0.75}
              >
                <title>{`${p.label}: ${p.value}`}</title>
              </circle>
              {isHighlight && (
                <text
                  x={x(p.value)}
                  y={MARGIN.top - 12}
                  textAnchor="middle"
                  fill={palette.oxblood}
                  fontFamily="IBM Plex Mono"
                  fontSize={10}
                >
                  {p.label.toUpperCase()}
                </text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}
