import { palette } from "../design/tokens";
import { flowLayout, type Flow, type FlowSwatch } from "./flowLayout";
import { useWidth } from "./useWidth";

/** Palette a above, palette b below, the Earth Mover's flow between them as ribbons. */
export function PaletteFlow({
  a,
  b,
  flows,
  labelA,
  labelB,
  height = 220,
  title,
}: {
  a: FlowSwatch[];
  b: FlowSwatch[];
  flows: Flow[];
  labelA: string;
  labelB: string;
  height?: number;
  title: string;
}) {
  const [ref, width] = useWidth<HTMLDivElement>(640);
  const strip = 28;
  const left = 72;
  const yA = strip + 4;
  const yB = height - strip - 4;
  const lay = flowLayout(a, b, flows, { x: left, width: width - left, yA, yB });
  return (
    <div ref={ref}>
      <svg viewBox={`0 0 ${width} ${height}`} width={width} height={height} role="img">
        <title>{title}</title>
        <text x={0} y={yA - 10} className="font-mono" fontSize={11} fill={palette.taupe}>
          {labelA}
        </text>
        <text x={0} y={yB + 20} className="font-mono" fontSize={11} fill={palette.taupe}>
          {labelB}
        </text>
        {lay.ribbons.map((r, i) => (
          <path key={i} d={r.path} fill={r.hex} fillOpacity={0.42} stroke="none">
            <title>{`${(r.mass * 100).toFixed(1)}% of ${labelA} → ${labelB}`}</title>
          </path>
        ))}
        {lay.a.map((s, i) => (
          <rect key={`a${i}`} x={s.x} y={4} width={s.width} height={strip} fill={s.hex} />
        ))}
        {lay.b.map((s, i) => (
          <rect key={`b${i}`} x={s.x} y={yB} width={s.width} height={strip} fill={s.hex} />
        ))}
      </svg>
    </div>
  );
}
