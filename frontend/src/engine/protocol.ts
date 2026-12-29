// Messages between the page, the service worker and the engine worker.
import type { Stage } from "./core";

/** A request to the local API, as the service worker forwards it. */
export interface HttpRequest {
  method: string;
  path: string;
  query: string;
  headers: Array<[string, string]>;
  body: Uint8Array;
}

/** The reply, sent back on the request's own MessagePort. */
export type HttpReply =
  { status: number; headers: Array<[string, string]>; body: Uint8Array } | { error: string };

export type DataOp = "backup" | "restore" | "erase";

export type ToWorker =
  /** `api`: also run the local API on the browser's storage (the web app). */
  | { kind: "start"; base: string; api: boolean }
  | { kind: "call"; id: number; name: string; argsJson: string; blobs: Uint8Array[] }
  | { kind: "http"; request: HttpRequest }
  | { kind: "data"; id: number; op: DataOp; body?: Uint8Array };

export type Saving = "saving" | "saved" | "failed";

export type FromWorker =
  | { kind: "stage"; stage: Stage | "download" | "storage" }
  | { kind: "ready"; version: string }
  | { kind: "failed"; message: string }
  | { kind: "reply"; id: number; json: string; blobs: Uint8Array[] }
  | { kind: "crashed"; id: number; message: string }
  | { kind: "storage"; state: Saving; message?: string }
  | { kind: "data-reply"; id: number; body?: Uint8Array; error?: string; rejected?: boolean };
