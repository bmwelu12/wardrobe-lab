// The parity check in Chromium, through the app's worker:
//
//   ENGINE_PARITY_DIR=DIR node scripts/engine-parity-browser.mjs
//
// DIR comes from `backend/scripts/engine_parity.py DIR`; public/engine from `npm run
// engine`. Starts the Vite dev server on loopback, opens scripts/engine-check/ and fails
// on any difference (src/engine/compare.ts). Blocks every request that leaves loopback, so
// it also shows the engine needs nothing from the network.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { chromium } from "playwright";
import { createServer } from "vite";

const dir = process.env.ENGINE_PARITY_DIR;
if (!dir) throw new Error("set ENGINE_PARITY_DIR (backend/scripts/engine_parity.py writes it)");

const server = await createServer({
  configFile: "vite.config.ts",
  server: { port: 5191, strictPort: true },
  logLevel: "warn",
});
await server.listen();
const origin = "http://127.0.0.1:5191";
const browser = await chromium.launch();
let failed = true;
try {
  const page = await browser.newPage();
  const outside = [];
  await page.route("**/*", (route) => {
    const url = new URL(route.request().url());
    if (url.pathname.startsWith("/engine-parity/")) {
      return route.fulfill({
        body: readFileSync(
          join(dir, decodeURIComponent(url.pathname.slice("/engine-parity/".length))),
        ),
      });
    }
    if (url.hostname !== "127.0.0.1" && url.hostname !== "localhost") {
      outside.push(url.href);
      return route.abort();
    }
    return route.continue();
  });
  await page.goto(`${origin}/scripts/engine-check/`);
  await page.waitForFunction(() => window.parity !== undefined, null, {
    timeout: 30 * 60 * 1000,
    polling: 1000,
  });
  const r = await page.evaluate(() => window.parity);
  if (r.error) throw new Error(r.error);
  console.log(
    `Chromium: ${r.compared} values compared: ${r.compared - r.rounding - r.lastDigit - r.differences.length} identical, ` +
      `${r.rounding} floats within rounding (largest relative difference ${r.largestRelative.toExponential(1)}), ` +
      `${r.lastDigit} one step apart in the 6th decimal, ` +
      `${r.differences.length} different. Engine start ${r.startSeconds.toFixed(1)} s, total ${r.seconds.toFixed(1)} s.`,
  );
  for (const d of r.differences.slice(0, 40)) console.log("  " + d);
  if (outside.length)
    console.log("Requests outside this machine (blocked):\n  " + outside.join("\n  "));
  failed = r.differences.length > 0 || outside.length > 0;
} finally {
  await browser.close();
  await server.close();
}
process.exit(failed ? 1 : 0);
