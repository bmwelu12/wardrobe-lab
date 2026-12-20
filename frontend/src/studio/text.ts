/** Text measurement and wrapping for SVG scenes, so layouts and the safe-zone guard agree. */

export interface Font {
  family: "Cormorant Garamond" | "Newsreader" | "IBM Plex Mono";
  size: number;
  weight?: number;
  italic?: boolean;
  letterSpacing?: number;
}

/** Average glyph width as a share of the font size, for when no canvas is available. */
const ESTIMATE: Record<Font["family"], number> = {
  "Cormorant Garamond": 0.45,
  Newsreader: 0.5,
  "IBM Plex Mono": 0.6,
};

let ctx: CanvasRenderingContext2D | null | undefined;

function canvas(): CanvasRenderingContext2D | null {
  if (ctx === undefined) {
    try {
      ctx =
        typeof document !== "undefined" ? document.createElement("canvas").getContext("2d") : null;
    } catch {
      ctx = null;
    }
  }
  return ctx ?? null;
}

export function measure(text: string, font: Font): number {
  const spacing = (font.letterSpacing ?? 0) * text.length;
  const c = canvas();
  if (c) {
    c.font = `${font.italic ? "italic " : ""}${font.weight ?? 400} ${font.size}px "${font.family}"`;
    const w = c.measureText(text).width;
    if (w > 0) return w + spacing;
  }
  return text.length * font.size * ESTIMATE[font.family] + spacing;
}

/** Greedy word wrap. Words longer than the width stay on their own line (and get flagged). */
export function wrap(text: string, width: number, font: Font): string[] {
  const lines: string[] = [];
  for (const para of text.split("\n")) {
    let line = "";
    for (const word of para.split(/\s+/).filter(Boolean)) {
      const next = line ? `${line} ${word}` : word;
      if (line && measure(next, font) > width) {
        lines.push(line);
        line = word;
      } else line = next;
    }
    lines.push(line);
  }
  return lines;
}
