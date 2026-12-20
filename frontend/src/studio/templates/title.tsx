import {
  box,
  Enter,
  HairRule,
  Label,
  layoutText,
  TextNode,
  type Composed,
  type Ctx,
} from "../compose";

export function titleCard(ctx: Ctx): Composed {
  const c = ctx.content;
  const { ink, soft, accent } = ctx.inks;
  const top = c.y + c.height * (ctx.format === "9:16" ? 0.18 : 0.08);
  const kicker = layoutText({
    label: "kicker",
    text: ctx.text("kicker"),
    x: c.x,
    y: top,
    width: c.width,
    family: "mono",
    size: 26,
    weight: 500,
    letterSpacing: 4,
    fill: accent,
    upper: true,
  });
  const counts = ctx.scene.data.counts;
  const countLine = counts
    ? layoutText({
        label: "counts",
        text: `n = ${counts.specimens} specimen${counts.specimens === 1 ? "" : "s"} · ${counts.colour_measured} colour-measured`,
        x: c.x,
        y: 0,
        width: c.width,
        family: "mono",
        size: 22,
        letterSpacing: 1,
        fill: soft,
      })
    : null;
  const countsY = c.y + c.height - (countLine?.rect.height ?? 0);
  const titleY = kicker.rect.y + kicker.rect.height + 36;
  const available = countsY - 60 - titleY;
  const title = layoutText({
    label: "title",
    text: ctx.text("title"),
    x: c.x,
    y: titleY,
    width: c.width,
    family: "display",
    size: ctx.format === "1:1" ? 108 : 128,
    minSize: 56,
    weight: 500,
    italic: true,
    lineHeight: 1.02,
    fill: ink,
    maxHeight: available * 0.62,
  });
  const ruleY = title.rect.y + title.rect.height + 36;
  const subtitle = layoutText({
    label: "subtitle",
    text: ctx.text("subtitle"),
    x: c.x,
    y: ruleY + 36,
    width: Math.min(c.width, 820),
    family: "body",
    size: 40,
    minSize: 26,
    lineHeight: 1.3,
    fill: soft,
    maxHeight: Math.max(0, countsY - 40 - (ruleY + 36)),
  });
  const placedCounts = countLine
    ? {
        ...countLine,
        rect: { ...countLine.rect, y: countsY },
        spec: { ...countLine.spec, y: countsY },
      }
    : null;
  return {
    node: (
      <g data-template="title">
        <Label ctx={ctx} layout={kicker} start={0.1} />
        <Enter ctx={ctx} start={0.35}>
          <TextNode layout={title} />
        </Enter>
        <HairRule
          ctx={ctx}
          x={c.x}
          y={ruleY}
          width={140}
          start={0.7}
          stroke={accent}
          strokeWidth={2}
        />
        <Enter ctx={ctx} start={0.9}>
          <TextNode layout={subtitle} />
        </Enter>
        {placedCounts && <Label ctx={ctx} layout={placedCounts} start={1.2} />}
      </g>
    ),
    boxes: [kicker, title, subtitle, ...(placedCounts ? [placedCounts] : [])]
      .filter((l) => l.lines.length)
      .map(box),
  };
}
