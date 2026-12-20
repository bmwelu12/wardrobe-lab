/**
 * Design tokens: the single source for colour, type and spacing.
 * Tailwind reads these (tailwind.config.ts); tests check their contrast.
 * See DESIGN.md before adding anything here.
 */

export const palette = {
  ivory: "#F5F0E6",
  "ivory-deep": "#EAE2D3",
  espresso: "#3A2A21",
  black: "#0F0D0C",
  oxblood: "#6B1E24",
  "oxblood-deep": "#4A1418",
  taupe: "#6E6054",
  bone: "#D8CCB8",
} as const;

export type PaletteToken = keyof typeof palette;

/** Text/background pairings the interface uses; each must reach WCAG AA (4.5:1). */
export const textPairings: ReadonlyArray<[text: PaletteToken, background: PaletteToken]> = [
  ["black", "ivory"],
  ["espresso", "ivory"],
  ["oxblood", "ivory"],
  ["taupe", "ivory"],
  ["black", "ivory-deep"],
  ["espresso", "ivory-deep"],
  ["oxblood", "ivory-deep"],
  ["taupe", "ivory-deep"],
  ["ivory", "black"],
  ["ivory", "espresso"],
  ["ivory", "oxblood"],
  ["ivory", "oxblood-deep"],
  ["bone", "espresso"],
];

export const fonts = {
  display: ['"Cormorant Garamond"', "Georgia", "serif"],
  serif: ['"Newsreader"', "Georgia", "serif"],
  mono: ['"IBM Plex Mono"', "ui-monospace", "monospace"],
} as const;

/** Type scale in rem (16 px base), DESIGN.md "Typography". */
export const typeScale = {
  label: "0.75rem",
  caption: "0.875rem",
  body: "1.0625rem",
  lead: "1.375rem",
  h3: "2rem",
  h2: "3rem",
  h1: "4.5rem",
  display: "7rem",
} as const;

/** WCAG 2.x relative luminance of a #RRGGBB colour. */
export function relativeLuminance(hex: string): number {
  const m = /^#([0-9a-f]{6})$/i.exec(hex);
  if (!m?.[1]) throw new Error(`not a #RRGGBB colour: ${hex}`);
  const n = parseInt(m[1], 16);
  const channels = [(n >> 16) & 255, (n >> 8) & 255, n & 255].map((c) => {
    const s = c / 255;
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  });
  const [r, g, b] = channels as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

/** WCAG 2.x contrast ratio between two #RRGGBB colours (1–21). */
export function contrastRatio(a: string, b: string): number {
  const [hi, lo] = [relativeLuminance(a), relativeLuminance(b)].sort((x, y) => y - x) as [
    number,
    number,
  ];
  return (hi + 0.05) / (lo + 0.05);
}
