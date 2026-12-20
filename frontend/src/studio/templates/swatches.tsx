import type { Schemas } from "../../api/client";
import type { Rect } from "../formats";
import { layoutText, pct, TextNode, type Box, type Ctx, type TextLayout } from "../compose";

type Cluster = Schemas["SceneCluster"];

/** Segments of the palette strip: each cluster's exact share of the measured pixels. */
export function stripSegments(clusters: Cluster[], strip: Rect) {
  let x = strip.x;
  return clusters.map((c) => {
    const w = strip.width * c.share;
    const seg = { x, width: w, hex: c.hex };
    x += w;
    return seg;
  });
}

export function Strip({ ctx, clusters, rect }: { ctx: Ctx; clusters: Cluster[]; rect: Rect }) {
  return (
    <g data-part="palette-strip">
      {stripSegments(clusters, rect).map((s, i) => (
        <rect key={i} x={s.x} y={rect.y} width={s.width} height={rect.height} fill={s.hex} />
      ))}
      <rect
        x={rect.x}
        y={rect.y}
        width={rect.width}
        height={rect.height}
        fill="none"
        stroke={ctx.inks.hair}
        strokeWidth={1}
      />
    </g>
  );
}

export interface Rows {
  rows: { swatch: Rect; hex: string; texts: TextLayout[] }[];
  more: TextLayout | null;
  height: number;
  boxes: Box[];
}

/** One line per colour: swatch, HEX, share, nearest name. At most `max` lines. */
export function layoutRows(
  ctx: Ctx,
  clusters: Cluster[],
  x: number,
  y: number,
  width: number,
  max: number,
  size = 24,
): Rows {
  const lh = size * 1.75;
  const shown = clusters.slice(0, max);
  const rows = shown.map((c, i) => {
    const ry = y + i * lh;
    const sw = {
      x,
      y: ry + (lh - size * 1.1) / 2 - size * 0.2,
      width: size * 1.1,
      height: size * 1.1,
    };
    const common = { y: ry, family: "mono" as const, size, fill: ctx.inks.ink, width: width / 3 };
    return {
      swatch: sw,
      hex: c.hex,
      texts: [
        layoutText({ ...common, label: `hex ${i + 1}`, text: c.hex, x: x + size * 1.8 }),
        layoutText({
          ...common,
          label: `share ${i + 1}`,
          text: pct(c.share),
          x: x + size * 1.8 + size * 6.2,
        }),
        layoutText({
          ...common,
          label: `name ${i + 1}`,
          text: `≈ ${c.name}`,
          x: x + size * 1.8 + size * 11.2,
          fill: ctx.inks.soft,
          width: width - size * 13,
        }),
      ],
    };
  });
  const rest = clusters.length - shown.length;
  const more =
    rest > 0
      ? layoutText({
          label: "more colours",
          text: `+ ${rest} more colour${rest === 1 ? "" : "s"}, ${pct(clusters.slice(max).reduce((s, c) => s + c.share, 0))} together (in the strip)`,
          x,
          y: y + shown.length * lh,
          width,
          family: "mono",
          size: size * 0.8,
          fill: ctx.inks.soft,
        })
      : null;
  const height = shown.length * lh + (more ? more.rect.height + 8 : 0);
  return {
    rows,
    more,
    height,
    boxes: [
      ...rows.flatMap((r) => [
        { label: "swatch", rect: r.swatch },
        ...r.texts.map((t) => ({ label: t.spec.label, rect: t.rect })),
      ]),
      ...(more ? [{ label: more.spec.label, rect: more.rect }] : []),
    ],
  };
}

export function RowNode({ ctx, row }: { ctx: Ctx; row: Rows["rows"][number] }) {
  return (
    <g>
      <rect {...row.swatch} fill={row.hex} stroke={ctx.inks.hair} strokeWidth={1} />
      {row.texts.map((t, i) => (
        <TextNode key={i} layout={t} />
      ))}
    </g>
  );
}
