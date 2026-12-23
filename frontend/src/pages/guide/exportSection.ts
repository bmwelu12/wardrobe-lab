import { download, embeddedFontCss, rasterise, toDataUrl } from "../../studio/export";

/** One finding as a 4:5 image (1080 × 1350): title, scope, then tiles of swatches or print
 * crops with their percentages. Everything drawn comes from the finding as shown. */

export interface Tile {
  hex?: string; // a colour swatch
  image?: string; // or a photograph (URL), drawn as a square
  big: string; // the percentage
  small?: string; // what it is
}

export interface TileGroup {
  heading?: string;
  tiles: Tile[];
}

export interface SectionImage {
  title: string;
  scope: string;
  lead?: string;
  groups: TileGroup[];
  note?: string;
}

const W = 1080;
const H = 1350;
const C = {
  ground: "#F5F0E6",
  ink: "#0F0D0C",
  soft: "#6E6054",
  accent: "#6B1E24",
  hair: "#3A2A21",
};
const esc = (s: string) =>
  s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");

async function inline(url: string): Promise<string> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`could not load an image (HTTP ${res.status})`);
  return toDataUrl(await res.blob());
}

/** Wraps text to lines of at most `n` characters. */
function wrap(text: string, n: number): string[] {
  const out: string[] = [];
  let line = "";
  for (const w of text.split(/\s+/)) {
    if ((line + " " + w).trim().length > n) {
      out.push(line);
      line = w;
    } else line = (line + " " + w).trim();
  }
  if (line) out.push(line);
  return out;
}

export async function sectionSvg(s: SectionImage, images: Map<string, string>): Promise<string> {
  const fonts = await embeddedFontCss();
  const parts: string[] = [];
  const m = 80;
  let y = 120;
  parts.push(
    `<text x="${m}" y="${y}" font-family="IBM Plex Mono" font-size="22" letter-spacing="4" fill="${C.soft}">THE WARDROBE LAB · EXPERIMENT 001</text>`,
  );
  y += 30;
  parts.push(
    `<line x1="${m}" x2="${W - m}" y1="${y}" y2="${y}" stroke="${C.hair}" stroke-width="1.5"/>`,
  );
  y += 90;
  parts.push(
    `<text x="${m}" y="${y}" font-family="Cormorant Garamond" font-style="italic" font-weight="500" font-size="76" fill="${C.ink}">${esc(s.title)}</text>`,
  );
  y += 50;
  parts.push(
    `<text x="${m}" y="${y}" font-family="IBM Plex Mono" font-size="22" fill="${C.accent}">${esc(s.scope.toUpperCase())}</text>`,
  );
  if (s.lead) {
    for (const line of wrap(s.lead, 52)) {
      y += 46;
      parts.push(
        `<text x="${m}" y="${y}" font-family="Newsreader" font-size="34" fill="${C.ink}">${esc(line)}</text>`,
      );
    }
  }
  y += 40;
  const noteLines = s.note ? wrap(s.note, 70) : [];
  const bottom = H - 90 - noteLines.length * 30;
  const headings = s.groups.filter((g) => g.heading).length;
  const tiles = s.groups.flatMap((g) => g.tiles).length;
  // Few tiles are drawn large; many are drawn in more, smaller columns.
  const cols = tiles <= 2 ? 2 : tiles <= 6 ? 3 : tiles <= 12 ? 4 : 5;
  const rows = s.groups.reduce((a, g) => a + Math.ceil(g.tiles.length / cols), 0);
  const gap = 24;
  const tileW = (W - 2 * m - (cols - 1) * gap) / cols;
  const labelH = 78;
  const avail = bottom - y - headings * 56;
  const side = Math.max(40, Math.min(tileW, avail / Math.max(rows, 1) - labelH - gap));
  for (const g of s.groups) {
    if (g.heading) {
      y += 40;
      parts.push(
        `<text x="${m}" y="${y}" font-family="IBM Plex Mono" font-weight="500" font-size="24" letter-spacing="3" fill="${C.ink}">${esc(g.heading.toUpperCase())}</text>`,
      );
      y += 16;
    }
    g.tiles.forEach((t, i) => {
      const cx = m + (i % cols) * (tileW + gap);
      const cy = y + Math.floor(i / cols) * (side + labelH + gap);
      if (t.image && images.get(t.image))
        parts.push(
          `<image href="${images.get(t.image)}" x="${cx}" y="${cy}" width="${side}" height="${side}" preserveAspectRatio="xMidYMid slice"/>`,
        );
      else
        parts.push(
          `<rect x="${cx}" y="${cy}" width="${side}" height="${side}" fill="${t.hex ?? C.hair}" stroke="${C.ink}" stroke-width="1"/>`,
        );
      parts.push(
        `<text x="${cx}" y="${cy + side + 40}" font-family="Cormorant Garamond" font-weight="500" font-size="40" fill="${C.ink}">${esc(t.big)}</text>`,
      );
      if (t.small)
        parts.push(
          `<text x="${cx}" y="${cy + side + 68}" font-family="IBM Plex Mono" font-size="18" fill="${C.soft}">${esc(t.small)}</text>`,
        );
    });
    y += Math.ceil(g.tiles.length / cols) * (side + labelH + gap);
  }
  noteLines.forEach((line, i) =>
    parts.push(
      `<text x="${m}" y="${bottom + 40 + i * 30}" font-family="IBM Plex Mono" font-size="19" fill="${C.soft}">${esc(line)}</text>`,
    ),
  );
  return `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><style>${fonts}</style><rect width="${W}" height="${H}" fill="${C.ground}"/>${parts.join("")}</svg>`;
}

export async function exportSection(s: SectionImage, filename: string): Promise<void> {
  const urls = [...new Set(s.groups.flatMap((g) => g.tiles.map((t) => t.image).filter(Boolean)))];
  const images = new Map<string, string>();
  for (const u of urls as string[]) images.set(u, await inline(u));
  const blob = await rasterise(await sectionSvg(s, images), "4:5");
  download(blob, filename);
}

export const fileName = (key: string, date = new Date().toISOString().slice(0, 10)) =>
  `wardrobe-lab_e001_${key}_${date}.png`;
