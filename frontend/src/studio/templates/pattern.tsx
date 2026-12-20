import { clamp01, easeOut } from "../motion";
import {
  box,
  Enter,
  fit,
  layoutText,
  TextNode,
  type Box,
  type Composed,
  type Ctx,
  type TextLayout,
} from "../compose";
import { sampleCrop } from "../compose";

/** Timeline as shares of the scene's duration. */
export const PATTERN_PHASES = {
  photo: [0.0, 0.1],
  edges: [0.12, 0.42],
  motifs: [0.4, 0.6],
  loupe: [0.5, 0.62],
  rows: 0.62,
  caption: 0.85,
} as const;

const span = (t: number, [a, b]: readonly [number, number], dur: number) =>
  easeOut((t - a * dur) / ((b - a) * dur));

const pct = (x: number) => `${(x * 100).toFixed(1)}%`;

/** The measurements the pattern scene draws, label → value. Also listed in the manifest. */
export function patternRows(ctx: Pick<Ctx, "scene">): [string, string][] {
  const p = ctx.scene.data.print;
  const t = ctx.scene.data.texture;
  if (!p || !t) return [];
  const rows: [string, string][] = [
    [
      "Motifs",
      `${p.motif_count.toLocaleString("en-GB")} · ${p.motif_density.toFixed(2)} per 10k px`,
    ],
    [
      "Median motif",
      p.motif_area_median == null
        ? "—"
        : `${Math.round(p.motif_area_median).toLocaleString("en-GB")} px`,
    ],
    ["Edge density", pct(p.edge_density)],
    ["RMS contrast", p.contrast_rms.toFixed(2)],
    ["L* entropy", `${t.entropy_bits.toFixed(2)} bits`],
  ];
  rows.push([
    "Period",
    t.period_px == null || (t.peak_prominence ?? 0) < 3
      ? "no clear repeat"
      : `${t.period_px.toFixed(1)} px`,
  ]);
  return rows;
}

export function patternAnalysis(ctx: Ctx): Composed {
  const c = ctx.content;
  const { ink, soft, accent, hair } = ctx.inks;
  const { mask, colour } = ctx.scene.data;
  const pr = ctx.scene.data.print;
  const tx = ctx.scene.data.texture;
  const T = ctx.dur;
  const P = PATTERN_PHASES;
  const boxes: Box[] = [];

  const headline = layoutText({
    label: "headline",
    text: ctx.text("headline"),
    x: c.x,
    y: c.y,
    width: c.width,
    family: "display",
    size: 84,
    minSize: 52,
    weight: 500,
    italic: true,
    lineHeight: 1.04,
    fill: ink,
    maxLines: 2,
  });
  boxes.push(box(headline));

  let y = c.y + c.height;
  const capProbe = layoutText({
    label: "caption",
    text: ctx.text("caption"),
    x: c.x,
    y: 0,
    width: c.width,
    family: "body",
    size: 36,
    minSize: 26,
    lineHeight: 1.3,
    fill: ink,
    maxLines: 3,
  });
  y -= capProbe.rect.height;
  const caption = { ...capProbe, rect: { ...capProbe.rect, y }, spec: { ...capProbe.spec, y } };
  if (caption.lines.length) boxes.push(box(caption));
  y -= 30;

  const rowsData = patternRows(ctx);
  const cols = 2;
  const size = ctx.format === "1:1" ? 21 : 24;
  const rowH = size * 2.9;
  const nRows = Math.ceil(rowsData.length / cols);
  const gridTop = y - nRows * rowH;
  const colW = c.width / cols;
  const cells: { label: TextLayout; value: TextLayout; rule: number; i: number }[] = rowsData.map(
    ([k, v], i) => {
      const cx = c.x + (i % cols) * colW;
      const cy = gridTop + Math.floor(i / cols) * rowH;
      const label = layoutText({
        label: `${k} label`,
        text: k,
        x: cx,
        y: cy + 8,
        width: colW - 24,
        family: "mono",
        size: size * 0.72,
        letterSpacing: 2,
        fill: soft,
        upper: true,
      });
      const value = layoutText({
        label: k,
        text: v,
        x: cx,
        y: cy + 8 + size * 1.05,
        width: colW - 24,
        family: "mono",
        size,
        weight: 500,
        fill: ink,
      });
      return { label, value, rule: cy, i };
    },
  );
  cells.forEach((cell) => boxes.push(box(cell.label), box(cell.value)));
  y = gridTop - 32;

  const top = headline.rect.y + headline.rect.height + 32;
  const area = { x: c.x, y: top, width: c.width, height: Math.max(0, y - top) };

  if (!mask || !pr || !tx) {
    return {
      node: (
        <g data-template="pattern">
          <TextNode layout={headline} />
          <text
            x={area.x + area.width / 2}
            y={area.y + area.height / 2}
            textAnchor="middle"
            fontFamily='"IBM Plex Mono", monospace'
            fontSize={22}
            fill={soft}
          >
            PRINT NOT MEASURED
          </text>
        </g>
      ),
      boxes,
    };
  }

  // Main figure (left) and the magnified analysed patch (right).
  const gap = 32;
  const mainArea = {
    x: area.x,
    y: area.y,
    width: area.width * 0.58 - gap / 2,
    height: area.height,
  };
  const loupeSide = Math.min(area.width - mainArea.width - gap, area.height * 0.8);
  const crop = sampleCrop(colour?.samples ?? [], mask.width, mask.height);
  const place = fit(crop, mainArea);
  boxes.push({
    label: "photograph",
    rect: { x: place.x, y: place.y, width: place.width, height: place.height },
  });
  const toFrame = (x: number, yy: number) =>
    [place.x + (x - crop.x) * place.scale, place.y + (yy - crop.y) * place.scale] as const;
  const id = `pat${ctx.scene.id}`;
  const view = `${crop.x} ${crop.y} ${crop.width} ${crop.height}`;

  const edgesP = span(ctx.t, P.edges, T);
  const motifsP = clamp01((ctx.t - P.motifs[0] * T) / ((P.motifs[1] - P.motifs[0]) * T));
  const loupeP = span(ctx.t, P.loupe, T);
  const motifs = pr.motifs;
  const strokeW = Math.max(1.2, 1.6 / place.scale);

  const patch = tx.patch;
  let loupe = null;
  if (patch && loupeSide > 80) {
    const lx = area.x + area.width - loupeSide;
    const ly = area.y + (area.height - loupeSide) / 2;
    const [px0, py0] = toFrame(patch.x, patch.y);
    const ps = patch.side * place.scale;
    boxes.push({ label: "loupe", rect: { x: lx, y: ly, width: loupeSide, height: loupeSide } });
    const magLabel = layoutText({
      label: "loupe label",
      text: `Analysed patch · ${patch.side} px · ×${(loupeSide / patch.side).toFixed(1)}`,
      x: lx,
      y: ly + loupeSide + 12,
      width: loupeSide,
      family: "mono",
      size: 16,
      letterSpacing: 1,
      fill: soft,
      upper: true,
    });
    boxes.push(box(magLabel));
    loupe = (
      <g opacity={loupeP} data-part="loupe">
        <line x1={px0 + ps} y1={py0} x2={lx} y2={ly} stroke={hair} strokeWidth={1} />
        <line
          x1={px0 + ps}
          y1={py0 + ps}
          x2={lx}
          y2={ly + loupeSide}
          stroke={hair}
          strokeWidth={1}
        />
        <svg
          x={lx}
          y={ly}
          width={loupeSide}
          height={loupeSide}
          viewBox={`${patch.x} ${patch.y} ${patch.side} ${patch.side}`}
        >
          <image href={ctx.href(mask.cutout)} width={mask.width} height={mask.height} />
          <rect width={mask.width} height={mask.height} fill={accent} mask={`url(#${id}-edges)`} />
        </svg>
        <rect
          x={lx}
          y={ly}
          width={loupeSide}
          height={loupeSide}
          fill="none"
          stroke={ink}
          strokeWidth={1.5}
        />
        <TextNode layout={magLabel} />
      </g>
    );
  }

  return {
    node: (
      <g data-template="pattern">
        <defs>
          <mask
            id={`${id}-edges`}
            maskUnits="userSpaceOnUse"
            x={0}
            y={0}
            width={mask.width}
            height={mask.height}
          >
            <image href={ctx.href(pr.edges)} width={mask.width} height={mask.height} />
          </mask>
          <clipPath id={`${id}-wipe`}>
            <rect x={crop.x} y={crop.y} width={crop.width} height={crop.height * edgesP} />
          </clipPath>
        </defs>
        <Enter ctx={ctx} start={0.05}>
          <TextNode layout={headline} />
        </Enter>
        <svg
          x={place.x}
          y={place.y}
          width={place.width}
          height={place.height}
          viewBox={view}
          preserveAspectRatio="xMidYMid meet"
        >
          <image
            href={ctx.href(mask.cutout)}
            width={mask.width}
            height={mask.height}
            opacity={span(ctx.t, P.photo, T) * (1 - 0.55 * edgesP)}
          />
          {edgesP > 0 && (
            <g clipPath={`url(#${id}-wipe)`} data-part="edges">
              <rect
                width={mask.width}
                height={mask.height}
                fill={accent}
                mask={`url(#${id}-edges)`}
              />
            </g>
          )}
          {motifsP > 0 && (
            <g data-part="motifs">
              {motifs.map(([x, yy, a], i) => {
                const appear = clamp01(motifsP * motifs.length - i * 0.5 + 1);
                if (appear <= 0) return null;
                return (
                  <circle
                    key={i}
                    cx={x}
                    cy={yy}
                    r={Math.sqrt(a! / Math.PI)}
                    fill="none"
                    stroke={ink}
                    strokeWidth={strokeW}
                    opacity={appear}
                  />
                );
              })}
            </g>
          )}
          {patch && (
            <rect
              x={patch.x}
              y={patch.y}
              width={patch.side}
              height={patch.side}
              fill="none"
              stroke={ink}
              strokeWidth={strokeW * 1.4}
              strokeDasharray={`${8 / place.scale} ${6 / place.scale}`}
              opacity={loupeP}
            />
          )}
        </svg>
        {loupe}
        {cells.map((cell) => (
          <g key={cell.i} opacity={easeOut((ctx.t - (P.rows + cell.i * 0.03) * T) / (0.08 * T))}>
            <line
              x1={cell.label.spec.x}
              x2={cell.label.spec.x + colW - 24}
              y1={cell.rule}
              y2={cell.rule}
              stroke={hair}
              strokeWidth={1}
            />
            <TextNode layout={cell.label} />
            <TextNode layout={cell.value} />
          </g>
        ))}
        <g opacity={easeOut((ctx.t - P.caption * T) / (0.1 * T))}>
          <TextNode layout={caption} />
        </g>
      </g>
    ),
    boxes,
  };
}
