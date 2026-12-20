import type { Scene } from "../api/client";
import { inside, safeRect, FORMATS, type Format, type Ground, type SafeZone } from "./formats";
import { type Box, type Composed, type Ctx } from "./compose";
import type { Entrance } from "./motion";
import { inks } from "./theme";
import { fillTokens } from "./tokens";
import { colourExtraction } from "./templates/colour";
import { closingCard } from "./templates/closing";
import { garmentComparison } from "./templates/compare";
import { collectionInsight } from "./templates/insight";
import { outfitApplication } from "./templates/outfit";
import { patternAnalysis } from "./templates/pattern";
import { FrameNode, layoutFrame } from "./templates/frame";
import { specimenCard } from "./templates/specimen";
import { titleCard } from "./templates/title";

const TEMPLATES: Record<string, (ctx: Ctx) => Composed> = {
  title: titleCard,
  specimen: specimenCard,
  colour: colourExtraction,
  pattern: patternAnalysis,
  compare: garmentComparison,
  insight: collectionInsight,
  outfit: outfitApplication,
  closing: closingCard,
};

export interface SceneOptions {
  scene: Scene;
  format: Format;
  ground: Ground;
  zone: SafeZone;
  /** Seconds into the scene; defaults to its final, settled frame. */
  t?: number;
  overlay?: boolean;
  /** Provenance date, e.g. 2026-12-20. */
  date: string;
  href?: (url: string) => string;
}

export interface Rendered {
  node: JSX.Element;
  boxes: Box[];
  /** Elements that leave the safe area (platform interface would cover them). */
  outside: Box[];
  width: number;
  height: number;
}

export function sceneDuration(scene: Scene): number {
  return scene.duration_ms / 1000;
}

export function renderScene(o: SceneOptions): Rendered {
  const { width, height } = FORMATS[o.format];
  const safe = safeRect(o.format, o.zone);
  const ink = inks(o.ground);
  const frame = layoutFrame(safe, o.scene, o.date, ink.ink, ink.soft);
  const dur = sceneDuration(o.scene);
  const ctx: Ctx = {
    scene: o.scene,
    format: o.format,
    ground: o.ground,
    width,
    height,
    safe,
    content: frame.content,
    inks: ink,
    t: Math.min(dur, Math.max(0, o.t ?? dur)),
    dur,
    entrance: o.scene.entrance as Entrance,
    overlay: !!o.overlay,
    href: o.href ?? ((u) => u),
    text: (field) => fillTokens(o.scene.text[field] ?? "", o.scene.tokens).text,
  };
  const template = TEMPLATES[o.scene.template];
  const body = template ? template(ctx) : { node: null, boxes: [] };
  const boxes = [...frame.boxes, ...body.boxes];
  const outside = boxes.filter(
    (b) => b.rect.width > 0 && b.rect.height > 0 && !inside(b.rect, safe),
  );
  const node = (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      xmlnsXlink="http://www.w3.org/1999/xlink"
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      data-format={o.format}
    >
      {!o.overlay && (
        <rect data-part="ground" x={0} y={0} width={width} height={height} fill={ink.ground} />
      )}
      <FrameNode ctx={ctx} frame={frame} />
      {body.node}
    </svg>
  );
  return { node, boxes, outside, width, height };
}
