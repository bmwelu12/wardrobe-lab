// Start the engine: the Python runtime (Pyodide), its packages, the engine's code
// (backend/wardrobe_lab, packaged by scripts/build-engine.mjs) and the two codecs. Used by
// the worker in the browser and by the parity checks in Node, so both run the same steps.
import { loadPyodide } from "pyodide";
import type { Codecs } from "./codecs";

export interface EngineAssets {
  /** Folder (URL in the browser, path in Node) holding the Pyodide runtime and wheels. */
  indexURL: string;
  /** public/engine/wardrobe_lab.zip */
  engineZip: Uint8Array;
  /** Pyodide packages to load (manifest.json). */
  packages: string[];
  /** Pure-Python wheels from PyPI (public/engine/wheels), already checked. */
  wheels: Uint8Array[];
  codecs: Codecs;
}

export interface Reply {
  json: string;
  blobs: Uint8Array[];
}

export interface HttpResponse {
  status: number;
  headers: Array<[string, string]>;
  body: Uint8Array;
}

/** The local API (wardrobe_lab.browser.server) running in the engine. */
export interface LocalApi {
  /** One request; resolves when the reply is sent (background work may go on). */
  handle(
    method: string,
    path: string,
    query: string,
    headers: Array<[string, string]>,
    body: Uint8Array,
  ): Promise<HttpResponse>;
  /** Whether a request or its background work is still running. */
  busy(): boolean;
  /** The visitor's data folder as one zip, and back. */
  backup(): Uint8Array;
  restore(zip: Uint8Array): void;
  erase(): void;
}

export interface Engine {
  /** wardrobe_lab.browser.rpc.call: a bridge function by name, JSON arguments in which
   *  {"$blob": i} stands for blobs[i]. */
  call(name: string, argsJson: string, blobs: Uint8Array[]): Reply;
  /** Run Python directly (the parity check only). */
  runPython(code: string): unknown;
  /** Start the local API on a data folder; `onSettled` runs whenever nothing is left
   *  running (the moment to save the folder). */
  startApi(dataDir: string, onSettled: () => void): LocalApi;
  /** Emscripten's file system, to mount the browser's storage on the data folder. */
  fs: PyodideFS;
}

export type PyodideFS = Awaited<ReturnType<typeof loadPyodide>>["FS"];

export type Stage = "runtime" | "packages" | "engine";

/** A file that is not a backup of the Lab; `message` is safe to show. */
export class BackupRejected extends Error {}

export async function startEngine(
  assets: EngineAssets,
  onStage?: (stage: Stage) => void,
): Promise<Engine> {
  onStage?.("runtime");
  const py = await loadPyodide({ indexURL: assets.indexURL, stdout: () => {}, stderr: () => {} });
  onStage?.("packages");
  await py.loadPackage(assets.packages, { messageCallback: () => {}, errorCallback: () => {} });
  onStage?.("engine");
  for (const w of assets.wheels) py.unpackArchive(w, "wheel");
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
    fs: py.FS,
    startApi(dataDir, onSettled) {
      const server = py.pyimport("wardrobe_lab.browser.server");
      server.on_settled = onSettled;
      server.start(dataDir);
      const bytes = (b: { toJs(): Uint8Array; destroy(): void }) => {
        const out = b.toJs();
        b.destroy();
        return out;
      };
      const rejected = (err: unknown) => {
        const m = String(err).match(/BackupRejected: (.*)/);
        return m ? new BackupRejected(m[1]) : err;
      };
      return {
        async handle(method, path, query, headers, body) {
          const r = await server.handle(method, path, query, headers, body);
          const out = r.toJs({ dict_converter: Object.fromEntries }) as {
            status: number;
            headers: Array<[string, string]>;
            body: Uint8Array;
          };
          r.destroy();
          return out;
        },
        busy: () => Boolean(server.busy()),
        backup: () => bytes(server.backup()),
        restore(zip) {
          try {
            server.restore(zip);
          } catch (err) {
            throw rejected(err);
          }
        },
        erase: () => server.erase(),
      };
    },
  };
}
