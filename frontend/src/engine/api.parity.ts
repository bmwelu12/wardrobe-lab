// The web app's local API answers as the server does, request by request. Requests and
// the server's responses come from `backend/scripts/api_parity.py DIR`; API_PARITY_DIR
// names DIR.
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { expect, test } from "vitest";
import { compare } from "./compare";
import { startNodeEngine } from "./node";
import { replay, type ParityRequest } from "./replay";

const dir = process.env.API_PARITY_DIR;

test.skipIf(!dir)("the web app's local API answers the guided steps as the server", async () => {
  const requests = JSON.parse(readFileSync(join(dir!, "requests.json"), "utf8")) as ParityRequest[];
  const expected: unknown = JSON.parse(readFileSync(join(dir!, "expected.json"), "utf8"));
  const engine = await startNodeEngine();
  const api = engine.startApi("/data", () => {});
  const canon = engine.runPython(
    "from wardrobe_lab.browser.parity import canon_response_json\ncanon_response_json",
  ) as (status: number, headers: Array<[string, string]>, body: Uint8Array) => string;
  const t0 = performance.now();
  const got = await replay(requests, {
    body: async (file) => new Uint8Array(readFileSync(join(dir!, file))),
    send: (r, body) => {
      const [path = r.path, query = ""] = r.path.split("?");
      return api.handle(r.method, path, query, r.headers, body);
    },
    settle: async () => {
      while (api.busy()) await new Promise((resolve) => setTimeout(resolve, 10));
    },
    canon: async (res) => JSON.parse(canon(res.status, res.headers, res.body)) as unknown,
  });
  writeFileSync(join(dir!, "got.json"), JSON.stringify(got, null, 1));
  const c = compare(expected, got);
  console.log(
    `${requests.length} requests, ${c.compared} values compared: ` +
      `${c.compared - c.rounding - c.lastDigit - c.differences.length} identical, ` +
      `${c.rounding} floats within rounding (largest relative difference ${c.largestRelative.toExponential(1)}), ` +
      `${c.lastDigit} one step apart in the 6th decimal, ${c.differences.length} different. ` +
      `${((performance.now() - t0) / 1000).toFixed(1)} s.`,
  );
  for (const d of c.differences.slice(0, 40)) console.log("  " + d);
  expect(c.differences).toEqual([]);
});
