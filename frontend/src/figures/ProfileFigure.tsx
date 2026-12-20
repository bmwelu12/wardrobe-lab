import { scaleLinear } from "d3";
import type { ProfileAxis } from "../api/client";
import { palette } from "../design/tokens";
import { useWidth } from "./useWidth";

const MONO = "IBM Plex Mono";
const ROW = 56;
const LEFT = 168;
const RIGHT = 72;

/**
 * The Obsession Profile: one percentile scale per axis, side by side and never combined.
 * The band from 5 to 95 is where 90 % of each null reference's draws fall by
 * construction; 50 is what chance gives. Axes without enough data say so.
 */
export function ProfileFigure({
  axes,
  width: fixedWidth,
  title = "Obsession Profile",
  ground = palette.ivory,
}: {
  axes: ProfileAxis[];
  width?: number;
  title?: string;
  ground?: string;
}) {
  const [ref, measured] = useWidth<HTMLDivElement>(640);
  const width = fixedWidth ?? measured;
  const x = scaleLinear()
    .domain([0, 100])
    .range([LEFT, width - RIGHT]);
  const height = axes.length * ROW + 34;
  return (
    <div ref={ref}>
      <svg
        viewBox={`0 0 ${width} ${height}`}
        width={width}
        height={height}
        role="img"
        aria-label={title}
      >
        <rect
          x={x(5)}
          y={0}
          width={x(95) - x(5)}
          height={axes.length * ROW}
          fill={palette["ivory-deep"]}
        />
        <line
          x1={x(50)}
          x2={x(50)}
          y1={0}
          y2={axes.length * ROW}
          stroke={palette.taupe}
          strokeDasharray="2 3"
        />
        {axes.map((a, i) => {
          const y = i * ROW + ROW / 2;
          const ok = a.status === "ok" && a.percentile !== null;
          return (
            <g key={a.key} data-testid={`axis-${a.key}`}>
              <text
                x={0}
                y={y - 4}
                fill={palette.black}
                fontFamily="Cormorant Garamond"
                fontStyle="italic"
                fontSize={17}
              >
                {a.label}
              </text>
              <text x={0} y={y + 12} fill={palette.taupe} fontFamily={MONO} fontSize={10}>
                {a.observed_display}
              </text>
              <line x1={x(0)} x2={x(100)} y1={y} y2={y} stroke={palette.black} strokeWidth={0.75} />
              {[0, 100].map((t) => (
                <line
                  key={t}
                  x1={x(t)}
                  x2={x(t)}
                  y1={y - 4}
                  y2={y + 4}
                  stroke={palette.black}
                  strokeWidth={0.75}
                />
              ))}
              {ok ? (
                <>
                  <circle
                    cx={x(a.percentile!)}
                    cy={y}
                    r={7}
                    fill={palette.oxblood}
                    stroke={ground}
                    strokeWidth={2}
                  />
                  <text
                    x={width - RIGHT + 12}
                    y={y + 4}
                    fill={palette.black}
                    fontFamily={MONO}
                    fontSize={13}
                  >
                    {Math.round(a.percentile!)}
                  </text>
                </>
              ) : (
                <text
                  x={x(50)}
                  y={y - 8}
                  textAnchor="middle"
                  fill={palette.taupe}
                  fontFamily={MONO}
                  fontSize={10}
                >
                  not enough data
                </text>
              )}
            </g>
          );
        })}
        {[0, 50, 100].map((t) => (
          <text
            key={t}
            x={x(t)}
            y={axes.length * ROW + 16}
            textAnchor="middle"
            fill={palette.taupe}
            fontFamily={MONO}
            fontSize={10}
          >
            {t === 50 ? "50 · chance" : t}
          </text>
        ))}
        <text
          x={width - RIGHT + 12}
          y={axes.length * ROW + 16}
          fill={palette.taupe}
          fontFamily={MONO}
          fontSize={10}
        >
          pct.
        </text>
      </svg>
    </div>
  );
}
