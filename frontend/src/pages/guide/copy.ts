import type { GuidePiece, Highlight, HighlightKey } from "../../api/client";
import { pieceName } from "./stage";

/** Plain-English headlines for the Discover step. Every number comes from the highlight;
 * nothing here adds or rounds away a measurement beyond display precision. */

export const HIGHLIGHT_TITLE: Record<HighlightKey, string> = {
  common_print: "The print you return to",
  palette: "Your palette",
  similar_pair: "The closest match",
  distinctive: "The outlier",
  recurring_colour: "The colour you keep choosing",
};

/** Which Experiment 001 finding a highlight comes from, as the Studio names it. */
export const STUDIO_FINDING: Record<HighlightKey, string | null> = {
  common_print: "family_mix",
  palette: "collection_palette",
  similar_pair: null, // shown with the compare template (the two pieces side by side)
  distinctive: "distinctiveness",
  recurring_colour: "ground_spread",
};

const pct = (x: number) => `${Math.round(x * 100)}%`;
const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export function nameOf(pieces: GuidePiece[], id: number): string {
  const p = pieces.find((x) => x.id === id);
  return p ? pieceName(p) : `No. ${String(id).padStart(3, "0")}`;
}

function list(words: string[]): string {
  if (words.length <= 1) return words.join("");
  return `${words.slice(0, -1).join(", ")} and ${words[words.length - 1]}`;
}

export interface Copy {
  headline: string;
  body: string;
}

export function highlightCopy(h: Highlight, pieces: GuidePiece[]): Copy | null {
  if (!h.available || h.value == null) return null;
  switch (h.key) {
    case "common_print": {
      const top = h.families[0];
      if (!top) return null;
      const rest = h.families.slice(1).map((f) => `${f.family} (${f.count})`);
      return {
        headline: `${cap(top.family)} leads: ${top.count} of ${h.n} print pieces.`,
        body:
          `${pct(top.share)} of the animal prints you have catalogued are ${top.family}. ` +
          (rest.length
            ? `The rest: ${list(rest)}.`
            : "Every print piece so far is the same family."),
      };
    }
    case "palette": {
      const [a, b, c] = h.colours;
      if (!a) return null;
      const three = [a, b, c].filter(Boolean).map((x) => x!.name);
      return {
        headline: `${cap(a.name)} carries ${pct(a.share)} of the colour.`,
        body:
          `Across ${h.n} measured print pieces, the collection resolves into ${h.colours.length} ` +
          `colours. ${cap(list(three))} together make up ${pct(h.value)} of everything.`,
      };
    }
    case "similar_pair": {
      const [a, b] = h.items;
      if (a == null || b == null) return null;
      return {
        headline: `${nameOf(pieces, a)} and ${nameOf(pieces, b)} are the closest match.`,
        body:
          `On the lab's similarity scale, where 1 is identical and the score falls as colour ` +
          `and texture drift apart relative to the rest of your collection, they score ` +
          `${h.value.toFixed(2)}. ` +
          (h.flagged
            ? "That is above the collection's own near-duplicate line: in measurement terms, another one of those."
            : "Close, but below the collection's near-duplicate line."),
      };
    }
    case "distinctive": {
      const [a, nn] = h.items;
      if (a == null) return null;
      return {
        headline: `${nameOf(pieces, a)} stands apart.`,
        body:
          `It is the least like anything else you own: distinctiveness ${h.value.toFixed(2)}, ` +
          (h.reference != null
            ? `against a typical ${h.reference.toFixed(2)} for the collection. `
            : "") +
          (nn != null ? `Its nearest relative is ${nameOf(pieces, nn)}.` : ""),
      };
    }
    case "recurring_colour": {
      const top = h.colours[0];
      if (!top) return null;
      return {
        headline: `${cap(top.name)} is your base.`,
        body:
          `${top.items.length} of ${h.n} print pieces are built on the same ground colour: ` +
          `${list(top.items.map((i) => nameOf(pieces, i)))}. Side by side, the differences ` +
          `between those grounds are below ${h.reference ?? 5} ΔE00, which the eye barely sees.`,
      };
    }
  }
}

/** Plain captions for the exported TikTok scenes. Numbers are Studio value tokens, filled in
 * from the stored measurement at render time, never typed here. */
export const SCENE_TEXT: Record<HighlightKey, { headline: string; caption: string }> = {
  common_print: {
    headline: "The print you return to",
    caption: "Most common print: {stat.3}, across {n} print pieces.",
  },
  palette: {
    headline: "Your palette",
    caption: "Largest colour: {stat.1}. The three largest together: {stat.2}.",
  },
  similar_pair: {
    headline: "The closest match",
    caption: "{a} and {b}: similarity {similarity}, where identical pieces would score one.",
  },
  distinctive: { headline: "The outlier", caption: "The most distinct piece: {stat.1}." },
  recurring_colour: {
    headline: "The colour you keep choosing",
    caption: "The base colour of each print piece, side by side.",
  },
};

export const OUTFIT_TEXT = {
  headline: "Styled around it",
  caption: "A styling opinion from my own wardrobe, following my rules.",
};
