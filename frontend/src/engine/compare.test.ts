import { describe, expect, it } from "vitest";
import { compare, oneLastDigitApart, relative } from "./compare";

describe("comparing the browser engine's results with the server's", () => {
  it("accepts identical results and floats that differ only in their last digits", () => {
    const c = compare({ a: [1, "x", 2035985031.816812] }, { a: [1, "x", 2035985031.81681] });
    expect(c.differences).toEqual([]);
    expect(c.rounding).toBe(1);
    expect(c.largestRelative).toBeLessThan(1e-14);
  });

  it("accepts a value rounded to 6 decimals that fell on the other side of a boundary", () => {
    const c = compare({ p: [200488.6248, 0.5] }, { p: [200488.624799, 0.500001] });
    expect(c.differences).toEqual([]);
    expect(c.lastDigit).toBe(2);
    expect(oneLastDigitApart(0.1234, 0.1235)).toBe(false); // a 4-decimal measurement
    expect(oneLastDigitApart(0.500001, 0.500003)).toBe(false); // two steps
    expect(oneLastDigitApart(1e-7, 2e-7)).toBe(false);
  });

  it("reports any other difference with its path", () => {
    const c = compare(
      { hex: "#30261D", k: 3, v: [0.1234], m: { a: 1 } },
      { hex: "#30251D", k: 3, v: [0.1235], m: {} },
    );
    expect(c.differences).toEqual([
      '/hex: "#30261D" → "#30251D"',
      "/m/a: 1 → undefined",
      "/v[0]: 0.1234 → 0.1235",
    ]);
  });

  it("measures relative difference against the larger value", () => {
    const r = relative(1, 1 + 1e-12);
    expect(r).toBeGreaterThan(0.999e-12);
    expect(r).toBeLessThan(1.001e-12);
    expect(relative(-2, 2)).toBe(2); // |−2 − 2| ÷ 2
  });
});
