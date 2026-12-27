// Put the Python runtime for the browser engine in public/engine/pyodide/.
//
//   node scripts/fetch-pyodide.mjs
//
// Downloads the official Pyodide release from GitHub once (cached in
// ~/.cache/wardrobe-lab, about 340 MB), checks its SHA-256, and extracts only the
// runtime and the packages the engine imports (with their dependencies, read from
// Pyodide's own lock file), and the pinned PyPI wheels the local API needs that Pyodide
// does not ship (public/engine/wheels/, each checked against its SHA-256). The version
// must equal the pyodide npm package's, whose loader the worker imports. Nothing here is
// committed (.gitignore).
import { createHash } from "node:crypto";
import { execFileSync } from "node:child_process";
import {
  copyFileSync,
  createReadStream,
  createWriteStream,
  existsSync,
  mkdirSync,
  readFileSync,
  renameSync,
  rmSync,
} from "node:fs";
import { homedir } from "node:os";
import { basename, dirname, join } from "node:path";
import { pipeline } from "node:stream/promises";
import { fileURLToPath } from "node:url";
import { PACKAGES, WHEELS } from "./engine-packages.mjs";

const VERSION = "314.0.8";
const SHA256 = "ce4ac9b450c22b1cee278ddda7c12ee5b83acb1f967d0675fff189be6739e574";
const URL_ = `https://github.com/pyodide/pyodide/releases/download/${VERSION}/pyodide-${VERSION}.tar.bz2`;
const CORE = [
  "pyodide.mjs",
  "pyodide.asm.mjs",
  "pyodide.asm.wasm",
  "python_stdlib.zip",
  "pyodide-lock.json",
];

const here = dirname(fileURLToPath(import.meta.url));
const out = join(here, "..", "public", "engine", "pyodide");
const cacheDir = join(process.env.XDG_CACHE_HOME || join(homedir(), ".cache"), "wardrobe-lab");
const archive = join(cacheDir, `pyodide-${VERSION}.tar.bz2`);

const npmVersion = JSON.parse(
  readFileSync(join(here, "..", "node_modules", "pyodide", "package.json"), "utf8"),
).version;
if (npmVersion !== VERSION)
  throw new Error(`pyodide npm package is ${npmVersion}, the runtime here is ${VERSION}`);

async function sha256(path) {
  const h = createHash("sha256");
  await pipeline(createReadStream(path), h);
  return h.digest("hex");
}

if (!existsSync(archive) || (await sha256(archive)) !== SHA256) {
  mkdirSync(cacheDir, { recursive: true });
  console.log(`Downloading Pyodide ${VERSION} (once) …`);
  const res = await fetch(URL_);
  if (!res.ok) throw new Error(`${URL_}: HTTP ${res.status}`);
  await pipeline(res.body, createWriteStream(`${archive}.part`));
  const got = await sha256(`${archive}.part`);
  if (got !== SHA256) throw new Error(`Pyodide archive SHA-256 ${got}, expected ${SHA256}`);
  renameSync(`${archive}.part`, archive);
}

const tmp = join(cacheDir, `extract-${process.pid}`);
rmSync(tmp, { recursive: true, force: true });
mkdirSync(tmp, { recursive: true });
const tar = (members) =>
  execFileSync("tar", ["-xjf", archive, "-C", tmp, ...members.map((m) => `pyodide/${m}`)]);
tar(["pyodide-lock.json"]);
const lock = JSON.parse(readFileSync(join(tmp, "pyodide", "pyodide-lock.json"), "utf8"));
const norm = (s) => s.toLowerCase().replace(/[-_.]+/g, "-");
const byName = new Map(Object.keys(lock.packages).map((k) => [norm(k), k]));
const need = new Set();
const stack = [...PACKAGES];
while (stack.length) {
  const key = byName.get(norm(stack.pop()));
  if (!key) throw new Error("package missing from the Pyodide lock file");
  if (need.has(key)) continue;
  need.add(key);
  stack.push(...(lock.packages[key].depends ?? []));
}
const wheels = [...need].sort().map((k) => lock.packages[k].file_name);
tar([...CORE, ...wheels]);
rmSync(out, { recursive: true, force: true });
mkdirSync(dirname(out), { recursive: true });
renameSync(join(tmp, "pyodide"), out);
rmSync(tmp, { recursive: true, force: true });
console.log(`Pyodide ${VERSION}: runtime and ${wheels.length} packages in public/engine/pyodide`);

// The PyPI wheels: downloaded once into the cache, checked, copied beside the runtime.
const wheelsOut = join(dirname(out), "wheels");
rmSync(wheelsOut, { recursive: true, force: true });
mkdirSync(wheelsOut, { recursive: true });
for (const w of WHEELS) {
  if (basename(new URL(w.url).pathname) !== w.file) throw new Error(`${w.file}: URL mismatch`);
  const cached = join(cacheDir, w.file);
  if (!existsSync(cached) || (await sha256(cached)) !== w.sha256) {
    const res = await fetch(w.url);
    if (!res.ok) throw new Error(`${w.url}: HTTP ${res.status}`);
    await pipeline(res.body, createWriteStream(`${cached}.part`));
    const got = await sha256(`${cached}.part`);
    if (got !== w.sha256) throw new Error(`${w.file}: SHA-256 ${got}, expected ${w.sha256}`);
    renameSync(`${cached}.part`, cached);
  }
  copyFileSync(cached, join(wheelsOut, w.file));
}
console.log(`PyPI: ${WHEELS.length} wheels in public/engine/wheels`);
