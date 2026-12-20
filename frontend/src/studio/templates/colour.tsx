import { clamp01, easeOut, hash01 } from "../motion";
import {
  box,
  Enter,
  fit,
  layoutText,
  sampleCrop,
  TextNode,
  type Box,
  type Composed,
  type Ctx,
} from "../compose";
import { layoutRows, RowNode, Strip, stripSegments } from "./swatches";

/** Timeline as shares of the scene's duration, so longer scenes simply move slower. */
export const COLOUR_PHASES = {
  photo: [0.0, 0.12],
  dotsIn: [0.08, 0.2],
  driftStart: 0.22,
  driftSpread: 0.12,
  driftDur: 0.3,
  stripIn: [0.6, 0.72],
  dotsOut: [0.66, 0.74],
  rows: 0.72,
  caption: 0.82,
} as const;

const easeInOut = (x: number) => {
  const p = clamp01(x);
  return p < 0.5 ? 4 * p ** 3 : 1 - (-2 * p + 2) ** 3 / 2;
};

const span = (t: number, [a, b]: readonly [number, number], dur: number) =>
  easeOut((t - a * dur) / ((b - a) * dur));

export function colourExtraction(ctx: Ctx): Composed {
  const c = ctx.content;
  const { ink, soft } = ctx.inks;
  const { mask, colour } = ctx.scene.data;
  const T = ctx.dur;
  const P = COLOUR_PHASES;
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
  const captionProbe = layoutText({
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
  y -= captionProbe.rect.height;
  const caption = {
    ...captionProbe,
    rect: { ...captionProbe.rect, y },
    spec: { ...captionProbe.spec, y },
  };
  if (caption.lines.length) boxes.push(box(caption));
  y -= 32;
  const maxRows = ctx.format === "9:16" ? 6 : 3;
  const probe = colour ? layoutRows(ctx, colour.clusters, c.x, 0, c.width, maxRows) : null;
  const rows =
    colour && probe
      ? layoutRows(ctx, colour.clusters, c.x, y - probe.height, c.width, maxRows)
      : null;
  if (rows) {
    y -= rows.height + 24;
    boxes.push(...rows.boxes);
  }
  const strip = { x: c.x, y: y - 56, width: c.width, height: 56 };
  y -= 56 + 40;
  if (colour) boxes.push({ label: "palette strip", rect: strip });
  const top = headline.rect.y + headline.rect.height + 36;
  const imgArea = { x: c.x, y: top, width: c.width, height: Math.max(0, y - top) };

  if (!mask || !colour) {
    return {
      node: (
        <g data-template="colour">
          <TextNode layout={headline} />
          <text
            x={imgArea.x + imgArea.width / 2}
            y={imgArea.y + imgArea.height / 2}
            textAnchor="middle"
            fontFamily='"IBM Plex Mono", monospace'
            fontSize={22}
            fill={soft}
          >
            {mask ? "COLOUR NOT MEASURED" : "NOT ISOLATED"}
          </text>
        </g>
      ),
      boxes,
    };
  }

  const crop = sampleCrop(colour.samples, mask.width, mask.height);
  const place = fit(crop, imgArea);
  boxes.push({
    label: "photograph",
    rect: { x: place.x, y: place.y, width: place.width, height: place.height },
  });
  const toFrame = (x: number, yy: number) =>
    [place.x + (x - crop.x) * place.scale, place.y + (yy - crop.y) * place.scale] as const;
  const segs = stripSegments(colour.clusters, strip);

  const photoOpacity = span(ctx.t, P.photo, T);
  const dotsIn = span(ctx.t, P.dotsIn, T);
  const dotsOut = 1 - span(ctx.t, P.dotsOut, T);
  const stripIn = span(ctx.t, P.stripIn, T);
  const dotOpacity = Math.min(dotsIn, dotsOut);
  const r = Math.max(3, Math.min(7, place.width / 140));

  const dots =
    dotOpacity > 0.001
      ? colour.samples.map(([sx, sy, k], i) => {
          const seg = segs[k!];
          if (!seg) return null;
          const [x0, y0] = toFrame(sx!, sy!);
          const x1 = seg.x + r + hash01(i, 1) * Math.max(0, seg.width - 2 * r);
          const y1 = strip.y + r + hash01(i, 2) * (strip.height - 2 * r);
          const start = (P.driftStart + hash01(i, 3) * P.driftSpread) * T;
          const p = easeInOut((ctx.t - start) / (P.driftDur * T));
          return (
            <circle
              key={i}
              cx={x0 + (x1 - x0) * p}
              cy={y0 + (y1 - y0) * p}
              r={r}
              fill={seg.hex}
              stroke={ctx.inks.ground}
              strokeWidth={1}
            />
          );
        })
      : null;

  return {
    node: (
      <g data-template="colour">
        <Enter ctx={ctx} start={0.05}>
          <TextNode layout={headline} />
        </Enter>
        <g
          opacity={
            photoOpacity *
            (1 -
              0.6 * span(ctx.t, [P.driftStart, P.stripIn[0]], T) +
              0.6 * span(ctx.t, [P.rows, P.caption], T))
          }
        >
          <svg
            x={place.x}
            y={place.y}
            width={place.width}
            height={place.height}
            viewBox={`${crop.x} ${crop.y} ${crop.width} ${crop.height}`}
            preserveAspectRatio="xMidYMid meet"
          >
            <image
              href={ctx.href(mask.cutout)}
              x={0}
              y={0}
              width={mask.width}
              height={mask.height}
            />
          </svg>
        </g>
        <g opacity={stripIn}>
          <Strip ctx={ctx} clusters={colour.clusters} rect={strip} />
        </g>
        {dots && (
          <g opacity={dotOpacity} data-part="samples">
            {dots}
          </g>
        )}
        {rows?.rows.map((row, i) => (
          <g key={i} opacity={easeOut((ctx.t - (P.rows + i * 0.03) * T) / (0.08 * T))}>
            <RowNode ctx={ctx} row={row} />
          </g>
        ))}
        {rows?.more && (
          <g opacity={easeOut((ctx.t - (P.rows + 0.1) * T) / (0.08 * T))}>
            <TextNode layout={rows.more} />
          </g>
        )}
        <g opacity={easeOut((ctx.t - P.caption * T) / (0.1 * T))}>
          <TextNode layout={caption} />
        </g>
      </g>
    ),
    boxes,
  };
}
