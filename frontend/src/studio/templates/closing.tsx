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

export function closingCard(ctx: Ctx): Composed {
  const c = ctx.content;
  const { ink, soft, accent } = ctx.inks;
  const cx = c.x + c.width / 2;
  const headline = layoutText({
    label: "headline",
    text: ctx.text("headline"),
    x: cx,
    y: 0,
    width: c.width,
    family: "display",
    size: 104,
    minSize: 52,
    weight: 500,
    italic: true,
    lineHeight: 1.04,
    fill: ink,
    anchor: "middle",
    maxHeight: c.height * 0.6,
  });
  const signoff = layoutText({
    label: "signoff",
    text: ctx.text("signoff"),
    x: cx,
    y: 0,
    width: c.width,
    family: "mono",
    size: 24,
    weight: 500,
    letterSpacing: 4,
    fill: soft,
    anchor: "middle",
    upper: true,
  });
  const total = headline.rect.height + 80 + signoff.rect.height;
  const y0 = c.y + (c.height - total) / 2;
  const h = { ...headline, rect: { ...headline.rect, y: y0 }, spec: { ...headline.spec, y: y0 } };
  const ruleY = y0 + headline.rect.height + 40;
  const sy = ruleY + 40;
  const s = { ...signoff, rect: { ...signoff.rect, y: sy }, spec: { ...signoff.spec, y: sy } };
  return {
    node: (
      <g data-template="closing">
        <Enter ctx={ctx} start={0.15}>
          <TextNode layout={h} />
        </Enter>
        <HairRule
          ctx={ctx}
          x={cx - 60}
          y={ruleY}
          width={120}
          start={0.6}
          stroke={accent}
          strokeWidth={2}
        />
        <Label ctx={ctx} layout={s} start={0.85} />
      </g>
    ),
    boxes: [h, s].filter((l) => l.lines.length).map(box),
  };
}
