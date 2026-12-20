import { vi } from "vitest";
import type { ColourResult, ColourValues, Item, MaskDetail, Vocabulary } from "../api/client";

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
    isolation: { state: "pending", current: null },
    analysis: { colour: { kind: "measured", state: "waiting" } },
  };
}

export function makeMask(
  itemId: number,
  version: number,
  over: Partial<MaskDetail> = {},
): MaskDetail {
  return {
    kind: "measured",
    version,
    method: "segmentation.grabcut",
    method_version: "1.0.0",
    params: { iterations: 5, work_long_side: 640, seed: 42 },
    status: "ok",
    failure_reason: null,
    created_by: "auto",
    base_version: null,
    is_current: true,
    duration_ms: 812,
    created_at: "2026-12-20T07:01:00Z",
    corrections: null,
    quality: {
      coverage: 0.4213,
      touches_edge: false,
      edge_contact: 0,
      regions_before_cleanup: 3,
      discarded_share: 0.001,
      missed_share: 0,
      backdrop_plain: true,
      backdrop_spread_de: 2.4,
      item_backdrop_de: 41.7,
      low_contrast: false,
      rect_source: "auto",
      rect: { x: 100, y: 120, width: 560, height: 800 },
      warnings: [],
    },
    files: {
      mask: `/api/items/${itemId}/masks/${version}/files/mask`,
      cutout: `/api/items/${itemId}/masks/${version}/files/cutout`,
      cutout_thumb: `/api/items/${itemId}/masks/${version}/files/cutout_thumb`,
    },
    outline: [
      [
        [100, 120],
        [660, 120],
        [660, 920],
        [100, 920],
      ],
    ],
    ...over,
  } as MaskDetail;
}

export function isolated(item: Item, mask: MaskDetail): Item {
  const current: Partial<MaskDetail> = { ...mask };
  delete current.outline;
  delete current.corrections;
  return {
    ...item,
    isolation: {
      state: mask.status === "ok" ? "ok" : "failed",
      current: current as Item["isolation"]["current"],
    },
  };
}

export function makeColour(
  itemId: number,
  id: number,
  over: Partial<ColourResult> = {},
  values: Partial<ColourValues> = {},
): ColourResult {
  return {
    kind: "measured",
    id,
    status: "ok",
    failure_reason: null,
    is_current: true,
    provenance: {
      analyzer: "colour.kmeans_lab",
      version: "1.0.0",
      params: {
        erode_px: 3,
        seed: 42,
        silhouette_tolerance: 0.05,
        merge_delta_e00: 3,
      },
      params_hash: "b".repeat(64),
      overrides: null,
      input_hash: "c".repeat(64),
      mask_version: 1,
      duration_ms: 1840,
      created_at: "2026-12-20T07:02:00Z",
    },
    files: { labels: `/api/items/${itemId}/results/${id}/files/labels` },
    values: {
      n_pixels: 182_311,
      k: 3,
      k_fitted: 3,
      k_method: "silhouette",
      silhouette: { "2": 0.902, "3": 0.877, "4": 0.475 },
      merges: [],
      ground_index: 0,
      clusters: [
        cluster("#C49A6C", 0.764, "ground", [66.6, 9.6, 27.3], "peru"),
        cluster("#1C1410", 0.194, "print", [7.4, 2.1, 3.4], "black"),
        cluster("#78502F", 0.042, "print", [38.4, 11.3, 23.1], "sienna"),
      ],
      histogram: { bins: 8, ranges: { L: [0, 100] }, nonzero: [[0, 1]] },
      samples: {
        columns: ["x", "y", "cluster", "L", "a", "b"],
        rows: [
          [300, 400, 0, 66, 9, 27],
          [310, 410, 1, 7, 2, 3],
        ],
      },
      ...values,
    },
    ...over,
  };
}

function cluster(
  hex: string,
  share: number,
  role: "ground" | "print",
  lab: number[],
  name: string,
): ColourValues["clusters"][number] {
  return {
    role,
    hex,
    srgb: [0, 0, 0],
    lab,
    out_of_gamut: false,
    share,
    pixel_count: Math.round(share * 182_311),
    spread_delta_e00: 1.2,
    name,
    name_hex: hex,
    name_delta_e00: 4.2,
  };
}

/** The item as the API reports it once colour is measured. */
export function coloured(item: Item, result: ColourResult): Item {
  return {
    ...item,
    analysis: {
      colour: {
        kind: "measured",
        state: result.status === "ok" ? "ok" : "failed",
        result_id: result.id,
        k: result.values?.k ?? null,
        palette:
          result.values?.clusters.map((c) => ({ hex: c.hex, share: c.share, name: c.name })) ??
          null,
        failure_reason: result.failure_reason,
      },
    },
  };
}
