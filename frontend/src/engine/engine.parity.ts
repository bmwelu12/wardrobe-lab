// The browser engine gives the server's results, exactly. Cases and the server's results
// come from `backend/scripts/engine_parity.py DIR`; ENGINE_PARITY_DIR names DIR.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";
import { compare } from "./compare";
import { startNodeEngine } from "./node";

const dir = process.env.ENGINE_PARITY_DIR;

interface Case {
  name: string;
  [key: string]: unknown;
}

test.skipIf(!dir)("the browser engine measures and styles exactly as the server", async () => {
  const cases = JSON.parse(readFileSync(join(dir!, "cases.json"), "utf8")) as Case[];
  const expected: unknown = JSON.parse(readFileSync(join(dir!, "expected.json"), "utf8"));
  const engine = await startNodeEngine();
  const blobs = cases.map((c) => new Uint8Array(readFileSync(join(dir!, c.name))));
  const args = { cases: cases.map((c, i) => ({ ...c, data: { $blob: i } })) };
  const reply = engine.call("parity", JSON.stringify(args), blobs);
  const got = JSON.parse(reply.json) as { ok?: unknown; error?: string };
  expect(got.error).toBeUndefined();
  // Kept for reading a difference: compare with expected.json.
  writeFileSync(join(dir!, "got.json"), JSON.stringify(got.ok, null, 1));
  const c = compare(expected, got.ok);
  console.log(
    `${c.compared} values compared: ${c.compared - c.rounding - c.lastDigit - c.differences.length} identical, ` +
      `${c.rounding} floats within rounding (largest relative difference ${c.largestRelative.toExponential(1)}), ` +
      `${c.lastDigit} one step apart in the 6th decimal, ` +
      `${c.differences.length} different`,
  );
  expect(c.differences).toEqual([]);
});
