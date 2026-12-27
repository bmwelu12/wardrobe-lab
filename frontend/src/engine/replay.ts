// Replay the API parity requests (backend/scripts/api_parity.py) against the web app's
// local API, waiting after each for its background work, as a visitor's page would. Used
// in Node (directly) and in Chromium (through the service worker).

export interface ParityRequest {
  method: string;
  path: string;
  headers: Array<[string, string]>;
  /** File of the request body, in the cases folder. */
  body: string;
}

export interface RawResponse {
  status: number;
  headers: Array<[string, string]>;
  body: Uint8Array;
}

export interface ReplayPort {
  body(file: string): Promise<Uint8Array>;
  send(r: ParityRequest, body: Uint8Array): Promise<RawResponse>;
  /** Resolves once no background work is running. */
  settle(): Promise<void>;
  /** wardrobe_lab.browser.parity.canon_response, run by the engine. */
  canon(r: RawResponse): Promise<unknown>;
}

export async function replay(requests: ParityRequest[], port: ReplayPort): Promise<unknown[]> {
  const out: unknown[] = [];
  for (const r of requests) {
    const res = await port.send(r, await port.body(r.body));
    await port.settle();
    out.push({ request: `${r.method} ${r.path}`, ...((await port.canon(res)) as object) });
  }
  return out;
}
