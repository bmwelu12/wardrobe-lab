import { renderToStaticMarkup } from "react-dom/server";
import { strToU8, zipSync } from "fflate";
import type { Scene, Storyboard } from "../api/client";
import { FORMATS, type Format, type Ground, type SafeZone } from "./formats";
import { FONT_FACES } from "./fonts";
import { buildManifest, checkScene, sceneLabel, sourcesText } from "./manifest";
import { renderScene } from "./SceneSvg";
import { fillTokens } from "./tokens";

export async function toDataUrl(blob: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const r = new FileReader();
    r.onload = () => resolve(String(r.result));
    r.onerror = () => reject(r.error ?? new Error("could not read file"));
    r.readAsDataURL(blob);
  });
}

async function fetchDataUrl(url: string): Promise<string> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`could not load ${url} (HTTP ${res.status})`);
  return toDataUrl(await res.blob());
}

let fontCss: Promise<string> | null = null;

/** @font-face rules with the local font files inlined as data URLs. */
export function embeddedFontCss(): Promise<string> {
  fontCss ??= Promise.all(
    FONT_FACES.map(
      async (f) =>
        `@font-face{font-family:"${f.family}";font-style:${f.style};font-weight:${f.weight};src:url(${await fetchDataUrl(f.url)}) format("woff2");}`,
    ),
  ).then((rules) => rules.join(""));
  return fontCss;
}

/** Images a scene draws, by API URL. */
export function sceneImages(scene: Scene): string[] {
  const urls = scene.data.mask ? [scene.data.mask.cutout] : [];
  if (scene.template === "pattern" && scene.data.print) urls.push(scene.data.print.edges);
  for (const it of scene.data.compare?.items ?? []) urls.push(it.cutout);
  for (const p of scene.data.outfit?.pieces ?? []) if (p.cutout) urls.push(p.cutout);
  if (scene.data.media?.urls.photo) urls.push(scene.data.media.urls.photo);
  return urls;
}

export interface ExportOptions {
  format: Format;
  ground: Ground;
  zone: SafeZone;
  date: string;
  overlay?: boolean;
  t?: number;
}

export type FrameDrawer = (t: number, overlay: boolean) => string;

/**
 * Loads a scene's photographs and the fonts once, and returns a function that draws any
 * frame of it as a standalone SVG document (no external references).
 */
export async function frameDrawer(
  scene: Scene,
  o: Omit<ExportOptions, "t" | "overlay">,
): Promise<FrameDrawer> {
  const check = checkScene(scene);
  if (!check.ok)
    throw new Error(`Scene ${scene.position + 1} cannot be exported: ${check.reasons.join("; ")}`);
  const urls = sceneImages(scene);
  const data = new Map(
    await Promise.all(urls.map(async (u) => [u, await fetchDataUrl(u)] as const)),
  );
  const css = await embeddedFontCss();
  return (t, overlay) => {
    const { node } = renderScene({ scene, ...o, t, overlay, href: (u) => data.get(u) ?? u });
    const markup = renderToStaticMarkup(node);
    // Put the font rules first inside the root element.
    const svg = markup.replace(/^<svg([^>]*)>/, `<svg$1><defs><style>${css}</style></defs>`);
    return `<?xml version="1.0" encoding="UTF-8"?>\n${svg}`;
  };
}

/** A standalone SVG document of one frame: fonts and photographs embedded, no external references. */
export async function sceneSvg(scene: Scene, o: ExportOptions): Promise<string> {
  const draw = await frameDrawer(scene, o);
  return draw(o.t ?? scene.duration_ms / 1000, !!o.overlay);
}

/** Rasterises an SVG document at the format's exact pixel size. */
export async function rasterise(svg: string, format: Format): Promise<Blob> {
  const { width, height } = FORMATS[format];
  const url = URL.createObjectURL(new Blob([svg], { type: "image/svg+xml" }));
  try {
    const img = new Image();
    img.decoding = "sync";
    await new Promise<void>((resolve, reject) => {
      img.onload = () => resolve();
      img.onerror = () => reject(new Error("the browser could not draw this scene"));
      img.src = url;
    });
    await img.decode().catch(() => undefined);
    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = height;
    const g = canvas.getContext("2d");
    if (!g) throw new Error("canvas is not available");
    g.drawImage(img, 0, 0, width, height);
    return await new Promise<Blob>((resolve, reject) =>
      canvas.toBlob(
        (b) => (b ? resolve(b) : reject(new Error("PNG encoding failed"))),
        "image/png",
      ),
    );
  } finally {
    URL.revokeObjectURL(url);
  }
}

export async function scenePng(scene: Scene, o: ExportOptions): Promise<Blob> {
  return rasterise(await sceneSvg(scene, o), o.format);
}

export function captionsText(board: Storyboard, scenes: Scene[]): string {
  return scenes
    .map((s) => {
      const fields = Object.entries(s.text)
        .map(([k, v]) => [k, fillTokens(v, s.tokens).text] as const)
        .filter(([, v]) => v.trim());
      return [`${sceneLabel(s)}`, ...fields.map(([k, v]) => `  ${k}: ${v}`)].join("\n");
    })
    .join("\n\n")
    .concat(`\n\n— ${board.title}\n`);
}

export function bundleName(board: Storyboard, format: Format, date: string): string {
  const slug =
    board.title
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .replace(/^-|-$/g, "") || "storyboard";
  return `wardrobe-lab_${board.experiment_id}_${slug}_${format.replace(":", "x")}_${date}.zip`;
}

/**
 * Every scene as PNG, transparent overlay PNG and SVG, plus captions and the sources manifest.
 * Refuses (throws) if any scene is blocked, so a bundle never carries unbacked numbers.
 */
export async function buildBundle(
  board: Storyboard,
  o: Omit<ExportOptions, "overlay">,
  exportedAt: string,
  onProgress?: (done: number, total: number) => void,
): Promise<Blob> {
  const scenes = board.scenes;
  const blocked = scenes.filter((s) => !checkScene(s).ok);
  if (blocked.length)
    throw new Error(
      `Scenes ${blocked.map((s) => s.position + 1).join(", ")} cannot be exported yet`,
    );
  const manifest = buildManifest(board, scenes, o.format, exportedAt);
  const files: Record<string, Uint8Array> = {};
  let done = 0;
  for (const s of scenes) {
    const name = sceneLabel(s);
    const svg = await sceneSvg(s, o);
    files[`svg/${name}.svg`] = strToU8(svg);
    files[`png/${name}.png`] = new Uint8Array(await (await rasterise(svg, o.format)).arrayBuffer());
    const overlay = await sceneSvg(s, { ...o, overlay: true });
    files[`overlay/${name}_overlay.png`] = new Uint8Array(
      await (await rasterise(overlay, o.format)).arrayBuffer(),
    );
    onProgress?.(++done, scenes.length);
  }
  files["sources.json"] = strToU8(JSON.stringify(manifest, null, 2));
  files["sources.txt"] = strToU8(sourcesText(manifest));
  files["captions.txt"] = strToU8(captionsText(board, scenes));
  // PNGs are already compressed; store them.
  const zipped = zipSync(
    Object.fromEntries(
      Object.entries(files).map(([k, v]) => [k, [v, { level: k.endsWith(".png") ? 0 : 6 }]]),
    ),
  );
  return new Blob([zipped], { type: "application/zip" });
}

export function download(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
