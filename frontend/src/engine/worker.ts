// The engine's worker: Python, the analysis and (in the web app) the whole local API run
// here, off the page's thread, so the page stays responsive while a photograph is
// measured. Everything it loads comes from this site (public/engine and the bundled
// codecs); nothing is sent anywhere. The web app's data folder lives in the browser's
// own storage (IndexedDB), saved after every change.
/// <reference lib="webworker" />
import jpegWasm from "@jsquash/jpeg/codec/dec/mozjpeg_dec.wasm?url";
import lcmsWasm from "lcms-wasm/dist/lcms.wasm?url";
import { createCodecs } from "./codecs";
import { BackupRejected, startEngine, type Engine, type LocalApi } from "./core";
import type { FromWorker, HttpReply, HttpRequest, Saving, ToWorker } from "./protocol";

declare const self: DedicatedWorkerGlobalScope;

interface Manifest {
  version: string;
  engine: { file: string; sha256: string };
  packages: string[];
  wheels: Array<{ file: string; sha256: string }>;
}

const DATA = "/data";
const post = (m: FromWorker, transfer: Transferable[] = []) => self.postMessage(m, transfer);
let engine: Engine | undefined;
let api: LocalApi | undefined;
let apiReady: (value: LocalApi) => void;
const apiStarted = new Promise<LocalApi>((resolve) => (apiReady = resolve));

async function sha256(data: Uint8Array): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", data as Uint8Array<ArrayBuffer>);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function fetchOk(url: string): Promise<Response> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return res;
}

async function fetchChecked(url: string, expected: string): Promise<Uint8Array> {
  const data = new Uint8Array(await (await fetchOk(url)).arrayBuffer());
  if ((await sha256(data)) !== expected) throw new Error(`${url} does not match its manifest`);
  return data;
}

// --- saving the data folder to the browser's storage -------------------------------------

let changed = false;
let syncing: Promise<void> | null = null;

function syncfs(populate: boolean): Promise<void> {
  return new Promise((resolve, reject) =>
    engine!.fs.syncfs(populate, (err: unknown) => (err ? reject(err) : resolve())),
  );
}

function storage(state: Saving, message?: string) {
  post({ kind: "storage", state, message });
}

/** Save the data folder when something changed and nothing is running; one save at a
 *  time, repeated while changes keep arriving. */
function save(): void {
  if (!changed || syncing || api?.busy()) return;
  changed = false;
  storage("saving");
  syncing = syncfs(false)
    .then(() => storage("saved"))
    .catch((err: unknown) => {
      changed = true;
      storage("failed", String(err));
    })
    .finally(() => {
      syncing = null;
      if (changed) save();
    });
}

// --- start ---------------------------------------------------------------------------------

async function start(base: string, withApi: boolean): Promise<void> {
  post({ kind: "stage", stage: "download" });
  const manifest = (await (await fetchOk(`${base}engine/manifest.json`)).json()) as Manifest;
  const zip = await fetchChecked(`${base}engine/${manifest.engine.file}`, manifest.engine.sha256);
  const wheels = await Promise.all(
    manifest.wheels.map((w) => fetchChecked(`${base}engine/wheels/${w.file}`, w.sha256)),
  );
  const codecs = await createCodecs({
    jpeg: await WebAssembly.compileStreaming(fetchOk(jpegWasm)),
    lcms: await WebAssembly.compileStreaming(fetchOk(lcmsWasm)),
  });
  engine = await startEngine(
    {
      indexURL: new URL(`${base}engine/pyodide/`, self.location.href).href,
      engineZip: zip,
      packages: manifest.packages,
      wheels,
      codecs,
    },
    (stage) => post({ kind: "stage", stage }),
  );
  if (withApi) {
    post({ kind: "stage", stage: "storage" });
    engine.fs.mkdirTree(DATA);
    engine.fs.mount(engine.fs.filesystems.IDBFS, {}, DATA);
    await syncfs(true);
    api = engine.startApi(DATA, save);
    apiReady(api);
  }
  post({ kind: "ready", version: manifest.version });
}

// --- requests --------------------------------------------------------------------------------

async function http(request: HttpRequest, port: MessagePort): Promise<void> {
  const reply = (m: HttpReply, transfer: Transferable[] = []) => port.postMessage(m, transfer);
  try {
    const local = await apiStarted;
    const method = request.method.toUpperCase();
    if (method !== "GET" && method !== "HEAD") changed = true;
    const r = await local.handle(
      method,
      request.path,
      request.query,
      request.headers,
      request.body,
    );
    reply(r, [r.body.buffer as ArrayBuffer]);
  } catch (err: unknown) {
    reply({ error: String(err) });
  } finally {
    port.close();
  }
}

async function data(id: number, op: "backup" | "restore" | "erase", body?: Uint8Array) {
  try {
    const local = await apiStarted;
    if (op === "backup") {
      const zip = local.backup();
      post({ kind: "data-reply", id, body: zip }, [zip.buffer as ArrayBuffer]);
      return;
    }
    if (op === "restore") local.restore(body!);
    else local.erase();
    changed = true;
    save();
    post({ kind: "data-reply", id });
  } catch (err: unknown) {
    post({
      kind: "data-reply",
      id,
      error: err instanceof Error ? err.message : String(err),
      rejected: err instanceof BackupRejected,
    });
  }
}

self.onmessage = (e: MessageEvent<ToWorker>) => {
  const m = e.data;
  if (m.kind === "start") {
    start(m.base, m.api).catch((err: unknown) => post({ kind: "failed", message: String(err) }));
    return;
  }
  if (m.kind === "http") {
    void http(m.request, e.ports[0]!);
    return;
  }
  if (m.kind === "data") {
    void data(m.id, m.op, m.body);
    return;
  }
  if (!engine) {
    post({ kind: "crashed", id: m.id, message: "the engine has not started" });
    return;
  }
  try {
    const r = engine.call(m.name, m.argsJson, m.blobs);
    post(
      { kind: "reply", id: m.id, json: r.json, blobs: r.blobs },
      r.blobs.map((b) => b.buffer as ArrayBuffer),
    );
  } catch (err: unknown) {
    post({ kind: "crashed", id: m.id, message: String(err) });
  }
};
