import type { Scene } from "../../api/client";
import type { Rect } from "../formats";
import { box, layoutText, TextNode, type Box, type Ctx, type TextLayout } from "../compose";

const MASTHEAD = 20;
const FOOT = 17;

/** Statement kinds a scene's values rest on, in the order they are shown. */
export type SceneKind = "measured" | "recorded" | "opinion" | "choice" | "footage";

export function sceneKinds(scene: Scene): SceneKind[] {
  if (scene.template === "footage") return ["footage"];
  const insight = scene.data.insight;
  if (insight) return insight.finding.kinds;
  const outfit = scene.data.outfit;
  if (outfit) return outfit.override ? ["choice", "opinion"] : ["opinion"];
  if (scene.template === "outfit") return ["opinion"];
  const kinds = new Set(scene.sources.map((s) => s.kind));
  if (kinds.has("result") || kinds.has("mask") || kinds.has("snapshot")) return ["measured"];
  return ["recorded"];
}

export function provenanceKind(scene: Scene): string {
  const k = sceneKinds(scene);
  if (k.includes("footage")) return "Your footage";
  if (k.includes("choice")) return "Your choice · rules: styling opinion";
  if (k.includes("opinion")) return "Styling opinion";
  if (k.includes("measured") && k.includes("recorded")) return "Measured × recorded";
  return k.includes("measured") ? "Measured" : "Recorded";
}

export function provenanceText(scene: Scene, date: string): string {
  const exp =
    scene.data.experiment?.number ??
    scene.data.insight?.experiment.number ??
    (scene.template === "title" ? scene.tokens.number?.value : undefined);
  const parts = [
    "The Wardrobe Lab",
    exp ? `Exp ${exp}` : null,
    scene.data.item ? `No. ${String(scene.data.item.catalogue_number).padStart(3, "0")}` : null,
    scene.data.photo ? `${scene.data.photo.kind} photo` : null,
    provenanceKind(scene),
    ...scene.sources.map((s) => s.label),
    date,
  ];
  return parts.filter(Boolean).join(" · ");
}

export interface FrameLayout {
  masthead: TextLayout;
  mastheadRight: TextLayout;
  ruleY: number;
  footer: TextLayout;
  content: Rect;
  boxes: Box[];
}

/** The fixed furniture of every scene: masthead at the top of the safe area, provenance at its foot. */
export function layoutFrame(
  safe: Rect,
  scene: Scene,
  date: string,
  ink: string,
  soft: string,
): FrameLayout {
  const exp =
    scene.data.experiment?.number ??
    scene.data.insight?.experiment.number ??
    (scene.template === "title" ? scene.tokens.number?.value : undefined) ??
    "001";
  const masthead = layoutText({
    label: "masthead",
    text: "The Wardrobe Lab",
    x: safe.x,
    y: safe.y,
    width: safe.width,
    family: "mono",
    size: MASTHEAD,
    weight: 500,
    letterSpacing: 3,
    fill: ink,
    upper: true,
  });
  const mastheadRight = layoutText({
    label: "masthead experiment",
    text: `Experiment ${exp}`,
    x: safe.x + safe.width,
    y: safe.y,
    width: safe.width / 2,
    family: "mono",
    size: MASTHEAD,
    letterSpacing: 3,
    fill: soft,
    anchor: "end",
    upper: true,
  });
  const ruleY = safe.y + MASTHEAD * 1.15 + 14;
  const probe = layoutText({
    label: "provenance",
    text: provenanceText(scene, date),
    x: safe.x,
    y: 0,
    width: safe.width,
    family: "mono",
    size: FOOT,
    lineHeight: 1.4,
    fill: soft,
  });
  const footY = safe.y + safe.height - probe.rect.height;
  const footer = { ...probe, rect: { ...probe.rect, y: footY }, spec: { ...probe.spec, y: footY } };
  const top = ruleY + 40;
  const bottom = footY - 36;
  return {
    masthead,
    mastheadRight,
    ruleY,
    footer,
    content: { x: safe.x, y: top, width: safe.width, height: Math.max(0, bottom - top) },
    boxes: [box(masthead), box(mastheadRight), box(footer)],
  };
}

export function FrameNode({ ctx, frame }: { ctx: Ctx; frame: FrameLayout }) {
  return (
    <g data-part="frame">
      <TextNode layout={frame.masthead} />
      <TextNode layout={frame.mastheadRight} />
      <line
        x1={ctx.safe.x}
        x2={ctx.safe.x + ctx.safe.width}
        y1={frame.ruleY}
        y2={frame.ruleY}
        stroke={ctx.inks.hair}
        strokeWidth={1}
      />
      <line
        x1={ctx.safe.x}
        x2={ctx.safe.x + ctx.safe.width}
        y1={frame.footer.rect.y - 14}
        y2={frame.footer.rect.y - 14}
        stroke={ctx.inks.hair}
        strokeWidth={1}
      />
      <TextNode layout={frame.footer} />
    </g>
  );
}
