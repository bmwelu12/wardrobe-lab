// Compare the browser engine's results with the server's.
//
// Everything must be equal, with two allowances for libraries that add numbers in a
// different order on different processors (NumPy's FFT, in the texture analyzer's power
// profile: differences near 1e-15 relative, between native SIMD builds as much as
// between native and WebAssembly):
// - two floats count as equal when they agree to 12 significant digits (relative
//   difference at most 1e-12);
// - two floats rounded to 6 decimals count as equal when they differ by exactly one step
//   in the 6th decimal (200488.624799 against 200488.6248): a value on a rounding
//   boundary goes either way for the slightest difference. 6 decimals are used only for
//   raw chart data (the power profile, colour histograms, correction gains); reported
//   measurements are rounded to 4 or 2 decimals and get no such allowance.
// Both are stated choices, not measured thresholds. How many numbers needed each, and
// the largest relative difference, are reported.
export const RELATIVE_TOLERANCE = 1e-12;
export const LAST_DIGIT_DECIMALS = 6;

export interface Comparison {
  /** Values that differ beyond the tolerance, with their path. */
  differences: string[];
  /** Floats equal only to within the tolerance, and the largest relative difference. */
  rounding: number;
  largestRelative: number;
  /** Rounded floats one step apart in their last decimal. */
  lastDigit: number;
  /** Leaf values compared. */
  compared: number;
}

export function relative(a: number, b: number): number {
  return Math.abs(a - b) / Math.max(Math.abs(a), Math.abs(b));
}

/** Decimals written in a number's shortest form (null in exponent form). */
export function decimals(x: number): number | null {
  const t = String(x);
  if (/e/i.test(t)) return null;
  const dot = t.indexOf(".");
  return dot < 0 ? 0 : t.length - dot - 1;
}

/** Whether two numbers rounded to 6 decimals differ by exactly one step in the 6th. */
export function oneLastDigitApart(a: number, b: number): boolean {
  const da = decimals(a);
  const db = decimals(b);
  if (da === null || db === null) return false;
  if (Math.max(da, db) !== LAST_DIGIT_DECIMALS) return false;
  const steps = Math.abs(a - b) * 10 ** LAST_DIGIT_DECIMALS;
  return Math.abs(steps - 1) < 1e-3; // doubles near 1e5 hold about 1e-11 absolute
}

export function compare(expected: unknown, got: unknown): Comparison {
  const out: Comparison = {
    differences: [],
    rounding: 0,
    largestRelative: 0,
    lastDigit: 0,
    compared: 0,
  };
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
      if (oneLastDigitApart(a, b)) {
        out.lastDigit++;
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
