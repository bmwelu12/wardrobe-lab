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
    analysis: {
      colour: { kind: "measured", state: "waiting" },
      print: { kind: "measured", state: "waiting" },
    },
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
      ...item.analysis,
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

// ---- Studio ----

import type { Scene, Storyboard } from "../api/client";

const RESULT_SRC = "colour.kmeans_lab v1.0.0 · result 11";

/** A colour-measured specimen scene, shaped like the API's (values from the M4 leopard run). */
export function makeScene(id: number, template: string, over: Partial<Scene> = {}): Scene {
  const base: Scene = {
    id,
    position: 0,
    template,
    text: {},
    bindings: {},
    duration_ms: template === "colour" ? 6000 : 4000,
    entrance: "rise",
    status: "ok",
    issues: [],
    tokens: {},
    sources: [],
    data: {},
  };
  if (template === "title") {
    base.text = { kicker: "Experiment {number}", title: "{title}", subtitle: "{question}" };
    base.bindings = { experiment: "e001", specimens: 7, colour_measured: 7 };
    base.tokens = {
      number: { value: "001", kind: "recorded", source: "experiment e001" },
      title: {
        value: "Can you quantify an obsession?",
        kind: "recorded",
        source: "experiment e001",
      },
      question: {
        value:
          "How concentrated, repetitive and distinctive is the owner's animal-print collection?",
        kind: "recorded",
        source: "experiment e001",
      },
      specimens: { value: "7", kind: "recorded", source: "archive" },
      measured: { value: "7", kind: "measured", source: "archive" },
    };
    base.sources = [
      { kind: "experiment", label: "Experiment 001" },
      { kind: "count", label: "7 specimens, 7 colour-measured, when pinned" },
    ];
    base.data = {
      experiment: {
        id: "e001",
        number: "001",
        title: "Can you quantify an obsession?",
        question: "How?",
      },
      counts: { specimens: 7, colour_measured: 7 },
    };
  } else if (template === "closing") {
    base.text = { headline: "Next: Experiment 002", signoff: "The Wardrobe Lab" };
  } else {
    base.text =
      template === "colour"
        ? {
            headline: "Colour extraction",
            caption: "{k} colours. The ground, {colour.1}, covers {share.1}.",
          }
        : template === "pattern"
          ? {
              headline: "Pattern analysis",
              caption: "{motifs} motifs. Edges cover {edge_density}.",
            }
          : { annotation: "" };
    base.bindings = { item: 3, mask_version: 2, colour_result: 11 };
    base.tokens = {
      name: { value: "Leopard coat", kind: "recorded", source: "record" },
      coverage: {
        value: "41.2%",
        kind: "measured",
        source: "segmentation.grabcut v1.0.0 · mask v2",
      },
      k: { value: "3", kind: "measured", source: RESULT_SRC },
      pixels: { value: "182,334", kind: "measured", source: RESULT_SRC },
      "hex.1": { value: "#C39A6D", kind: "measured", source: RESULT_SRC },
      "share.1": { value: "76.4%", kind: "measured", source: RESULT_SRC },
      "colour.1": { value: "tan", kind: "measured", source: `${RESULT_SRC} · nearest CSS name` },
    };
    base.sources = [
      { kind: "mask", label: "segmentation.grabcut v1.0.0 · mask v2", mask_version: 2 },
      {
        kind: "result",
        label: RESULT_SRC,
        result_id: 11,
        params_hash: "f".repeat(64),
        created_at: "2026-12-20T07:02:00Z",
      },
    ];
    const samples: number[][] = [];
    for (let i = 0; i < 60; i++)
      samples.push([200 + (i % 10) * 30, 150 + Math.floor(i / 10) * 100, i % 3]);
    base.data = {
      experiment: {
        id: "e001",
        number: "001",
        title: "Can you quantify an obsession?",
        question: "How?",
      },
      item: {
        id: 3,
        catalogue_number: 3,
        name: "Leopard coat",
        category: "coat",
        print_family: "leopard",
        type: "garment",
      },
      mask: {
        version: 2,
        coverage: 0.412,
        warnings: 0,
        cutout: "/api/items/3/masks/2/files/cutout",
        working: "/api/items/3/files/working",
        width: 768,
        height: 1024,
      },
      colour: {
        result_id: 11,
        version: "1.0.0",
        k: 3,
        n_pixels: 182334,
        clusters: [
          { hex: "#C39A6D", share: 0.764, name: "tan", lab: [66, 9, 26] },
          { hex: "#20130B", share: 0.194, name: "black", lab: [7, 3, 6] },
          { hex: "#77502F", share: 0.042, name: "sienna", lab: [38, 10, 23] },
        ],
        samples,
      },
      print: {
        result_id: 12,
        version: "1.0.0",
        edges: "/api/items/3/results/12/files/edges",
        print_layer: "/api/items/3/results/12/files/print_layer",
        print_share: 0.236,
        motif_count: 182,
        motif_density: 9.982,
        motif_area_median: 314,
        motif_diameter: 20,
        edge_density: 0.1234,
        contrast_rms: 0.2134,
        michelson: 0.5521,
        ground_darkest_delta_e: 48.2,
        motifs: [
          [300, 400, 900],
          [420, 520, 400],
          [250, 700, 314],
        ],
      },
      texture: {
        result_id: 13,
        version: "1.0.0",
        entropy_bits: 4.87,
        glcm_contrast: 3.41,
        glcm_homogeneity: 0.612,
        high_freq_share: 0.181,
        period_px: 38.5,
        peak_prominence: 6.2,
        patch: { x: 260, y: 300, side: 240 },
        spectrum: "/api/items/3/results/13/files/spectrum",
      },
    };
    const psrc = "print.structure v1.0.0 · result 12";
    base.tokens.motifs = { value: "182", kind: "measured", source: psrc };
    base.tokens.edge_density = { value: "12.3%", kind: "measured", source: psrc };
    base.sources.push(
      { kind: "result", label: psrc, result_id: 12 },
      { kind: "result", label: "texture.glcm_fft v1.0.0 · result 13", result_id: 13 },
    );
  }
  return { ...base, ...over };
}

export function makeBoard(scenes: Scene[], over: Partial<Storyboard> = {}): Storyboard {
  return {
    id: 1,
    experiment_id: "e001",
    title: "Experiment 001 · Can you quantify an obsession?",
    format: "9:16",
    ground: "ivory",
    safe_zones: {},
    created_at: "2026-12-20T08:00:00Z",
    updated_at: "2026-12-20T08:00:00Z",
    scenes: scenes.map((s, i) => ({ ...s, position: i })),
    ...over,
  };
}
