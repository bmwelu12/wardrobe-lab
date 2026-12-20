import type { Schemas } from "../../api/client";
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

type OutfitData = Schemas["SceneOutfit"];

const MONO = '"IBM Plex Mono", monospace';
const MAX_LINES = 4;
const no = (n: number) => `No. ${String(n).padStart(3, "0")}`;

/** The rules shown in the scene, in order: passed preferences, then excused constraints. */
export function outfitLines(d: OutfitData): Array<{ text: string; value: string }> {
  const lines = d.trace
    .filter((t) => t.kind === "preference" && t.outcome === "passed")
    .map((t) => ({ text: t.description, value: `+${t.contribution.toFixed(2)}` }));
  for (const t of d.trace)
    if (t.outcome === "excused")
      lines.push({ text: `${t.rule}, excused by ${t.excused_by}`, value: "ok" });
  return lines;
}

/** What the outfit scene shows, label → value. Also listed in the export manifest. */
export function outfitRows(ctx: Pick<Ctx, "scene">): [string, string][] {
  const d = ctx.scene.data.outfit;
  if (!d) return [];
  const rows: [string, string][] = [
    ["Kind", d.override ? "your choice; rules: styling opinion" : "styling opinion"],
    ["Score", d.score.toFixed(2)],
    ["Pieces", d.pieces.map((p) => no(p.catalogue_number)).join(", ")],
    ["Rules", `v${d.rule_set.version}`],
  ];
  if (d.rank !== null) rows.splice(1, 0, ["Rank", String(d.rank)]);
  for (const l of outfitLines(d)) rows.push([l.text, l.value]);
  if (!d.valid) rows.push(["Breaks", d.rejected_by.join(", ")]);
  return rows;
}

export function outfitApplication(ctx: Ctx): Composed {
  const c = ctx.content;
  const { ink, soft, hair, accent } = ctx.inks;
  const d: OutfitData | null | undefined = ctx.scene.data.outfit;
  const boxes: Box[] = [];
  const kicker = layoutText({
    label: "kicker",
    text: d?.override ? "◇ Your choice · ◆ styling opinion" : "◆ Styling opinion",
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
  const top = headline.rect.y + headline.rect.height + 36;

  if (!d || d.pieces.length === 0) {
    return {
      node: (
        <g data-template="outfit">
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
            NO OUTFIT YET
          </text>
        </g>
      ),
      boxes,
    };
  }

  // Bottom-up: caption, the rules that fired with their scores, then the pieces.
  let y = c.y + c.height;
  const capProbe = layoutText({
    label: "caption",
    text: ctx.text("caption"),
    x: c.x,
    y: 0,
    width: c.width,
    family: "body",
    size: 32,
    minSize: 24,
    lineHeight: 1.3,
    fill: ink,
    maxLines: 3,
  });
  y -= capProbe.rect.height;
  const caption = { ...capProbe, rect: { ...capProbe.rect, y }, spec: { ...capProbe.spec, y } };
  if (caption.lines.length) boxes.push(box(caption));
  y -= 32;

  const size = ctx.format === "1:1" ? 24 : 28;
  const valueW = size * 3.6;
  const all = outfitLines(d);
  if (!d.valid)
    all.push({ text: `The rules would not recommend it: ${d.rejected_by.join(", ")}`, value: "" });
  const shown = all.slice(0, MAX_LINES);
  const rules: Array<{ rule: number; text: TextLayout; value: TextLayout }> = [];
  const probes = shown.map((l, i) =>
    layoutText({
      label: `rule ${i + 1}`,
      text: l.text,
      x: c.x,
      y: 0,
      width: c.width - valueW,
      family: "body",
      size,
      lineHeight: 1.25,
      fill: ink,
      italic: true,
      maxLines: 2,
    }),
  );
  const listH = probes.reduce((h, p) => h + p.rect.height + 22, 0);
  let ly = y - listH;
  shown.forEach((l, i) => {
    const p = probes[i]!;
    const text = { ...p, rect: { ...p.rect, y: ly + 10 }, spec: { ...p.spec, y: ly + 10 } };
    const value = layoutText({
      label: `rule ${i + 1} score`,
      text: l.value,
      x: c.x + c.width,
      y: ly + 10,
      width: valueW,
      family: "mono",
      size,
      weight: 500,
      fill: l.value.startsWith("+") ? accent : soft,
      anchor: "end",
    });
    rules.push({ rule: ly, text, value });
    boxes.push(box(text));
    if (l.value) boxes.push(box(value));
    ly += p.rect.height + 22;
  });
  y -= listH + 30;

  // The pieces side by side, each with its catalogue number and measured palette.
  const n = d.pieces.length;
  const gap = 24;
  const colWidth = (c.width - gap * (n - 1)) / n;
  const labelH = 26;
  const stripH = 14;
  const imgH = Math.max(0, y - top - labelH - stripH - 24);
  const plates = d.pieces.map((p, i) => {
    const x = c.x + i * (colWidth + gap);
    const place = fit(p.crop, { x, y: top, width: colWidth, height: imgH });
    const lab = layoutText({
      label: `catalogue number ${i + 1}`,
      text: no(p.catalogue_number),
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
    if (imgH > 40) boxes.push({ label: `photograph ${i + 1}`, rect: place });
    boxes.push(box(lab), { label: `palette strip ${i + 1}`, rect: strip });
    return { p, place, lab, strip, i };
  });

  return {
    node: (
      <g data-template="outfit">
        <Enter ctx={ctx} start={0.05}>
          <TextNode layout={kicker} />
          <TextNode layout={headline} />
        </Enter>
        {plates.map(({ p, place, lab, strip, i }) => (
          <Enter key={p.id} ctx={ctx} start={0.3 + i * 0.2} kind="fade" dur={0.8}>
            <g>
              {imgH > 40 && p.cutout && (
                <svg
                  x={place.x}
                  y={place.y}
                  width={place.width}
                  height={place.height}
                  viewBox={`${p.crop.x} ${p.crop.y} ${p.crop.width} ${p.crop.height}`}
                  preserveAspectRatio="xMidYMid meet"
                >
                  <image href={ctx.href(p.cutout)} width={p.width} height={p.height} />
                </svg>
              )}
              <TextNode layout={lab} />
              <g data-part="palette-strip">
                {p.hexes.map((h, k) => (
                  <rect
                    key={k}
                    x={strip.x + (k * strip.width) / p.hexes.length}
                    y={strip.y}
                    width={strip.width / p.hexes.length}
                    height={strip.height}
                    fill={h}
                  />
                ))}
                <rect {...strip} fill="none" stroke={hair} strokeWidth={1} />
              </g>
            </g>
          </Enter>
        ))}
        {rules.map((r, i) => (
          <Enter key={i} ctx={ctx} start={1.3 + i * 0.25} kind="fade">
            <g data-part="rule">
              <line
                x1={c.x}
                x2={c.x + c.width}
                y1={r.rule}
                y2={r.rule}
                stroke={hair}
                strokeWidth={1}
              />
              <TextNode layout={r.text} />
              <TextNode layout={r.value} />
            </g>
          </Enter>
        ))}
        <Enter ctx={ctx} start={2.4}>
          <TextNode layout={caption} />
        </Enter>
      </g>
    ),
    boxes,
  };
}
