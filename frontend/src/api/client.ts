import type { components } from "./schema";

export type Health = components["schemas"]["Health"];

/** All API calls go to /api on the same origin; Vite proxies them to 127.0.0.1:8000. */
async function getJson<T>(path: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`/api${path}`, { signal, headers: { Accept: "application/json" } });
  if (!res.ok) throw new Error(`${path}: HTTP ${res.status}`);
  return (await res.json()) as T;
}

export const api = {
  health: (signal?: AbortSignal) => getJson<Health>("/health", signal),
};
