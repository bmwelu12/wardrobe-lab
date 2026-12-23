// Accessibility check (`make a11y`): axe-core (WCAG 2.1 A and AA) and a keyboard pass on
// every page, in Chromium, against the synthetic collection (no real photographs).
//
// It seeds a fresh data folder, starts the API and the app on loopback, visits each page,
// and fails if axe reports any violation, if a page has nothing reachable by Tab, if
// focus gets trapped, or if a focused control shows no visible focus indicator.
//
//   npm run a11y                     seed + start servers + check
//   A11Y_DATA=/path npm run a11y     use an existing data folder (read-only use)
//   A11Y_SHOTS=/dir                  also save a screenshot of each page

import { spawn, spawnSync } from "node:child_process";
import { existsSync, mkdirSync, readFileSync, rmSync } from "node:fs";
import { createRequire } from "node:module";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright";

const require = createRequire(import.meta.url);
const here = path.dirname(fileURLToPath(import.meta.url));
const front = path.resolve(here, "..");
const root = path.resolve(front, "..");
const backend = path.join(root, "backend");
const py = path.join(backend, ".venv", "bin", "python");
const API = "http://127.0.0.1:8000";
const APP = "http://127.0.0.1:5173";
const AXE = readFileSync(require.resolve("axe-core/axe.min.js"), "utf8");
const TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"];
const MAX_TABS = 120;

const PAGES = [
  ["Overview", "/"],
  ["Upload", "/upload"],
  ["Analyse", "/analyse"],
  ["Discover", "/discover"],
  ["Style", "/style"],
  ["Archive", "/archive"],
  ["Specimens index", "/specimens"],
  ["Specimen", "/specimens/1"],
  ["Findings", "/findings"],
  ["Similarity", "/similarity"],
  ["Comparison", "/similarity/compare/1/2"],
  ["Outfits", "/outfits"],
  ["Rules editor", "/outfits/rules"],
  ["Studio", "/studio"],
  ["Sessions", "/sessions"],
  ["Methods", "/methods"],
  ["Style sheet", "/style-sheet"],
];

const children = [];
function start(cmd, args, opts) {
  const child = spawn(cmd, args, { stdio: ["ignore", "pipe", "pipe"], ...opts });
  let log = "";
  child.stdout.on("data", (d) => (log += d));
  child.stderr.on("data", (d) => (log += d));
  child.log = () => log;
  children.push(child);
  return child;
}
function stopAll() {
  for (const c of children) if (c.exitCode === null) c.kill("SIGTERM");
}
process.on("exit", stopAll);
process.on("SIGINT", () => process.exit(130));

async function waitFor(url, child, seconds = 60) {
  for (let i = 0; i < seconds * 4; i++) {
    if (child.exitCode !== null) throw new Error(`${url}: server exited\n${child.log()}`);
    try {
      if ((await fetch(url)).ok) return;
    } catch {
      /* not up yet */
    }
    await new Promise((r) => setTimeout(r, 250));
  }
  throw new Error(`${url} did not start\n${child.log()}`);
}

async function free(url) {
  try {
    await fetch(url);
    return false;
  } catch {
    return true;
  }
}

function seed() {
  const dir = path.join(root, ".fixtures-data-a11y");
  rmSync(dir, { recursive: true, force: true });
  const r = spawnSync(py, ["scripts/seed_fixtures.py", dir], { cwd: backend, stdio: "inherit" });
  if (r.status !== 0) throw new Error("seeding the synthetic collection failed");
  return dir;
}

/** Tab through the page; report what was reachable and any focus without a visible ring. */
async function keyboard(page) {
  await page.evaluate(() => {
    (document.activeElement ?? document.body).blur?.();
    window.scrollTo(0, 0);
  });
  await page.mouse.click(1, 1);
  const seen = [];
  const invisible = [];
  let repeats = 0;
  for (let i = 0; i < MAX_TABS; i++) {
    await page.keyboard.press("Tab");
    const f = await page.evaluate(() => {
      const el = document.activeElement;
      if (!el || el === document.body) return null;
      const cs = getComputedStyle(el);
      const ring =
        (cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0) ||
        (cs.boxShadow && cs.boxShadow !== "none");
      const name =
        el.getAttribute("aria-label") ||
        el.textContent?.trim().slice(0, 40) ||
        el.getAttribute("name") ||
        el.getAttribute("type") ||
        "";
      if (!el.dataset.a11yId) el.dataset.a11yId = String(Math.random()).slice(2);
      return { id: el.dataset.a11yId, tag: el.tagName.toLowerCase(), name, ring };
    });
    if (!f) break; // focus left the document: the cycle is complete
    // Date and time inputs keep focus while Tab moves between their own fields.
    if (seen.length && f.id === seen[seen.length - 1].id && ++repeats < 6) continue;
    repeats = 0;
    if (seen.length && f.id === seen[0].id) break; // wrapped round
    if (seen.some((s) => s.id === f.id)) {
      return { reachable: seen.length, trapped: `${f.tag} “${f.name}”`, invisible };
    }
    seen.push(f);
    if (!f.ring) invisible.push(`${f.tag} “${f.name}”`);
  }
  return { reachable: seen.length, trapped: null, invisible };
}

async function main() {
  const data = process.env.A11Y_DATA || seed();
  if (!existsSync(path.join(data, "lab.sqlite3"))) throw new Error(`no data in ${data}`);
  if (!(await free(API)) || !(await free(APP))) {
    throw new Error("ports 8000 or 5173 are in use: stop `make dev` first");
  }
  const api = start(py, ["-m", "wardrobe_lab.main"], {
    cwd: backend,
    env: { ...process.env, WARDROBE_LAB_DATA_DIR: data },
  });
  await waitFor(`${API}/api/health`, api);
  const app = start(path.join(front, "node_modules", ".bin", "vite"), ["--strictPort"], {
    cwd: front,
  });
  await waitFor(APP, app);

  const shots = process.env.A11Y_SHOTS;
  if (shots) mkdirSync(shots, { recursive: true });
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } });
  const external = [];
  page.on("request", (r) => {
    const u = new URL(r.url());
    if (u.protocol.startsWith("http") && !["127.0.0.1", "localhost"].includes(u.hostname)) {
      external.push(r.url());
    }
  });
  const errors = [];
  page.on("pageerror", (e) => errors.push(String(e)));

  let failed = 0;
  for (const [label, route] of PAGES) {
    await page.goto(APP + route, { waitUntil: "networkidle" });
    await page.waitForTimeout(600);
    await page.addScriptTag({ content: AXE });
    const result = await page.evaluate(
      (tags) => window.axe.run(document, { runOnly: { type: "tag", values: tags } }),
      TAGS,
    );
    const kb = await keyboard(page);
    if (shots)
      await page.screenshot({
        path: path.join(shots, `${route.replace(/\W+/g, "_") || "root"}.png`),
      });
    const problems = [];
    for (const v of result.violations) {
      const where = v.nodes
        .slice(0, 3)
        .map((n) => n.target.join(" "))
        .join("; ");
      problems.push(`axe ${v.id} (${v.impact}, ${v.nodes.length}×): ${v.help} — ${where}`);
    }
    if (kb.reachable === 0) problems.push("keyboard: nothing reachable with Tab");
    if (kb.trapped) problems.push(`keyboard: focus trapped at ${kb.trapped}`);
    for (const el of kb.invisible.slice(0, 5)) problems.push(`keyboard: no visible focus on ${el}`);
    const head = `${problems.length ? "✗" : "✓"} ${label.padEnd(16)} ${route.padEnd(24)}`;
    console.log(
      `${head} axe: ${result.passes.length} rules passed, ${result.violations.length} violated · ` +
        `Tab reaches ${kb.reachable} controls`,
    );
    for (const p of problems) console.log(`    ${p}`);
    if (problems.length) failed++;
  }
  await browser.close();
  if (external.length) {
    console.log(
      `✗ ${external.length} requests left the machine: ${external.slice(0, 3).join(", ")}`,
    );
    failed++;
  }
  if (errors.length) {
    console.log(`✗ page errors: ${errors.slice(0, 3).join(" | ")}`);
    failed++;
  }
  console.log(
    failed
      ? `${failed} problem group(s) on ${PAGES.length} pages.`
      : `All ${PAGES.length} pages pass (WCAG 2.1 A/AA rules in axe-core, keyboard).`,
  );
  return failed ? 1 : 0;
}

main()
  .then((code) => {
    stopAll();
    process.exit(code);
  })
  .catch((e) => {
    console.error(e.message || e);
    stopAll();
    process.exit(2);
  });
