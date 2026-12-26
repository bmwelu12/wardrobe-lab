// Messages between the page and the engine worker.
import type { Stage } from "./core";

export type ToWorker =
  | { kind: "start"; base: string }
  | { kind: "call"; id: number; name: string; argsJson: string; blobs: Uint8Array[] };

export type FromWorker =
  | { kind: "stage"; stage: Stage | "download" }
  | { kind: "ready"; version: string }
  | { kind: "failed"; message: string }
  | { kind: "reply"; id: number; json: string; blobs: Uint8Array[] }
  | { kind: "crashed"; id: number; message: string };
