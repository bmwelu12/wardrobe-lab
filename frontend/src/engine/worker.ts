// The engine's worker: Python and the analysis run here, off the page's thread, so the
// page stays responsive while a photograph is measured. Everything it loads comes from
// this site (public/engine and the bundled codecs); nothing is sent anywhere.
/// <reference lib="webworker" />
import jpegWasm from "@jsquash/jpeg/codec/dec/mozjpeg_dec.wasm?url";
import lcmsWasm from "lcms-wasm/dist/lcms.wasm?url";
import { createCodecs } from "./codecs";
import { startEngine, type Engine } from "./core";
import type { FromWorker, ToWorker } from "./protocol";

declare const self: DedicatedWorkerGlobalScope;

interface Manifest {
  version: string;
  engine: { file: string; sha256: string };
  packages: string[];
}

const post = (m: FromWorker, transfer: Transferable[] = []) => self.postMessage(m, transfer);
let engine: Engine | undefined;

async function sha256(data: Uint8Array): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", data as Uint8Array<ArrayBuffer>);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, "0")).join("");
}

async function fetchOk(url: string): Promise<Response> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`${url}: HTTP ${res.status}`);
  return res;
}

async function start(base: string): Promise<void> {
  post({ kind: "stage", stage: "download" });
  const manifest = (await (await fetchOk(`${base}engine/manifest.json`)).json()) as Manifest;
  const zip = new Uint8Array(
    await (await fetchOk(`${base}engine/${manifest.engine.file}`)).arrayBuffer(),
  );
  if ((await sha256(zip)) !== manifest.engine.sha256)
    throw new Error("the engine files do not match their manifest");
  const codecs = await createCodecs({
    jpeg: await WebAssembly.compileStreaming(fetchOk(jpegWasm)),
    lcms: await WebAssembly.compileStreaming(fetchOk(lcmsWasm)),
  });
  engine = await startEngine(
    {
      indexURL: new URL(`${base}engine/pyodide/`, self.location.href).href,
      engineZip: zip,
      packages: manifest.packages,
      codecs,
    },
    (stage) => post({ kind: "stage", stage }),
  );
  post({ kind: "ready", version: manifest.version });
}

self.onmessage = (e: MessageEvent<ToWorker>) => {
  const m = e.data;
  if (m.kind === "start") {
    start(m.base).catch((err: unknown) => post({ kind: "failed", message: String(err) }));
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
