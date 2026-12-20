import { vi } from "vitest";
import type { Item, Vocabulary } from "../api/client";

type Handler = (req: { method: string; url: URL; body: unknown }) => unknown;

/** Route fetch calls to handlers keyed by "METHOD /path". Unmatched calls fail the test. */
export function mockApi(routes: Record<string, Handler | unknown>) {
  const calls: Array<{ method: string; path: string; body: unknown }> = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init: RequestInit = {}) => {
    const url = new URL(String(input), "http://127.0.0.1:5173");
    const method = (init.method ?? "GET").toUpperCase();
    const body = typeof init.body === "string" ? JSON.parse(init.body) : (init.body ?? undefined);
    calls.push({ method, path: url.pathname + url.search, body });
    // Prefer an exact match including the query string, then the bare path.
    const keys = Object.keys(routes);
    const key =
      keys.find((k) => k === `${method} ${url.pathname}${url.search}`) ??
      keys.find((k) => k === `${method} ${url.pathname}`);
    if (!key)
      return new Response(JSON.stringify({ detail: `no mock for ${method} ${url}` }), {
        status: 599,
      });
    const route = routes[key];
    const out = typeof route === "function" ? (route as Handler)({ method, url, body }) : route;
    if (out instanceof Response) return out;
    if (out === undefined) return new Response(null, { status: 204 });
    return new Response(JSON.stringify(out), { headers: { "Content-Type": "application/json" } });
  });
  vi.stubGlobal("fetch", fetchMock);
  return { calls, fetchMock };
}

export const vocabulary: Vocabulary = {
  types: ["garment", "accessory", "shoe", "bag"],
  print_families: [
    "leopard",
    "cheetah",
    "jaguar",
    "zebra",
    "tiger",
    "snake",
    "giraffe",
    "cow",
    "other",
    "none",
  ],
  category_suggestions: {
    garment: ["coat", "dress"],
    accessory: ["scarf"],
    shoe: ["boots"],
    bag: ["tote"],
  },
};

export function makeItem(id: number, record: Partial<Item["record"]> = {}): Item {
  return {
    id,
    catalogue_number: id,
    created_at: "2026-12-20T07:00:00Z",
    record: {
      kind: "recorded",
      name: null,
      type: null,
      category: null,
      print_family: null,
      brand: null,
      acquired_on: null,
      price: null,
      times_worn: null,
      notes: null,
      updated_at: "2026-12-20T07:00:00Z",
      ...record,
    },
    provenance: {
      sha256: "a".repeat(64),
      original_filename: `photo-${id}.jpg`,
      source_format: "JPEG",
      byte_size: 2_400_000,
      source_width: 3024,
      source_height: 4032,
      working_width: 768,
      working_height: 1024,
      scale_factor: 0.254,
      exif_orientation: 6,
      had_icc_profile: true,
      had_alpha: false,
      low_resolution: false,
      normalise_version: "1.0.0",
    },
    files: { working: `/api/items/${id}/files/working`, thumb: `/api/items/${id}/files/thumb` },
  };
}
