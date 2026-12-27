// Package the engine's Python code for the browser: public/engine/wardrobe_lab.zip.
//
//   node scripts/build-engine.mjs
//
// The same files the server runs (the whole backend/wardrobe_lab package: the analysis,
// the styling rules, the local API with its database migrations, and the browser glue),
// byte for byte. The zip is deterministic (sorted names, fixed dates), and manifest.json
// records its SHA-256, the Pyodide packages to load and the PyPI wheels with their
// SHA-256, so the worker loads exactly what was tested.
import { createHash } from "node:crypto";
import { mkdirSync, readdirSync, readFileSync, statSync, writeFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";
import { zipSync } from "fflate";
import { PACKAGES, WHEELS } from "./engine-packages.mjs";

const here = dirname(fileURLToPath(import.meta.url));
const backend = join(here, "..", "..", "backend");
const pkg = join(backend, "wardrobe_lab");
const out = join(here, "..", "public", "engine");

function walk(path) {
  if (statSync(path).isDirectory()) {
    return readdirSync(path)
      .filter((n) => n !== "__pycache__")
      .flatMap((n) => walk(join(path, n)));
  }
  return /\.(py|yaml|mako)$/.test(path) ? [path] : [];
}

const files = walk(pkg)
  .map((p) => relative(pkg, p).split("\\").join("/"))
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
      wheels: WHEELS.map(({ file, sha256 }) => ({ file, sha256 })),
    },
    null,
    1,
  ) + "\n",
);
console.log(
  `Engine ${version}: ${files.length} files, ${(zip.length / 1024).toFixed(0)} KB, sha256 ${sha256.slice(0, 12)}`,
);
