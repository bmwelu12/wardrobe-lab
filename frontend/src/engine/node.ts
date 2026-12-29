// The engine in Node, from the files `npm run engine` put in public/engine (parity check).
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { createCodecs } from "./codecs";
import { startEngine, type Engine } from "./core";

const here = dirname(fileURLToPath(import.meta.url));
const require = createRequire(import.meta.url);

export async function startNodeEngine(): Promise<Engine> {
  const pub = join(here, "..", "..", "public", "engine");
  const manifest = JSON.parse(readFileSync(join(pub, "manifest.json"), "utf8")) as {
    packages: string[];
    wheels: Array<{ file: string }>;
  };
  const wasm = (file: string) => WebAssembly.compile(readFileSync(file));
  const codecs = await createCodecs({
    jpeg: await wasm(require.resolve("@jsquash/jpeg/codec/dec/mozjpeg_dec.wasm")),
    lcms: await wasm(require.resolve("lcms-wasm/dist/lcms.wasm")),
  });
  return startEngine({
    indexURL: join(pub, "pyodide") + "/",
    engineZip: new Uint8Array(readFileSync(join(pub, "wardrobe_lab.zip"))),
    packages: manifest.packages,
    wheels: manifest.wheels.map((w) => new Uint8Array(readFileSync(join(pub, "wheels", w.file)))),
    codecs,
  });
}
