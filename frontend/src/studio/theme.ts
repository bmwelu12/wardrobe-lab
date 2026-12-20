import type { Ground } from "./formats";

/** Scene colours: the app palette (design/tokens.ts), resolved per ground. */
export interface Inks {
  ground: string;
  ink: string;
  soft: string;
  accent: string;
  hair: string;
}

export function inks(ground: Ground): Inks {
  return ground === "ivory"
    ? { ground: "#F5F0E6", ink: "#0F0D0C", soft: "#6E6054", accent: "#6B1E24", hair: "#3A2A21" }
    : // Oxblood is too dark on espresso, so bone takes the accent.
      { ground: "#3A2A21", ink: "#F5F0E6", soft: "#D8CCB8", accent: "#D8CCB8", hair: "#D8CCB8" };
}

export const FAMILY = {
  display: '"Cormorant Garamond", Georgia, serif',
  body: '"Newsreader", Georgia, serif',
  mono: '"IBM Plex Mono", ui-monospace, monospace',
} as const;
