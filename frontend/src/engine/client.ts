// The page's handle on the browser engine: one worker, typed calls, start-up progress,
// and in the web app the local API (requests the service worker forwards) and the
// visitor's data. Photographs go to the worker as files and stay in this browser.
import type { Stage } from "./core";
import type { DataOp, FromWorker, HttpRequest, Saving, ToWorker } from "./protocol";

export type StartStage = Stage | "download" | "storage";

export interface EngineOptions {
  /** Also run the local API on the browser's storage (the web app). */
  api?: boolean;
  /** The data folder is being saved, was saved, or could not be saved. */
  onStorage?: (state: Saving, message?: string) => void;
  base?: string;
}

/** A file the engine refused to restore: the message is meant for the person. */
export class BackupRefused extends Error {}

/** A request the engine refuses (rules that do not validate, a piece not in the pool):
 *  the message is meant for the person. */
export class EngineRefused extends Error {
  constructor(
    message: string,
    readonly kind: string,
    readonly detail?: unknown,
  ) {
    super(message);
  }
}

type Json = null | boolean | number | string | Json[] | { [k: string]: Json } | Uint8Array;

function deflate(value: Json, blobs: Uint8Array[]): unknown {
  if (value instanceof Uint8Array) {
    blobs.push(value);
    return { $blob: blobs.length - 1 };
  }
  if (Array.isArray(value)) return value.map((v) => deflate(v, blobs));
  if (value && typeof value === "object")
    return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, deflate(v, blobs)]));
  return value;
}

function inflate(value: unknown, blobs: Uint8Array[]): unknown {
  if (Array.isArray(value)) return value.map((v) => inflate(v, blobs));
  if (value && typeof value === "object") {
    const o = value as Record<string, unknown>;
    if (Object.keys(o).length === 1 && typeof o.$blob === "number") return blobs[o.$blob];
    return Object.fromEntries(Object.entries(o).map(([k, v]) => [k, inflate(v, blobs)]));
  }
  return value;
}

interface Pending {
  resolve(v: unknown): void;
  reject(e: Error): void;
}

export class EngineClient {
  private worker: Worker;
  private pending = new Map<number, Pending>();
  private next = 1;
  readonly ready: Promise<string>;

  constructor(onStage?: (stage: StartStage) => void, options: EngineOptions = {}) {
    const base = options.base ?? import.meta.env.BASE_URL;
    this.worker = new Worker(new URL("./worker.ts", import.meta.url), { type: "module" });
    this.ready = new Promise((resolve, reject) => {
      this.worker.onmessage = (e: MessageEvent<FromWorker>) => {
        const m = e.data;
        if (m.kind === "stage") onStage?.(m.stage);
        else if (m.kind === "ready") resolve(m.version);
        else if (m.kind === "failed") reject(new Error(m.message));
        else if (m.kind === "storage") options.onStorage?.(m.state, m.message);
        else this.settle(m);
      };
    });
    const start: ToWorker = {
      kind: "start",
      base: new URL(base, location.href).href,
      api: options.api ?? false,
    };
    this.worker.postMessage(start);
  }

  private settle(m: Extract<FromWorker, { id: number }>): void {
    const p = this.pending.get(m.id);
    if (!p) return;
    this.pending.delete(m.id);
    if (m.kind === "crashed") {
      p.reject(new Error(m.message));
      return;
    }
    if (m.kind === "data-reply") {
      if (m.error !== undefined)
        p.reject(m.rejected ? new BackupRefused(m.error) : new Error(m.error));
      else p.resolve(m.body);
      return;
    }
    const r = JSON.parse(m.json) as {
      ok?: unknown;
      error?: string;
      kind?: string;
      errors?: unknown;
    };
    if (r.error !== undefined) p.reject(new EngineRefused(r.error, r.kind ?? "value", r.errors));
    else p.resolve(inflate(r.ok, m.blobs));
  }

  /** Call a bridge function (backend/wardrobe_lab/browser/bridge.py) by name. */
  async call<T>(name: string, args: Record<string, Json>): Promise<T> {
    await this.ready;
    const blobs: Uint8Array[] = [];
    const argsJson = JSON.stringify(deflate(args, blobs));
    const id = this.next++;
    return new Promise<T>((resolve, reject) => {
      this.pending.set(id, { resolve: resolve as (v: unknown) => void, reject });
      const msg: ToWorker = { kind: "call", id, name, argsJson, blobs };
      this.worker.postMessage(msg);
    });
  }

  /** Hand one request to the local API; the reply goes back on `port`. */
  forward(request: HttpRequest, port: MessagePort): void {
    const msg: ToWorker = { kind: "http", request };
    this.worker.postMessage(msg, [port, request.body.buffer as ArrayBuffer]);
  }

  /** The visitor's data: a backup zip, restoring one, or erasing everything. */
  async data(op: DataOp, body?: Uint8Array): Promise<Uint8Array | undefined> {
    await this.ready;
    const id = this.next++;
    return new Promise((resolve, reject) => {
      this.pending.set(id, { resolve: resolve as (v: unknown) => void, reject });
      const msg: ToWorker = { kind: "data", id, op, body };
      this.worker.postMessage(msg, body ? [body.buffer as ArrayBuffer] : []);
    });
  }

  terminate(): void {
    this.worker.terminate();
    for (const p of this.pending.values()) p.reject(new Error("the engine was stopped"));
    this.pending.clear();
  }
}
