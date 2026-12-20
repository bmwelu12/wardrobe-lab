import type { Schemas } from "../../api/client";
import { flowLayout } from "../../figures/flowLayout";
import {
  box,
  Enter,
  fit,
  layoutText,
  TextNode,
  type Box,
  type Composed,
  type Ctx,
} from "../compose";
import type { Rect } from "../formats";

type CompareData = Schemas["SceneCompare"];
type CompareItem = Schemas["CompareItem"];

const no = (n: number) => `No. ${String(n).padStart(3, "0")}`;
const ordinal = (n: number) => {
  const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" }[n % 10] ?? "th");
  return `${n}${s}`;
};

/** The measurements the comparison scene draws, label → value. Also listed in the manifest. */
export function compareRows(ctx: Pick<Ctx, "scene">): [string, string][] {
  const d = ctx.scene.data.compare;
  if (!d) return [];
  const label = (i: number) => no(d.items[i]?.catalogue_number ?? 0);
  if (d.items.length === 2) {
    const p = d.pairs[0];
    if (!p) return [];
    return [
      ["Similarity", p.similarity.toFixed(2)],
      ["Palette distance", `${p.palette_distance.toFixed(1)} ΔE00`],
      ["Texture distance", p.texture_distance.toFixed(2)],
      ["Shared colours", String(p.shared.length)],
      ["Rank", `${ordinal(p.rank)} of ${d.n - 1}`],
      ["Near-duplicate", p.near_duplicate ? "yes" : "no"],
    ];
  }
  return d.pairs.map((p) => [`${label(p.a)} · ${label(p.b)}`, p.similarity.toFixed(2)]);
}

function Swatches({ item, rect, hair }: { item: CompareItem; rect: Rect; hair: string }) {
  const total = item.palette.reduce((s, c) => s + c.share, 0) || 1;
  let x = rect.x;
  return (
    <g data-part="palette-strip">
      {item.palette.map((c, i) => {
        const w = (c.share / total) * rect.width;
        const r = (
          <rect key={i} x={x} y={rect.y} width={w} height={rect.height} fill={c.hex ?? "#000"} />
        );
        x += w;
        return r;
      })}
      <rect {...rect} fill="none" stroke={hair} strokeWidth={1} />
    </g>
  );
}

export function garmentComparison(ctx: Ctx): Composed {
  const c = ctx.content;
  const { ink, soft, hair, accent } = ctx.inks;
  const d: CompareData | null | undefined = ctx.scene.data.compare;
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

  // Bottom-up: caption, measurement grid, (flow), then the photographs take what is left.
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

  const rows = compareRows(ctx);
  const cols = 2;
  const size = ctx.format === "1:1" ? 21 : 24;
  const rowH = size * 2.9;
  const gridTop = y - Math.ceil(rows.length / cols) * rowH;
  const colW = c.width / cols;
  const cells = rows.map(([k, v], i) => {
    const cx = c.x + (i % cols) * colW;
    const cy = gridTop + Math.floor(i / cols) * rowH;
    return {
      rule: cy,
      x: cx,
      label: layoutText({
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
      }),
      value: layoutText({
        label: k,
        text: v,
        x: cx,
        y: cy + 8 + size * 1.05,
        width: colW - 24,
        family: "mono",
        size,
        weight: 500,
        fill: ink,
      }),
    };
  });
  cells.forEach((cell) => boxes.push(box(cell.label), box(cell.value)));
  y = gridTop - 32;

  const top = headline.rect.y + headline.rect.height + 32;
  if (!d || d.items.length < 2) {
    return {
      node: (
        <g data-template="compare">
          <TextNode layout={headline} />
          <text
            x={c.x + c.width / 2}
            y={(top + y) / 2}
            textAnchor="middle"
            fontFamily='"IBM Plex Mono", monospace'
            fontSize={22}
            fill={soft}
          >
            SIMILARITY NOT MEASURED
          </text>
        </g>
      ),
      boxes,
    };
  }

  // Palette flow between the first two (two-specimen scenes only).
  const pair = d.pairs[0];
  let flow = null;
  if (d.items.length === 2 && pair) {
    const flowH = ctx.format === "9:16" ? 200 : ctx.format === "4:5" ? 150 : 120;
    const strip = 22;
    const left = 120;
    const fTop = y - flowH;
    const [A, B] = d.items as [CompareItem, CompareItem];
    const lay = flowLayout(A.palette, B.palette, pair.flows, {
      x: c.x + left,
      width: c.width - left,
      yA: fTop + strip,
      yB: fTop + flowH - strip,
    });
    const tag = (text: string, ty: number, l: string) =>
      layoutText({
        label: l,
        text,
        x: c.x,
        y: ty,
        width: left - 16,
        family: "mono",
        size: 18,
        letterSpacing: 1,
        fill: soft,
      });
    const tagA = tag(no(A.catalogue_number), fTop, "flow label a");
    const tagB = tag(no(B.catalogue_number), fTop + flowH - strip, "flow label b");
    boxes.push(
      {
        label: "palette flow",
        rect: { x: c.x + left, y: fTop, width: c.width - left, height: flowH },
      },
      box(tagA),
      box(tagB),
    );
    flow = (
      <Enter ctx={ctx} start={1.2} kind="fade" dur={0.8}>
        <g data-part="flow">
          {lay.ribbons.map((r, i) => (
            <path key={i} d={r.path} fill={r.hex} fillOpacity={0.45} />
          ))}
          {lay.a.map((s, i) => (
            <rect key={`a${i}`} x={s.x} y={fTop} width={s.width} height={strip} fill={s.hex} />
          ))}
          {lay.b.map((s, i) => (
            <rect
              key={`b${i}`}
              x={s.x}
              y={fTop + flowH - strip}
              width={s.width}
              height={strip}
              fill={s.hex}
            />
          ))}
          <TextNode layout={tagA} />
          <TextNode layout={tagB} />
        </g>
      </Enter>
    );
    y = fTop - 36;
  }

  // Photographs side by side, each with its number and palette strip.
  const n = d.items.length;
  const gap = 28;
  const colWidth = (c.width - gap * (n - 1)) / n;
  const labelH = 26;
  const stripH = 14;
  const imgH = Math.max(0, y - top - labelH - stripH - 24);
  const plates = d.items.map((it, i) => {
    const x = c.x + i * (colWidth + gap);
    const area = { x, y: top, width: colWidth, height: imgH };
    const place = fit(it.crop, area);
    const lab = layoutText({
      label: `catalogue number ${i + 1}`,
      text: no(it.catalogue_number),
      x,
      y: top + imgH + 14,
      width: colWidth,
      family: "mono",
      size: 20,
      weight: 500,
      letterSpacing: 2,
      fill: accent,
      upper: true,
    });
    const strip = { x, y: top + imgH + 14 + labelH, width: colWidth, height: stripH };
    if (imgH > 40)
      boxes.push({
        label: `photograph ${i + 1}`,
        rect: { x: place.x, y: place.y, width: place.width, height: place.height },
      });
    boxes.push(box(lab), { label: `palette strip ${i + 1}`, rect: strip });
    return { it, place, lab, strip, i };
  });

  return {
    node: (
      <g data-template="compare">
        <Enter ctx={ctx} start={0.05}>
          <TextNode layout={headline} />
        </Enter>
        {plates.map(({ it, place, lab, strip, i }) => (
          <Enter key={it.id} ctx={ctx} start={0.3 + i * 0.25} kind="fade" dur={0.8}>
            <g>
              {imgH > 40 && (
                <svg
                  x={place.x}
                  y={place.y}
                  width={place.width}
                  height={place.height}
                  viewBox={`${it.crop.x} ${it.crop.y} ${it.crop.width} ${it.crop.height}`}
                  preserveAspectRatio="xMidYMid meet"
                >
                  <image href={ctx.href(it.cutout)} width={it.width} height={it.height} />
                </svg>
              )}
              <TextNode layout={lab} />
              <Swatches item={it} rect={strip} hair={hair} />
            </g>
          </Enter>
        ))}
        {flow}
        {cells.map((cell, i) => (
          <Enter key={i} ctx={ctx} start={1.6 + i * 0.08} kind="fade">
            <g>
              <line
                x1={cell.x}
                x2={cell.x + colW - 24}
                y1={cell.rule}
                y2={cell.rule}
                stroke={hair}
                strokeWidth={1}
              />
              <TextNode layout={cell.label} />
              <TextNode layout={cell.value} />
            </g>
          </Enter>
        ))}
        <Enter ctx={ctx} start={2.2}>
          <TextNode layout={caption} />
        </Enter>
      </g>
    ),
    boxes,
  };
}
