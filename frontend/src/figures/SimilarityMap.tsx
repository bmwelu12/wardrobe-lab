import { extent, scaleLinear } from "d3";
import { palette } from "../design/tokens";
import { useWidth } from "./useWidth";

export interface MapPoint {
  id: number;
  label: string;
  x: number;
  y: number;
  hex: string;
}

const M = { top: 20, right: 24, bottom: 40, left: 48 };

/** Principal-coordinates map: near points are similar; flagged pairs joined in oxblood. */
export function SimilarityMap({
  points,
  links,
  explained,
  highlightId,
  onSelect,
  height = 420,
  title,
}: {
  points: MapPoint[];
  links: Array<[number, number]>;
  explained: number[];
  highlightId?: number;
  onSelect?: (id: number) => void;
  height?: number;
  title: string;
}) {
  const [ref, width] = useWidth<HTMLDivElement>(640);
  const pad = (d: [number, number]): [number, number] => {
    const span = d[1] - d[0] || 1;
    return [d[0] - span * 0.08, d[1] + span * 0.08];
  };
  const xs = extent(points, (p) => p.x) as [number, number];
  const ys = extent(points, (p) => p.y) as [number, number];
  const x = scaleLinear()
    .domain(pad(xs))
    .range([M.left, width - M.right]);
  const y = scaleLinear()
    .domain(pad(ys))
    .range([height - M.bottom, M.top]);
  const byId = new Map(points.map((p) => [p.id, p]));
  // Labels: nudge any that would overlap one already placed (points can coincide).
  const labelY = new Map<number, number>();
  const placed: Array<[number, number]> = [];
  for (const p of [...points].sort((a, b) => y(a.y) - y(b.y))) {
    let ly = y(p.y) + 4;
    const px = x(p.x);
    while (placed.some(([qx, qy]) => Math.abs(qx - px) < 44 && Math.abs(qy - ly) < 12)) ly += 12;
    placed.push([px, ly]);
    labelY.set(p.id, ly - y(p.y));
  }
  const pct = (v: number | undefined) => `${((v ?? 0) * 100).toFixed(0)}%`;
  return (
    <div ref={ref}>
      <svg viewBox={`0 0 ${width} ${height}`} width={width} height={height} role="img">
        <title>{title}</title>
        <line
          x1={M.left}
          x2={width - M.right}
          y1={height - M.bottom}
          y2={height - M.bottom}
          stroke={palette.black}
        />
        <line x1={M.left} x2={M.left} y1={M.top} y2={height - M.bottom} stroke={palette.black} />
        <text
          x={width - M.right}
          y={height - 10}
          textAnchor="end"
          className="font-mono"
          fontSize={11}
          fill={palette.taupe}
        >
          axis 1 · {pct(explained[0])} of the variation
        </text>
        <text
          transform={`translate(14,${M.top}) rotate(-90)`}
          textAnchor="end"
          className="font-mono"
          fontSize={11}
          fill={palette.taupe}
        >
          axis 2 · {pct(explained[1])}
        </text>
        {links.map(([a, b]) => {
          const p = byId.get(a);
          const q = byId.get(b);
          if (!p || !q) return null;
          return (
            <line
              key={`${a}-${b}`}
              x1={x(p.x)}
              y1={y(p.y)}
              x2={x(q.x)}
              y2={y(q.y)}
              stroke={palette.oxblood}
              strokeWidth={1.5}
            />
          );
        })}
        {points.map((p) => {
          const hl = p.id === highlightId;
          return (
            <g
              key={p.id}
              transform={`translate(${x(p.x)},${y(p.y)})`}
              style={{ cursor: onSelect ? "pointer" : "default" }}
              onClick={onSelect ? () => onSelect(p.id) : undefined}
            >
              <circle
                r={hl ? 9 : 7}
                fill={p.hex}
                stroke={hl ? palette.oxblood : palette.black}
                strokeWidth={hl ? 2.5 : 0.75}
              />
              <text
                x={11}
                y={labelY.get(p.id) ?? 4}
                className="font-mono"
                fontSize={10}
                fill={palette.espresso}
              >
                {p.label}
              </text>
              <title>{p.label}</title>
            </g>
          );
        })}
      </svg>
    </div>
  );
}
