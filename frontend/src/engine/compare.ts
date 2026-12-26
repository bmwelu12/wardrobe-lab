// Compare the browser engine's results with the server's.
//
// Everything must be equal, except that two floating-point numbers count as equal when
// they agree to 12 significant digits (relative difference at most 1e-12). That allows
// for libraries that add numbers in a different order with native SIMD than in
// WebAssembly (NumPy's FFT, in the texture analyzer's power profile: differences near
// 1e-15, which the analyzer's rounding to 6 decimals can push into the last decimal).
// 1e-12 is a stated choice, not a measured threshold: far looser than that arithmetic
// noise, far tighter than the 4 decimals any measurement is reported with. How many
// numbers needed it, and the largest relative difference, are reported.
export const RELATIVE_TOLERANCE = 1e-12;

export interface Comparison {
  /** Values that differ beyond the tolerance, with their path. */
  differences: string[];
  /** Floats equal only to within the tolerance, and the largest relative difference. */
  rounding: number;
  largestRelative: number;
  /** Leaf values compared. */
  compared: number;
}

export function relative(a: number, b: number): number {
  return Math.abs(a - b) / Math.max(Math.abs(a), Math.abs(b));
}

export function compare(expected: unknown, got: unknown): Comparison {
  const out: Comparison = { differences: [], rounding: 0, largestRelative: 0, compared: 0 };
  const show = (v: unknown) => JSON.stringify(v)?.slice(0, 80);
  const walk = (a: unknown, b: unknown, path: string): void => {
    if (typeof a === "number" && typeof b === "number") {
      out.compared++;
      if (a === b) return;
      const r = relative(a, b);
      if (Number.isFinite(r) && r <= RELATIVE_TOLERANCE) {
        out.rounding++;
        out.largestRelative = Math.max(out.largestRelative, r);
        return;
      }
      out.differences.push(`${path}: ${a} → ${b}`);
      return;
    }
    if (Array.isArray(a) && Array.isArray(b)) {
      if (a.length !== b.length) out.differences.push(`${path}: ${a.length} items → ${b.length}`);
      a.slice(0, b.length).forEach((v, i) => walk(v, b[i], `${path}[${i}]`));
      return;
    }
    if (
      a &&
      b &&
      typeof a === "object" &&
      typeof b === "object" &&
      !Array.isArray(a) &&
      !Array.isArray(b)
    ) {
      const ra = a as Record<string, unknown>;
      const rb = b as Record<string, unknown>;
      for (const k of [...new Set([...Object.keys(ra), ...Object.keys(rb)])].sort()) {
        if (!(k in ra) || !(k in rb))
          out.differences.push(`${path}/${k}: ${show(ra[k])} → ${show(rb[k])}`);
        else walk(ra[k], rb[k], `${path}/${k}`);
      }
      return;
    }
    out.compared++;
    if (a !== b) out.differences.push(`${path}: ${show(a)} → ${show(b)}`);
  };
  walk(expected, got, "");
  return out;
}
