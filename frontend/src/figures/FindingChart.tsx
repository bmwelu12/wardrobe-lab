import { extent, max, min, scaleLinear } from "d3";
import type { FindingChart as Chart } from "../api/client";
import { palette } from "../design/tokens";
import { useWidth } from "./useWidth";

const MONO = "IBM Plex Mono";
const fmt = (v: number) =>
  Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(2);

/**
 * One chart for one finding, drawn from the rows the experiment stored: shares as a
 * stacked bar, palettes as proportional swatches, rankings as bars, a threshold curve,
 * or values against acquisition date. Nothing is computed here but positions.
 */
export function FindingChart({
  chart,
  title,
  width: fixedWidth,
}: {
  chart: Chart;
  title: string;
  width?: number;
}) {
  const [ref, measured] = useWidth<HTMLDivElement>(640);
  const width = fixedWidth ?? measured;
  if (chart.type === "none" || chart.rows.length === 0) return null;
  return (
    <div ref={ref} data-testid={`chart-${chart.type}`}>
      {chart.type === "share" && <Share chart={chart} width={width} title={title} />}
      {chart.type === "swatches" && <Swatches chart={chart} width={width} title={title} />}
      {chart.type === "bars" && <Bars chart={chart} width={width} title={title} />}
      {chart.type === "curve" && <Curve chart={chart} width={width} title={title} />}
      {chart.type === "scatter" && <Scatter chart={chart} width={width} title={title} />}
    </div>
  );
}

interface Props {
  chart: Chart;
  width: number;
  title: string;
}

function Svg({
  width,
  height,
  title,
  children,
}: {
  width: number;
  height: number;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      width={width}
      height={height}
      role="img"
      aria-label={title}
    >
      {children}
    </svg>
  );
}

function Label({
  x,
  y,
  anchor = "start",
  fill = palette.taupe,
  children,
}: {
  x: number;
  y: number;
  anchor?: "start" | "middle" | "end";
  fill?: string;
  children: React.ReactNode;
}) {
  return (
    <text x={x} y={y} textAnchor={anchor} fill={fill} fontFamily={MONO} fontSize={10}>
      {children}
    </text>
  );
}

/** Display colours for share rows that are counts rather than measured colours: the
 * theme's, chosen here in the interface, never sent by the analysis. */
const SHARE_FILLS = [palette.oxblood, palette.espresso, palette.bone];
const shareFill = (i: number) => SHARE_FILLS[i % SHARE_FILLS.length]!;

/** Proportions of a whole, as one bar split into parts. */
function Share({ chart, width, title }: Props) {
  const total = chart.rows.reduce((s, r) => s + r.value, 0) || 1;
  const x = scaleLinear().domain([0, total]).range([0, width]);
  let at = 0;
  return (
    <Svg width={width} height={64} title={title}>
      {chart.rows.map((r, i) => {
        const x0 = x(at);
        at += r.value;
        const w = x(at) - x0;
        return (
          <g key={r.label}>
            <rect x={x0} y={0} width={w} height={28} fill={r.hex ?? shareFill(i)} />
            {w > 60 && (
              <Label x={x0} y={46} fill={palette.espresso}>
                {r.label} · {r.value}
              </Label>
            )}
          </g>
        );
      })}
    </Svg>
  );
}

/** Colours side by side, each as wide as its share. */
function Swatches({ chart, width, title }: Props) {
  const total = chart.rows.reduce((s, r) => s + r.value, 0) || 1;
  const x = scaleLinear().domain([0, total]).range([0, width]);
  let at = 0;
  const labelled = chart.rows.length <= 12;
  return (
    <Svg width={width} height={labelled ? 92 : 48} title={title}>
      {chart.rows.map((r, i) => {
        const x0 = x(at);
        at += r.value;
        const w = x(at) - x0;
        return (
          <g key={`${r.label}-${i}`}>
            <rect
              x={x0}
              y={0}
              width={Math.max(w - 1, 0.5)}
              height={44}
              fill={r.hex ?? palette.bone}
            />
            {labelled && w > 44 && (
              <>
                <Label x={x0} y={60} fill={palette.black}>
                  {r.label}
                </Label>
                <Label x={x0} y={74}>
                  {r.item_id ? (r.hex ?? "") : `${(r.value * 100).toFixed(1)}%`}
                </Label>
              </>
            )}
          </g>
        );
      })}
    </Svg>
  );
}

/** A ranking: one bar per row, largest first, with an optional reference line. */
function Bars({ chart, width, title }: Props) {
  const row = 20;
  const left = 76;
  const right = 56;
  const values = chart.rows.map((r) => r.value);
  const lo = Math.min(0, min(values) ?? 0, chart.reference ?? 0);
  const hi = Math.max(0, max(values) ?? 0, chart.reference ?? 0) || 1;
  const x = scaleLinear()
    .domain([lo, hi])
    .range([left, width - right]);
  const height = chart.rows.length * row + 24;
  return (
    <Svg width={width} height={height} title={title}>
      {chart.reference !== null && chart.reference !== undefined && (
        <g>
          <line
            x1={x(chart.reference)}
            x2={x(chart.reference)}
            y1={0}
            y2={height - 18}
            stroke={palette.oxblood}
            strokeDasharray="2 3"
          />
          <Label x={x(chart.reference)} y={height - 4} anchor="middle" fill={palette.oxblood}>
            {fmt(chart.reference)}
          </Label>
        </g>
      )}
      {chart.rows.map((r, i) => {
        const y = i * row;
        const x0 = x(Math.min(0, r.value));
        const x1 = x(Math.max(0, r.value));
        return (
          <g key={`${r.label}-${i}`}>
            <Label x={0} y={y + 13} fill={palette.black}>
              {r.label}
            </Label>
            <rect
              x={x0}
              y={y + 4}
              width={Math.max(x1 - x0, 1)}
              height={row - 8}
              fill={r.highlight ? palette.oxblood : (r.hex ?? palette.espresso)}
              stroke={r.hex ? palette.black : "none"}
              strokeWidth={r.hex ? 0.5 : 0}
            />
            <Label x={x1 + 6} y={y + 13} fill={palette.espresso}>
              {fmt(r.value)}
            </Label>
          </g>
        );
      })}
    </Svg>
  );
}

const PLOT = { top: 12, right: 16, bottom: 30, left: 44 };

function Axes({
  x,
  y,
  width,
  height,
  xFormat,
  yFormat,
}: {
  x: ReturnType<typeof scaleLinear<number, number>>;
  y: ReturnType<typeof scaleLinear<number, number>>;
  width: number;
  height: number;
  xFormat: (v: number) => string;
  yFormat: (v: number) => string;
}) {
  const base = height - PLOT.bottom;
  return (
    <g>
      {y.ticks(4).map((t) => (
        <g key={`y${t}`}>
          <line
            x1={PLOT.left}
            x2={width - PLOT.right}
            y1={y(t)}
            y2={y(t)}
            stroke={palette.bone}
            strokeWidth={0.5}
          />
          <Label x={PLOT.left - 6} y={y(t) + 3} anchor="end">
            {yFormat(t)}
          </Label>
        </g>
      ))}
      {x.ticks(6).map((t) => (
        <Label key={`x${t}`} x={x(t)} y={base + 16} anchor="middle">
          {xFormat(t)}
        </Label>
      ))}
      <line
        x1={PLOT.left}
        x2={width - PLOT.right}
        y1={base}
        y2={base}
        stroke={palette.black}
        strokeWidth={0.5}
      />
    </g>
  );
}

/** Share of pieces with a neighbour at or above each threshold. */
function Curve({ chart, width, title }: Props) {
  const height = 200;
  const xs = chart.rows.map((r) => r.x ?? 0);
  const [x0, x1] = extent(xs) as [number, number];
  const x = scaleLinear()
    .domain([x0, x1])
    .range([PLOT.left, width - PLOT.right]);
  const y = scaleLinear()
    .domain([0, 1])
    .range([height - PLOT.bottom, PLOT.top]);
  const d = chart.rows.map((r, i) => `${i ? "L" : "M"}${x(r.x ?? 0)},${y(r.value)}`).join("");
  const ref = chart.reference;
  return (
    <Svg width={width} height={height} title={title}>
      <Axes
        x={x}
        y={y}
        width={width}
        height={height}
        xFormat={(v) => v.toFixed(2)}
        yFormat={(v) => `${Math.round(v * 100)}%`}
      />
      <path d={d} fill="none" stroke={palette.black} strokeWidth={1.25} />
      {ref !== null && ref !== undefined && (
        <g>
          {ref <= x1 ? (
            <line
              x1={x(ref)}
              x2={x(ref)}
              y1={PLOT.top}
              y2={height - PLOT.bottom}
              stroke={palette.oxblood}
              strokeDasharray="2 3"
            />
          ) : null}
          <Label
            x={ref <= x1 ? x(ref) - 4 : width - PLOT.right}
            y={PLOT.top + 10}
            anchor="end"
            fill={palette.oxblood}
          >
            threshold {ref.toFixed(3)}
            {ref > x1 ? " (off the scale)" : ""}
          </Label>
        </g>
      )}
    </Svg>
  );
}

/** Values against acquisition date (decimal years). */
function Scatter({ chart, width, title }: Props) {
  const height = 220;
  const xs = chart.rows.map((r) => r.x ?? 0);
  const ys = chart.rows.map((r) => r.value);
  const [x0, x1] = extent(xs) as [number, number];
  const [y0, y1] = extent(ys) as [number, number];
  const padX = (x1 - x0) * 0.05 || 0.5;
  const padY = (y1 - y0) * 0.1 || 0.5;
  const x = scaleLinear()
    .domain([x0 - padX, x1 + padX])
    .range([PLOT.left, width - PLOT.right]);
  const y = scaleLinear()
    .domain([
      Math.min(y0 - padY, chart.reference ?? y0),
      Math.max(y1 + padY, chart.reference ?? y1),
    ])
    .range([height - PLOT.bottom, PLOT.top]);
  return (
    <Svg width={width} height={height} title={title}>
      <Axes
        x={x}
        y={y}
        width={width}
        height={height}
        xFormat={(v) => String(Math.floor(v))}
        yFormat={(v) => v.toFixed(1)}
      />
      {chart.reference !== null && chart.reference !== undefined && (
        <line
          x1={PLOT.left}
          x2={width - PLOT.right}
          y1={y(chart.reference)}
          y2={y(chart.reference)}
          stroke={palette.taupe}
          strokeDasharray="2 3"
        />
      )}
      {chart.rows.map((r) => (
        <g key={r.label}>
          <circle cx={x(r.x ?? 0)} cy={y(r.value)} r={4} fill={palette.black} />
          <Label x={x(r.x ?? 0) + 6} y={y(r.value) - 6} fill={palette.espresso}>
            {r.label.replace("No. ", "")}
          </Label>
        </g>
      ))}
    </Svg>
  );
}
