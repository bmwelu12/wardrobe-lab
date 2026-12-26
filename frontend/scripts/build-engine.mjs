// Package the engine's Python code for the browser: public/engine/wardrobe_lab.zip.
//
//   node scripts/build-engine.mjs
//
// The same files the server runs (backend/wardrobe_lab: analysis, styling, browser,
// vocab), byte for byte; nothing that needs a server or a database. The zip is
// deterministic (sorted names, fixed dates), and manifest.json records its SHA-256 and the
// Pyodide packages to load, so the worker loads exactly what was tested.
import { createHash } from "node:crypto";
import { mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { zipSync } from "fflate";
import { PACKAGES } from "./engine-packages.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const backend = join(here, "..", "..", "backend");
const pkg = join(backend, "wardrobe_lab");
const out = join(here, "..", "public", "engine");

const INCLUDE = ["__init__.py", "vocab.py", "analysis", "styling", "browser"];
// analysis/methods.py describes methods for the server's export and imports its services.
const EXCLUDE = new Set(["analysis/methods.py"]);

function walk(path) {
  if (statSync(path).isDirectory()) {
    return readdirSync(path)
      .filter((n) => n !== "__pycache__")
      .flatMap((n) => walk(join(path, n)));
  }
  return /\.(py|yaml)$/.test(path) ? [path] : [];
}

const files = INCLUDE.flatMap((n) => walk(join(pkg, n)))
  .map((p) => relative(pkg, p).split("\\").join("/"))
  .filter((p) => !EXCLUDE.has(p))
  .sort();
const entries = {};
for (const f of files)
  entries[`wardrobe_lab/${f}`] = [readFileSync(join(pkg, f)), { mtime: new Date(1980, 0, 1) }];
const zip = zipSync(entries, { level: 9 });
const version = /__version__ = "([^"]+)"/.exec(readFileSync(join(pkg, "__init__.py"), "utf8"))[1];
const sha256 = createHash("sha256").update(zip).digest("hex");
mkdirSync(out, { recursive: true });
writeFileSync(join(out, "wardrobe_lab.zip"), zip);
writeFileSync(
  join(out, "manifest.json"),
  JSON.stringify(
    {
      version,
      engine: { file: "wardrobe_lab.zip", sha256, files: files.length },
      packages: PACKAGES,
    },
    null,
    1,
  ) + "\n",
);
console.log(
  `Engine ${version}: ${files.length} files, ${(zip.length / 1024).toFixed(0)} KB, sha256 ${sha256.slice(0, 12)}`,
);
