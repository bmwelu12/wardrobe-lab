/** Time functions for the fixed motion vocabulary (DESIGN.md, "Content Studio"). */

export type Entrance = "none" | "fade" | "rise" | "draw" | "type";

export const clamp01 = (x: number) => Math.min(1, Math.max(0, x));
export const easeOut = (x: number) => 1 - (1 - clamp01(x)) ** 3;

/** Progress 0→1 of an entrance that starts at `start` s and lasts `dur` s. */
export function progress(t: number, start: number, dur = 0.5): number {
  return dur <= 0 ? (t >= start ? 1 : 0) : easeOut((t - start) / dur);
}

export interface EntranceStyle {
  opacity: number;
  dy: number;
  /** 0→1 share of a stroke drawn (rules, outlines). */
  draw: number;
  /** 0→1 share of characters shown (type-on; mono labels only, never numbers). */
  chars: number;
}

export function entrance(kind: Entrance, t: number, start: number, dur = 0.5): EntranceStyle {
  const p = progress(t, start, dur);
  switch (kind) {
    case "none":
      return { opacity: 1, dy: 0, draw: 1, chars: 1 };
    case "fade":
      return { opacity: p, dy: 0, draw: 1, chars: 1 };
    case "rise":
      return { opacity: p, dy: 12 * (1 - p), draw: 1, chars: 1 };
    case "draw":
      return { opacity: p > 0 ? 1 : 0, dy: 0, draw: p, chars: 1 };
    case "type":
      return { opacity: p > 0 ? 1 : 0, dy: 0, draw: 1, chars: p };
  }
}

/** Deterministic pseudo-random number in [0, 1) for index `i` (no Math.random in frames). */
export function hash01(i: number, salt = 0): number {
  let x = (i + 1) * 374761393 + salt * 668265263;
  x = (x ^ (x >>> 13)) * 1274126177;
  x ^= x >>> 16;
  return (x >>> 0) / 4294967296;
}
