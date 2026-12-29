// The web app end to end in Chromium, through its interface, as a visitor would use it:
//
//   WEB_E2E_DIR=DIR node scripts/web-e2e.mjs        (after `npm run engine` and `build:web`)
//
// DIR holds piece_1.png … piece_5.png (backend/scripts/api_parity.py writes them; synthetic,
// never a real photograph). Serves dist-web on loopback, starts the app, then switches the
// browser OFFLINE: uploading, review, measurement, Discover and Style must all work with no
// network, which shows nothing is uploaded. Then, back online, a reload keeps the wardrobe
// (the browser's storage), and a backup restores it after everything was deleted. Fails if
// any request goes anywhere but this site. WEB_E2E_SHOTS=DIR saves a screenshot per step.
import { readdirSync, readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { join } from "node:path";
import { chromium } from "playwright";
import { preview } from "vite";

const dir = process.env.WEB_E2E_DIR;
if (!dir) throw new Error("set WEB_E2E_DIR (backend/scripts/api_parity.py writes the pieces)");
const shots = process.env.WEB_E2E_SHOTS;
const AXE = readFileSync(createRequire(import.meta.url).resolve("axe-core/axe.min.js"), "utf8");
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];

const PIECES = [
  { name: "Leopard coat", type: "Clothing", category: "coat", print: "Leopard" },
  { name: "Zebra scarf", type: "Accessory", category: "scarf", print: "Zebra" },
  { name: "Leopard tote", type: "Bag", category: "tote", print: "Leopard" },
  { name: "Grey leopard dress", type: "Clothing", category: "dress", print: "Leopard" },
  { name: "Black knit", type: "Clothing", category: "knitwear", print: "No print" },
];

const server = await preview({
  configFile: "vite.config.ts",
  mode: "web",
  preview: { port: 4191, strictPort: true },
  logLevel: "warn",
});
const origin = "http://127.0.0.1:4191";
const browser = await chromium.launch();
const t0 = performance.now();
const seconds = () => ((performance.now() - t0) / 1000).toFixed(1);
let failed = true;
let page;
try {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const outside = [];
  context.on("request", (r) => {
    if (!r.url().startsWith(origin)) outside.push(r.url());
  });
  page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));
  const step = async (name) => {
    console.log(`${seconds()} s  ${name}`);
    if (shots) await page.screenshot({ path: join(shots, `${name}.png`), fullPage: true });
  };
  const masthead = (n) =>
    page.getByText(n === 0 ? /no specimens yet/i : new RegExp(`N = ${n} specimens`, "i"));
  const steps = page.getByRole("navigation", { name: "Experiment 001 steps" });
  // Every image on the page loaded (they all come from the local API, through the service
  // worker), none broken.
  const imagesLoaded = async () => {
    await page.waitForFunction(() => [...document.images].every((i) => i.complete), null, {
      timeout: 120_000,
    });
    const broken = await page.evaluate(() =>
      [...document.images].filter((i) => i.naturalWidth === 0).map((i) => i.src),
    );
    if (broken.length) throw new Error(`images that did not load: ${broken.join(", ")}`);
    return page.evaluate(() => document.images.length);
  };

  await page.goto(`${origin}/`);
  await steps.waitFor({ timeout: 300_000 });
  await step("01-started");
  await context.setOffline(true);

  // Upload: five photographs at once, then what each piece is.
  await page.goto(`${origin}/#/upload`);
  const files = readdirSync(dir)
    .filter((f) => /^piece_\d\.png$/.test(f))
    .sort()
    .map((f) => join(dir, f));
  if (files.length !== 5) throw new Error(`${dir} must hold piece_1.png … piece_5.png`);
  await page.locator('input[type="file"]').first().setInputFiles(files);
  await page.getByText("5 added", { exact: false }).waitFor({ timeout: 300_000 });
  const articles = page.locator("article");
  await articles.nth(4).waitFor();
  for (const [i, p] of PIECES.entries()) {
    const a = articles.nth(i);
    await a.getByLabel("Name (optional)").fill(p.name);
    await a.getByRole("button", { name: p.type, exact: true }).click();
    await a.getByLabel("Category (optional)").fill(p.category);
    await a.getByRole("button", { name: p.print, exact: true }).click();
    await a.getByRole("button", { name: p.print, exact: true, pressed: true }).waitFor();
  }
  await page.getByText(/still need a type/).waitFor({ state: "detached", timeout: 60_000 });
  await step("02-upload");

  // Analyse: confirm each automatic cut-out, which measures it.
  await page.goto(`${origin}/#/analyse`);
  const confirm = page.getByRole("button", { name: "Yes, confirm and measure" });
  await confirm.first().waitFor({ timeout: 120_000 });
  for (let left = await confirm.count(); left > 0; left = await confirm.count()) {
    await confirm.first().click();
    await page.waitForFunction(
      (n) =>
        [...document.querySelectorAll("button")].filter(
          (b) => b.textContent === "Yes, confirm and measure",
        ).length < n,
      left,
      { timeout: 300_000 },
    );
  }
  await page.getByText(/5 of 5 measured/i).waitFor({ timeout: 300_000 });
  await step("03-analyse");

  // Discover and Style, from the measurements.
  await page.goto(`${origin}/#/discover`);
  await page
    .getByRole("heading", { name: /colour palette/i })
    .first()
    .waitFor({ timeout: 120_000 });
  await page.locator('img[src^="/api/guide/swatch/"]').first().waitFor({ timeout: 60_000 });
  console.log(`         Discover: ${await imagesLoaded()} images`);
  await step("04-discover");
  await page.goto(`${origin}/#/style`);
  await page
    .getByRole("heading", { name: /outfit/i })
    .first()
    .waitFor({ timeout: 120_000 });
  console.log(`         Style: ${await imagesLoaded()} images`);
  await step("05-style");

  // The web app's own pages pass the same accessibility rules as the local app (make a11y).
  for (const route of ["/", "/data", "/outfits/rules"]) {
    await page.goto(`${origin}/#${route}`);
    await steps.waitFor();
    await page.waitForTimeout(800);
    await page.addScriptTag({ content: AXE });
    const result = await page.evaluate(
      (tags) => window.axe.run(document, { runOnly: { type: "tag", values: tags } }),
      TAGS,
    );
    const v = result.violations.map((x) => `${x.id}: ${x.help} (${x.nodes.length}×)`);
    if (v.length) throw new Error(`accessibility on #${route}: ${v.join("; ")}`);
    console.log(`         #${route}: axe ${result.passes.length} rules passed, none violated`);
  }

  // Back online: a reload keeps everything (the browser's storage).
  await page.getByText(/everything is saved/i).waitFor({ timeout: 60_000 });
  await context.setOffline(false);
  await page.reload();
  await steps.waitFor({ timeout: 300_000 });
  await masthead(5).waitFor({ timeout: 60_000 });
  await page.getByText(/5 colour-measured/i).waitFor({ timeout: 60_000 });
  await step("06-reloaded");

  // Backup, delete everything, restore.
  await page.goto(`${origin}/#/data`);
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    page.getByRole("button", { name: "Download a backup" }).click(),
  ]);
  const backup = await download.path();
  await page.getByRole("button", { name: "Delete everything in this browser" }).click();
  await page.getByRole("button", { name: "Delete permanently" }).click();
  await masthead(0).waitFor({ timeout: 60_000 });
  await page.goto(`${origin}/#/data`);
  await page.getByLabel("Choose a backup file").setInputFiles(backup);
  await page.getByRole("button", { name: "Replace and restore" }).click();
  await masthead(5).waitFor({ timeout: 120_000 });
  await page.getByText(/5 colour-measured/i).waitFor({ timeout: 60_000 });
  await step("07-restored");

  if (errors.length) throw new Error(`page errors: ${errors.join(" | ")}`);
  if (outside.length) throw new Error(`requests left this site: ${outside.join(", ")}`);
  console.log(`Web app: the four steps, reload, backup and restore work in ${seconds()} s;`);
  console.log("offline from start-up to Style; no request went anywhere but this site.");
  failed = false;
} catch (err) {
  if (shots && page) await page.screenshot({ path: join(shots, "failed.png"), fullPage: true });
  throw err;
} finally {
  await browser.close();
  await server.close();
  if (failed) process.exitCode = 1;
}
