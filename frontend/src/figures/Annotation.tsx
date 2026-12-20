import { palette } from "../design/tokens";

/** Leader line and mono label pointing at (x, y), for use inside an SVG figure. */
export function Annotation({
  x,
  y,
  dx,
  dy,
  label,
}: {
  x: number;
  y: number;
  dx: number;
  dy: number;
  label: string;
}) {
  const tx = x + dx;
  const ty = y + dy;
  return (
    <g>
      <circle cx={x} cy={y} r={2.5} fill={palette.black} />
      <polyline
        points={`${x},${y} ${tx},${ty} ${tx + (dx >= 0 ? 24 : -24)},${ty}`}
        fill="none"
        stroke={palette.black}
        strokeWidth={0.75}
      />
      <text
        x={tx + (dx >= 0 ? 28 : -28)}
        y={ty + 3.5}
        textAnchor={dx >= 0 ? "start" : "end"}
        fill={palette.black}
        fontFamily="IBM Plex Mono"
        fontSize={10}
      >
        {label.toUpperCase()}
      </text>
    </g>
  );
}
