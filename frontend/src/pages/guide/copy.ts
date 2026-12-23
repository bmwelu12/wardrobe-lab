import type { Discover, GuidePiece } from "../../api/client";
import { pieceName } from "./stage";

/** Plain words for the Discover step. Every number comes from the API; nothing here adds or
 * rounds away a measurement beyond display precision. */

export type FindingKey = "palette" | "roles" | "prints" | "shorts";

export const FINDING_TITLE: Record<FindingKey, string> = {
  palette: "My colour palette",
  roles: "Base & accent colours",
  prints: "My animal prints",
  shorts: "My shorts",
};

/** What each finding is counted over: photographs (colour) or pieces (records). */
export const FINDING_SCOPE: Record<FindingKey, string> = {
  palette: "Across all your photographs · each piece counts equally",
  roles: "Across all your photographs · each piece counts equally",
  prints: "Counted by piece · each piece once",
  shorts: "Counted by piece · each piece once",
};

export const pct = (x: number) => `${Math.round(x * 100)}%`;
export const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export const FAMILY_LABEL = (f: string) =>
  f === "none" ? "No print" : f === "not recorded" ? "Print not recorded" : cap(f);

export function nameOf(pieces: GuidePiece[], id: number): string {
  const p = pieces.find((x) => x.id === id);
  return p ? pieceName(p) : `No. ${String(id).padStart(3, "0")}`;
}

/** Whether a finding has something to show. */
export function available(d: Discover, key: FindingKey): boolean {
  const s = d[key];
  return s.available;
}

/** One sentence that leads each finding. */
export function headline(d: Discover, key: FindingKey): string | null {
  switch (key) {
    case "palette": {
      const top = d.palette.colours[0];
      return top
        ? `Your largest colour, ${top.name.toLowerCase()}, makes up ${pct(top.share)} of the colour across your pieces.`
        : null;
    }
    case "roles":
      return d.roles.available
        ? `Base colours make up ${pct(d.roles.base_share)} of your colour; accents ${pct(d.roles.accent_share)}.`
        : null;
    case "prints": {
      const top = d.prints.families[0];
      return top
        ? `${pct(top.share)} of your printed pieces are ${top.family}: ${top.count} of ${d.prints.n}.`
        : null;
    }
    case "shorts":
      return d.shorts.available
        ? `${d.shorts.n} pair${d.shorts.n === 1 ? "" : "s"} of shorts in your wardrobe.`
        : null;
  }
}

/** Shown once, under the colour findings. */
export const COLOUR_NOTE =
  "Colour share is how much of the clothing in your photographs is each colour. It is not how often you wear it.";

export const ROLE_RULE =
  "A piece’s base colour is its single largest colour. Every other colour in it is an accent. You can change any of them below.";

export const OUTFIT_TEXT = {
  headline: "Styled around it",
  caption: "A styling opinion from my own wardrobe, following my rules.",
};
