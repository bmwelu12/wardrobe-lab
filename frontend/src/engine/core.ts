// Start the engine: the Python runtime (Pyodide), its packages, the engine's code
// (backend/wardrobe_lab, packaged by scripts/build-engine.mjs) and the two codecs. Used by
// the worker in the browser and by the parity check in Node, so both run the same steps.
import { loadPyodide } from "pyodide";
import type { Codecs } from "./codecs";

export interface EngineAssets {
  /** Folder (URL in the browser, path in Node) holding the Pyodide runtime and wheels. */
  indexURL: string;
  /** public/engine/wardrobe_lab.zip */
  engineZip: Uint8Array;
  /** Pyodide packages to load (manifest.json). */
  packages: string[];
  codecs: Codecs;
}

export interface Reply {
  json: string;
  blobs: Uint8Array[];
}

export interface Engine {
  /** wardrobe_lab.browser.rpc.call: a bridge function by name, JSON arguments in which
   *  {"$blob": i} stands for blobs[i]. */
  call(name: string, argsJson: string, blobs: Uint8Array[]): Reply;
  /** Run Python directly (the parity check only). */
  runPython(code: string): unknown;
}

export type Stage = "runtime" | "packages" | "engine";

export async function startEngine(
  assets: EngineAssets,
  onStage?: (stage: Stage) => void,
): Promise<Engine> {
  onStage?.("runtime");
  const py = await loadPyodide({ indexURL: assets.indexURL, stdout: () => {}, stderr: () => {} });
  onStage?.("packages");
  await py.loadPackage(assets.packages, { messageCallback: () => {}, errorCallback: () => {} });
  onStage?.("engine");
  py.unpackArchive(assets.engineZip, "zip", { extractDir: "/lib/engine" });
  py.runPython('import sys\nif "/lib/engine" not in sys.path: sys.path.insert(0, "/lib/engine")');
  const codecs = py.pyimport("wardrobe_lab.browser.codecs");
  codecs.install_from_js(assets.codecs.decodeJpeg, assets.codecs.iccToSrgb);
  codecs.destroy();
  const rpc = py.pyimport("wardrobe_lab.browser.rpc");
  return {
    call(name, argsJson, blobs) {
      const [json, out] = rpc.call_js(name, argsJson, blobs) as [string, Uint8Array[]];
      return { json, blobs: out };
    },
    runPython: (code) => py.runPython(code),
  };
}
