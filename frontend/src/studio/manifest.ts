import type { Schemas } from "../api/client";
import { compareRows } from "./templates/compare";
import { chartShown, insightRows } from "./templates/insight";
import { outfitRows } from "./templates/outfit";
import { patternRows } from "./templates/pattern";
import { specimenPrintLine } from "./templates/specimen";
import { fillTokens, lintText } from "./tokens";

type Board = Schemas["StoryboardOut"];
type Scene = Schemas["SceneOut"];

export interface ExportCheck {
  ok: boolean;
  reasons: string[];
  warnings: string[];
}

/** Whether a scene may be exported, and why not. Stale scenes may: they show real,
 * older measurements, and the manifest says so. */
export function checkScene(scene: Scene, guardWarnings: string[] = []): ExportCheck {
  const reasons = scene.issues.filter((i) => i.level === "block").map((i) => i.message);
  const warnings = scene.issues.filter((i) => i.level === "warn").map((i) => i.message);
  for (const [field, text] of Object.entries(scene.text))
    for (const issue of lintText(field, text, scene.tokens))
      (issue.level === "block" ? reasons : warnings).push(issue.message);
  return { ok: reasons.length === 0, reasons, warnings: [...warnings, ...guardWarnings] };
}

export function sceneLabel(scene: Scene): string {
  const n = String(scene.position + 1).padStart(2, "0");
  const nos = scene.data.item
    ? [scene.data.item.catalogue_number]
    : (scene.data.compare?.items.map((i) => i.catalogue_number) ??
      scene.data.outfit?.pieces.map((p) => p.catalogue_number) ??
      []);
  const item = nos.length ? `_${nos.map((n) => `no${String(n).padStart(3, "0")}`).join("-")}` : "";
  const finding = scene.data.insight ? `_${scene.data.insight.finding.key}` : "";
  return `s${n}_${scene.template}${item}${finding}`;
}

/** The record shipped with every export: each value shown, with where it came from. */
export function buildManifest(board: Board, scenes: Scene[], format: string, exportedAt: string) {
  return {
    app: "The Wardrobe Lab",
    experiment: board.experiment_id,
    storyboard: { id: board.id, title: board.title },
    format,
    exported_at: exportedAt,
    scenes: scenes.map((s) => {
      const check = checkScene(s);
      if (!check.ok)
        throw new Error(`scene ${s.position + 1} cannot be exported: ${check.reasons.join("; ")}`);
      const text = Object.fromEntries(
        Object.entries(s.text).map(([k, v]) => [k, fillTokens(v, s.tokens)]),
      );
      const used = [...new Set(Object.values(text).flatMap((f) => f.used))].sort();
      return {
        file: sceneLabel(s),
        template: s.template,
        status: s.status,
        warnings: check.warnings,
        bindings: s.bindings,
        owner_text: Object.fromEntries(Object.entries(text).map(([k, f]) => [k, f.text])),
        values_in_text: Object.fromEntries(used.map((name) => [name, s.tokens[name]!])),
        values_shown: shownValues(s),
        sources: s.sources,
      };
    }),
  };
}

/** Values drawn by the template itself (not via text), so they are listed too. */
function shownValues(s: Scene): Record<string, string> {
  const out: Record<string, string> = {};
  if (s.data.mask) out.coverage = `${(s.data.mask.coverage * 100).toFixed(1)}%`;
  s.data.colour?.clusters.forEach((c, i) => {
    out[`colour ${i + 1}`] = `${c.hex} ${(c.share * 100).toFixed(1)}% ${c.name}`;
  });
  const { print: pr, texture: tx } = s.data;
  if (s.template === "pattern")
    for (const [k, v] of patternRows({ scene: s })) out[k.toLowerCase()] = v;
  else if (s.template === "compare") {
    for (const [k, v] of compareRows({ scene: s })) out[k.toLowerCase()] = v;
    s.data.compare?.items.forEach((it, i) => {
      out[`palette ${i + 1}`] = it.palette
        .map((c) => `${c.hex} ${(c.share * 100).toFixed(1)}%`)
        .join(", ");
    });
  } else if (s.template === "insight" && s.data.insight) {
    for (const [k, v] of insightRows({ scene: s })) out[k.toLowerCase()] = v;
    const f = s.data.insight.finding;
    if (f.status === "ok" && f.chart.type !== "none")
      out.chart = chartShown(f.chart)
        .rows.map(
          (r) => `${r.label}${r.x !== null && r.x !== undefined ? ` @ ${r.x}` : ""} = ${r.value}`,
        )
        .join("; ");
  } else if (s.template === "outfit")
    for (const [k, v] of outfitRows({ scene: s })) out[k.toLowerCase()] = v;
  else if (s.template === "specimen" && pr && tx)
    out.print = specimenPrintLine(pr.motif_count, pr.edge_density, tx.entropy_bits);
  if (s.data.counts) {
    out.specimens = String(s.data.counts.specimens);
    out["colour-measured"] = String(s.data.counts.colour_measured);
  }
  return out;
}

export type Manifest = ReturnType<typeof buildManifest>;

export function sourcesText(m: Manifest): string {
  const lines = [
    `THE WARDROBE LAB · ${m.storyboard.title} (experiment ${m.experiment})`,
    `Exported ${m.exported_at} · format ${m.format}`,
    "",
    "Every number in these files was read from a stored measurement, record or styling-rule",
    "result at export time. Outfits are styling opinions, never measurements. Your clips,",
    "photos and voiceover are your footage: they show, they measure nothing.",
    "",
  ];
  for (const s of m.scenes) {
    lines.push(`${s.file} (${s.template}, ${s.status})`);
    for (const [k, v] of Object.entries(s.values_shown)) lines.push(`  shown: ${k} = ${v}`);
    for (const [k, v] of Object.entries(s.values_in_text))
      lines.push(`  text: {${k}} = ${v.value} · ${v.kind} · ${v.source}`);
    for (const src of s.sources)
      lines.push(
        `  source: ${src.label}${src.params_hash ? ` · params ${src.params_hash.slice(0, 12)}` : ""}${src.created_at ? ` · ${src.created_at.slice(0, 10)}` : ""}`,
      );
    for (const w of s.warnings) lines.push(`  note: ${w}`);
    lines.push("");
  }
  return lines.join("\n");
}
