import { box, Enter, layoutText, TextNode, type Composed, type Ctx } from "../compose";

/**
 * Your footage: your clip or photo fills the frame (drawn under the SVG: a <video> in the
 * preview, the clip itself in the MP4), with your own words as an optional caption. Nothing
 * here is measured. Without footage the scene is a placeholder and cannot be exported.
 */
export function yourFootage(ctx: Ctx): Composed {
  const c = ctx.content;
  const { ink, soft } = ctx.inks;
  const media = ctx.scene.data.media;
  if (!media) {
    const label = layoutText({
      label: "placeholder",
      text: "Your footage here",
      x: c.x + c.width / 2,
      y: c.y + c.height / 2 - 16,
      width: c.width,
      family: "mono",
      size: 28,
      weight: 500,
      letterSpacing: 4,
      fill: soft,
      anchor: "middle",
      upper: true,
    });
    return {
      node: (
        <g data-template="footage" data-placeholder="true">
          <rect
            x={c.x}
            y={c.y}
            width={c.width}
            height={c.height}
            fill="none"
            stroke={soft}
            strokeWidth={2}
            strokeDasharray="12 10"
          />
          <TextNode layout={label} />
        </g>
      ),
      boxes: [box(label)],
    };
  }
  const caption = layoutText({
    label: "caption",
    text: ctx.text("caption"),
    x: c.x,
    y: 0,
    width: c.width,
    family: "display",
    size: 76,
    minSize: 44,
    weight: 500,
    italic: true,
    lineHeight: 1.06,
    fill: ink,
    maxHeight: c.height * 0.4,
  });
  const y = c.y + c.height - caption.rect.height;
  const placed = { ...caption, rect: { ...caption.rect, y }, spec: { ...caption.spec, y } };
  return {
    node: (
      <g data-template="footage">
        <Enter ctx={ctx} start={0.2}>
          <TextNode layout={placed} />
        </Enter>
      </g>
    ),
    boxes: caption.lines.length ? [box(placed)] : [],
  };
}
