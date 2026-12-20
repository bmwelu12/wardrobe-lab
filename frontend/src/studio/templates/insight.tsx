import type { Schemas } from "../../api/client";
import { box, Enter, layoutText, TextNode, type Box, type Composed, type Ctx } from "../compose";
import type { Rect } from "../formats";

type Insight = Schemas["SceneInsight"];
type Chart = Schemas["FindingChart"];

const MONO = '"IBM Plex Mono", monospace';
const MAX_BARS = 8;

const fmt = (v: number) =>
  Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(2);

/** What the insight scene shows, label → value. Also listed in the export manifest. */
export function insightRows(ctx: Pick<Ctx, "scene">): [string, string][] {
  const d = ctx.scene.data.insight;
  if (!d || d.finding.status !== "ok") return [];
  const f = d.finding;
  const rows: [string, string][] = [
    [f.title, `${f.display} ${f.unit}`.trim()],
    ["n", String(f.n)],
  ];
  if (d.axis?.percentile !== null && d.axis?.percentile !== undefined)
    rows.push(["Percentile against chance", String(Math.round(d.axis.percentile))]);
  for (const s of f.stats) rows.push([s.label, s.value]);
  return rows;
}

/** The chart rows drawn in the scene (bars are capped; the rest are listed as "+ n more"). */
export function chartShown(chart: Chart) {
  const rows = chart.type === "bars" ? chart.rows.slice(0, MAX_BARS) : chart.rows;
  return { rows, more: chart.rows.length - rows.length };
}

function ChartNode({ ctx, chart, rect }: { ctx: Ctx; chart: Chart; rect: Rect }) {
  const { ink, soft, hair, accent } = ctx.inks;
  const size = ctx.format === "1:1" ? 18 : 22;
  const { rows, more } = chartShown(chart);
  if (chart.type === "share" || chart.type === "swatches") {
    const total = rows.reduce((s, r) => s + r.value, 0) || 1;
    const barH = Math.min(360, Math.max(rect.height - size * 3.5, 40));
    let x = rect.x;
    return (
      <g data-part="chart-strip">
        {rows.map((r, i) => {
          const w = (r.value / total) * rect.width;
          const x0 = x;
          x += w;
          return (
            <g key={i}>
              <rect x={x0} y={rect.y} width={w} height={barH} fill={r.hex ?? hair} />
              {w > size * 4.5 && (
                <text
                  x={x0}
                  y={rect.y + barH + size * 1.4}
                  fontFamily={MONO}
                  fontSize={size}
                  fill={ink}
                >
                  {r.label.length > 12 ? r.label.slice(0, 11) + "…" : r.label}
                </text>
              )}
              {w > size * 4.5 && chart.type === "swatches" && !r.item_id && (
                <text
                  x={x0}
                  y={rect.y + barH + size * 2.7}
                  fontFamily={MONO}
                  fontSize={size}
                  fill={soft}
                >
                  {(r.value * 100).toFixed(1)}%
                </text>
              )}
              {w > size * 4.5 && chart.type === "share" && (
                <text
                  x={x0}
                  y={rect.y + barH + size * 2.7}
                  fontFamily={MONO}
                  fontSize={size}
                  fill={soft}
                >
                  {r.value}
                </text>
              )}
            </g>
          );
        })}
        <rect x={rect.x} y={rect.y} width={rect.width} height={barH} fill="none" stroke={hair} />
      </g>
    );
  }
  if (chart.type === "bars") {
    const rowH = Math.min(size * 2.2, rect.height / Math.max(rows.length + (more ? 1 : 0), 1));
    const left = size * 5.5;
    const right = size * 4;
    const vals = rows.map((r) => r.value);
    const lo = Math.min(0, ...vals, chart.reference ?? 0);
    const hi = Math.max(0, ...vals, chart.reference ?? 0) || 1;
    const sx = (v: number) => rect.x + left + ((v - lo) / (hi - lo)) * (rect.width - left - right);
    return (
      <g data-part="chart-bars">
        {chart.reference !== null && chart.reference !== undefined && (
          <line
            x1={sx(chart.reference)}
            x2={sx(chart.reference)}
            y1={rect.y}
            y2={rect.y + rows.length * rowH}
            stroke={accent}
            strokeDasharray="4 6"
            strokeWidth={2}
          />
        )}
        {rows.map((r, i) => {
          const y = rect.y + i * rowH;
          const x0 = sx(Math.min(0, r.value));
          const x1 = sx(Math.max(0, r.value));
          return (
            <g key={i}>
              <text x={rect.x} y={y + rowH * 0.62} fontFamily={MONO} fontSize={size} fill={ink}>
                {r.label}
              </text>
              <rect
                x={x0}
                y={y + rowH * 0.18}
                width={Math.max(x1 - x0, 2)}
                height={rowH * 0.6}
                fill={r.highlight ? accent : (r.hex ?? ink)}
              />
              <text
                x={x1 + size * 0.4}
                y={y + rowH * 0.62}
                fontFamily={MONO}
                fontSize={size}
                fill={soft}
              >
                {fmt(r.value)}
              </text>
            </g>
          );
        })}
        {more > 0 && (
          <text
            x={rect.x}
            y={rect.y + rows.length * rowH + rowH * 0.62}
            fontFamily={MONO}
            fontSize={size}
            fill={soft}
          >
            + {more} more
          </text>
        )}
      </g>
    );
  }
  // curve and scatter: x against value
  const xs = rows.map((r) => r.x ?? 0);
  const ys = rows.map((r) => r.value);
  const [x0, x1] = [Math.min(...xs), Math.max(...xs)];
  let [y0, y1] = chart.type === "curve" ? [0, 1] : [Math.min(...ys), Math.max(...ys)];
  if (chart.type === "scatter") {
    const pad = (y1 - y0) * 0.12 || 0.5;
    y0 -= pad;
    y1 += pad;
  }
  const bottom = size * 1.8;
  const left = size * 3.2;
  const sx = (v: number) =>
    rect.x + left + ((v - x0) / (x1 - x0 || 1)) * (rect.width - left - size);
  const sy = (v: number) =>
    rect.y + rect.height - bottom - ((v - y0) / (y1 - y0 || 1)) * (rect.height - bottom);
  const yTicks = chart.type === "curve" ? [0, 0.5, 1] : [y0, (y0 + y1) / 2, y1];
  const xTicks = [x0, (x0 + x1) / 2, x1];
  return (
    <g data-part={`chart-${chart.type}`}>
      {yTicks.map((t) => (
        <g key={`y${t}`}>
          <line
            x1={rect.x + left}
            x2={rect.x + rect.width}
            y1={sy(t)}
            y2={sy(t)}
            stroke={hair}
            strokeWidth={0.75}
          />
          <text
            x={rect.x + left - size * 0.4}
            y={sy(t) + size * 0.35}
            textAnchor="end"
            fontFamily={MONO}
            fontSize={size * 0.85}
            fill={soft}
          >
            {chart.type === "curve" ? `${Math.round(t * 100)}%` : t.toFixed(1)}
          </text>
        </g>
      ))}
      {xTicks.map((t) => (
        <text
          key={`x${t}`}
          x={sx(t)}
          y={rect.y + rect.height - size * 0.3}
          textAnchor="middle"
          fontFamily={MONO}
          fontSize={size * 0.85}
          fill={soft}
        >
          {chart.type === "curve" ? t.toFixed(2) : String(Math.floor(t))}
        </text>
      ))}
      {chart.type === "curve" ? (
        <path
          d={rows.map((r, i) => `${i ? "L" : "M"}${sx(r.x ?? 0)},${sy(r.value)}`).join("")}
          fill="none"
          stroke={ink}
          strokeWidth={3}
        />
      ) : (
        rows.map((r, i) => (
          <circle key={i} cx={sx(r.x ?? 0)} cy={sy(r.value)} r={size * 0.4} fill={ink} />
        ))
      )}
      {chart.type === "curve" &&
        chart.reference !== null &&
        chart.reference !== undefined &&
        chart.reference <= x1 && (
          <line
            x1={sx(chart.reference)}
            x2={sx(chart.reference)}
            y1={rect.y}
            y2={rect.y + rect.height - bottom}
            stroke={accent}
            strokeDasharray="4 6"
            strokeWidth={2}
          />
        )}
    </g>
  );
}

export function collectionInsight(ctx: Ctx): Composed {
  const c = ctx.content;
  const { ink, soft, accent } = ctx.inks;
  const d: Insight | null | undefined = ctx.scene.data.insight;
  const f = d?.finding;
  const boxes: Box[] = [];
  const kicker = layoutText({
    label: "kicker",
    text: d
      ? `Finding ${String(f?.number ?? 0).padStart(2, "0")} · Experiment ${d.experiment.number}`
      : "Finding",
    x: c.x,
    y: c.y,
    width: c.width,
    family: "mono",
    size: 22,
    letterSpacing: 3,
    weight: 500,
    fill: accent,
    upper: true,
  });
  const headline = layoutText({
    label: "headline",
    text: ctx.text("headline"),
    x: c.x,
    y: c.y + kicker.rect.height + 18,
    width: c.width,
    family: "display",
    size: 88,
    minSize: 52,
    weight: 500,
    italic: true,
    lineHeight: 1.04,
    fill: ink,
    maxLines: 2,
  });
  boxes.push(box(kicker), box(headline));
  let y = headline.rect.y + headline.rect.height + 36;

  if (!d || !f || f.status !== "ok") {
    return {
      node: (
        <g data-template="insight">
          <TextNode layout={kicker} />
          <TextNode layout={headline} />
          <text
            x={c.x + c.width / 2}
            y={c.y + c.height / 2}
            textAnchor="middle"
            fontFamily={MONO}
            fontSize={22}
            fill={soft}
          >
            NOT AVAILABLE YET
          </text>
        </g>
      ),
      boxes,
    };
  }

  const big = ctx.format === "1:1" ? 120 : 150;
  const value = layoutText({
    label: "value",
    text: f.display,
    x: c.x,
    y,
    width: c.width,
    family: "mono",
    size: big,
    minSize: 64,
    weight: 500,
    fill: ink,
    maxLines: 1,
  });
  y += value.rect.height + 4;
  const unitText =
    d.axis?.percentile !== null && d.axis?.percentile !== undefined
      ? `${f.unit} · percentile ${Math.round(d.axis.percentile)} against chance`
      : f.unit;
  const unit = layoutText({
    label: "unit",
    text: unitText,
    x: c.x,
    y,
    width: c.width,
    family: "mono",
    size: 24,
    letterSpacing: 1,
    fill: soft,
    maxLines: 2,
  });
  y += unit.rect.height + 40;
  boxes.push(box(value), box(unit));

  // Bottom-up: formula, caption; the chart takes what is left between.
  let bottom = c.y + c.height;
  const formulaProbe = layoutText({
    label: "formula",
    text: `${f.formula} · n = ${f.n}`,
    x: c.x,
    y: 0,
    width: c.width,
    family: "mono",
    size: 18,
    lineHeight: 1.4,
    fill: soft,
    maxLines: 4,
  });
  bottom -= formulaProbe.rect.height;
  const formula = {
    ...formulaProbe,
    rect: { ...formulaProbe.rect, y: bottom },
    spec: { ...formulaProbe.spec, y: bottom },
  };
  bottom -= 24;
  const capProbe = layoutText({
    label: "caption",
    text: ctx.text("caption"),
    x: c.x,
    y: 0,
    width: c.width,
    family: "body",
    size: 34,
    minSize: 26,
    lineHeight: 1.3,
    fill: ink,
    maxLines: 4,
  });
  bottom -= capProbe.rect.height;
  const caption = {
    ...capProbe,
    rect: { ...capProbe.rect, y: bottom },
    spec: { ...capProbe.spec, y: bottom },
  };
  bottom -= 40;
  if (caption.lines.length) boxes.push(box(caption));
  boxes.push(box(formula));

  const chartRect = { x: c.x, y, width: c.width, height: Math.max(0, bottom - y) };
  const showChart = f.chart.type !== "none" && f.chart.rows.length > 0 && chartRect.height > 120;
  if (showChart) boxes.push({ label: "chart", rect: chartRect });

  return {
    node: (
      <g data-template="insight">
        <Enter ctx={ctx} start={0.05}>
          <TextNode layout={kicker} />
          <TextNode layout={headline} />
        </Enter>
        <Enter ctx={ctx} start={0.4} kind="rise">
          <g>
            <TextNode layout={value} />
            <TextNode layout={unit} />
          </g>
        </Enter>
        {showChart && (
          <Enter ctx={ctx} start={0.9} kind="fade" dur={0.8}>
            <ChartNode ctx={ctx} chart={f.chart} rect={chartRect} />
          </Enter>
        )}
        <Enter ctx={ctx} start={1.5}>
          <g>
            <TextNode layout={caption} />
            <TextNode layout={formula} />
          </g>
        </Enter>
      </g>
    ),
    boxes,
  };
}
