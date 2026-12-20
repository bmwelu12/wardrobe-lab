import type { ReactNode } from "react";
import type { Scene } from "../api/client";
import type { Format, Ground, Rect } from "./formats";
import { entrance, type Entrance } from "./motion";
import { FAMILY, type Inks } from "./theme";
import { measure, wrap, type Font } from "./text";

/** Everything a template needs to draw one frame. Templates are pure functions of this. */
export interface Ctx {
  scene: Scene;
  format: Format;
  ground: Ground;
  width: number;
  height: number;
  safe: Rect;
  /** Area left for the template once the frame's masthead and provenance line are placed. */
  content: Rect;
  inks: Inks;
  /** Seconds since the scene started, 0 … dur. */
  t: number;
  dur: number;
  entrance: Entrance;
  overlay: boolean;
  /** Maps an API image URL to what the SVG should reference (a data URL when exporting). */
  href: (url: string) => string;
  text: (field: string) => string;
}

export interface Box {
  label: string;
  rect: Rect;
}

export interface Composed {
  node: ReactNode;
  boxes: Box[];
}

const familyName: Record<keyof typeof FAMILY, Font["family"]> = {
  display: "Cormorant Garamond",
  body: "Newsreader",
  mono: "IBM Plex Mono",
};

export interface TextSpec {
  label: string;
  text: string;
  x: number;
  y: number;
  width: number;
  family: keyof typeof FAMILY;
  size: number;
  weight?: number;
  italic?: boolean;
  letterSpacing?: number;
  lineHeight?: number;
  fill: string;
  anchor?: "start" | "middle" | "end";
  /** Shrink the size (down to minSize) until the block fits this height. */
  maxHeight?: number;
  minSize?: number;
  maxLines?: number;
  upper?: boolean;
}

export interface TextLayout {
  lines: string[];
  size: number;
  lineHeight: number;
  rect: Rect;
  spec: TextSpec;
}

export function layoutText(spec: TextSpec): TextLayout {
  const text = spec.upper ? spec.text.toUpperCase() : spec.text;
  let size = spec.size;
  const min = spec.minSize ?? spec.size;
  for (;;) {
    const font: Font = {
      family: familyName[spec.family],
      size,
      weight: spec.weight,
      italic: spec.italic,
      letterSpacing: spec.letterSpacing,
    };
    const lh = size * (spec.lineHeight ?? 1.15);
    let lines = text.trim() ? wrap(text, spec.width, font) : [];
    if (spec.maxLines && lines.length > spec.maxLines && size > min) {
      size = Math.max(min, size * 0.94);
      continue;
    }
    if (spec.maxLines && lines.length > spec.maxLines)
      lines = [...lines.slice(0, spec.maxLines - 1), `${lines.slice(spec.maxLines - 1).join(" ")}`];
    const height = lines.length * lh;
    if (spec.maxHeight && height > spec.maxHeight && size > min) {
      size = Math.max(min, size * 0.94);
      continue;
    }
    const widest = Math.max(0, ...lines.map((l) => measure(l, font)));
    const x =
      spec.anchor === "middle"
        ? spec.x - widest / 2
        : spec.anchor === "end"
          ? spec.x - widest
          : spec.x;
    return { lines, size, lineHeight: lh, rect: { x, y: spec.y, width: widest, height }, spec };
  }
}

/** Draws a laid-out block. `chars` (0–1) shows a share of characters, for type-on labels. */
export function TextNode({ layout, chars = 1 }: { layout: TextLayout; chars?: number }) {
  const { spec, lines, size, lineHeight } = layout;
  const total = lines.reduce((n, l) => n + l.length, 0);
  let budget = Math.round(total * chars);
  return (
    <text
      fontFamily={FAMILY[spec.family]}
      fontSize={size}
      fontWeight={spec.weight ?? 400}
      fontStyle={spec.italic ? "italic" : "normal"}
      letterSpacing={spec.letterSpacing ?? 0}
      fill={spec.fill}
      textAnchor={spec.anchor ?? "start"}
      data-label={spec.label}
    >
      {lines.map((line, i) => {
        const shown = line.slice(0, Math.max(0, budget));
        budget -= line.length;
        return (
          <tspan key={i} x={spec.x} y={spec.y + size * 0.8 + i * lineHeight}>
            {shown}
          </tspan>
        );
      })}
    </text>
  );
}

/** Wraps children in the scene's entrance, starting `start` seconds in. */
export function Enter({
  ctx,
  start,
  children,
  kind,
  dur = 0.6,
}: {
  ctx: Ctx;
  start: number;
  children: ReactNode;
  kind?: Entrance;
  dur?: number;
}) {
  const e = entrance(
    kind ?? (ctx.entrance === "type" || ctx.entrance === "draw" ? "fade" : ctx.entrance),
    ctx.t,
    start,
    dur,
  );
  if (e.opacity >= 1 && e.dy === 0) return <g>{children}</g>;
  return (
    <g opacity={e.opacity} transform={e.dy ? `translate(0 ${e.dy.toFixed(2)})` : undefined}>
      {children}
    </g>
  );
}

/** A mono label that types on when the scene's entrance is "type"; others fade/rise. */
export function Label({ ctx, layout, start }: { ctx: Ctx; layout: TextLayout; start: number }) {
  if (ctx.entrance === "type") {
    const e = entrance("type", ctx.t, start, 0.03 * Math.max(8, layout.lines.join("").length));
    return (
      <g opacity={e.opacity}>
        <TextNode layout={layout} chars={e.chars} />
      </g>
    );
  }
  return (
    <Enter ctx={ctx} start={start}>
      <TextNode layout={layout} />
    </Enter>
  );
}

/** A hairline that draws on when the entrance is "draw", otherwise follows the entrance. */
export function HairRule({
  ctx,
  x,
  y,
  width,
  start,
  stroke,
  strokeWidth = 1.5,
}: {
  ctx: Ctx;
  x: number;
  y: number;
  width: number;
  start: number;
  stroke: string;
  strokeWidth?: number;
}) {
  const e = entrance(ctx.entrance === "draw" ? "draw" : ctx.entrance, ctx.t, start, 0.7);
  return (
    <line
      x1={x}
      x2={x + width * e.draw}
      y1={y}
      y2={y}
      stroke={stroke}
      strokeWidth={strokeWidth}
      opacity={e.opacity}
    />
  );
}

export const box = (l: TextLayout): Box => ({ label: l.spec.label, rect: l.rect });

export const pct = (share: number) => `${(share * 100).toFixed(1)}%`;

/** Bounding box of the measured pixels (from the stored samples), with a margin. */
export function sampleCrop(
  samples: number[][],
  width: number,
  height: number,
  margin = 0.06,
): Rect {
  if (samples.length === 0) return { x: 0, y: 0, width, height };
  let x0 = Infinity,
    y0 = Infinity,
    x1 = -Infinity,
    y1 = -Infinity;
  for (const [x, y] of samples) {
    x0 = Math.min(x0, x!);
    y0 = Math.min(y0, y!);
    x1 = Math.max(x1, x!);
    y1 = Math.max(y1, y!);
  }
  const m = margin * Math.max(x1 - x0, y1 - y0);
  x0 = Math.max(0, x0 - m);
  y0 = Math.max(0, y0 - m);
  x1 = Math.min(width, x1 + m);
  y1 = Math.min(height, y1 + m);
  return { x: x0, y: y0, width: Math.max(1, x1 - x0), height: Math.max(1, y1 - y0) };
}

/** Fits `src` (aspect-preserving) centred inside `dst`; returns the placement and scale. */
export function fit(src: { width: number; height: number }, dst: Rect) {
  const s = Math.min(dst.width / src.width, dst.height / src.height);
  const w = src.width * s;
  const h = src.height * s;
  return {
    x: dst.x + (dst.width - w) / 2,
    y: dst.y + (dst.height - h) / 2,
    width: w,
    height: h,
    scale: s,
  };
}
