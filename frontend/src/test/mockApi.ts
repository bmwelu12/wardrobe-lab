import { vi } from "vitest";
import type {
  Findings,
  ColourResult,
  ColourValues,
  Item,
  MaskDetail,
  Media,
  Outfit,
  Outfits,
  Similarity,
  Vocabulary,
} from "../api/client";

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

export const AS_PHOTOGRAPHED = { kind: "as_photographed", label: "as photographed" } as const;

export const NO_MIX = { corrected: [], as_photographed: [], mixed: false, note: null };

export function makeItem(id: number, record: Partial<Item["record"]> = {}): Item {
  const item = makeSinglePhotoItem(id, record);
  // One photograph, the primary, with the item's id as its own (as migrated Phase 1 data).
  return {
    ...item,
    primary_photo_id: id,
    photos: [
      {
        id,
        kind: "front",
        is_primary: true,
        created_at: item.created_at,
        captured_on: null,
        session: null,
        provenance: item.provenance,
        files: item.files,
        isolation: item.isolation,
        analysis: item.analysis,
      },
    ],
    review: { state: item.isolation.review, photo_id: id, photos_to_review: 1 },
    aggregate: {
      kind: "measured",
      rule: "Colour from the full views (front and back photographs, weighted by isolated area); print structure and texture from the detail photograph when there is one, otherwise the front.",
      state: "waiting",
      reason: "not isolated",
      colour_photo_ids: [id],
      print_photo_id: id,
      palette: [],
    },
  };
}

function makeSinglePhotoItem(
  id: number,
  record: Partial<Item["record"]>,
): Omit<Item, "photos" | "primary_photo_id" | "review" | "aggregate"> {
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
    isolation: {
      state: "pending",
      review: "awaiting_isolation",
      review_note: "No usable mask yet: select the garment.",
      current: null,
    },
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
    confirmed_at: "2026-12-01T10:00:00Z",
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
  const review: Item["isolation"]["review"] =
    mask.status !== "ok"
      ? "awaiting_isolation"
      : mask.confirmed_at
        ? "analysis_complete"
        : mask.created_by === "owner"
          ? "manually_corrected"
          : "needs_review";
  return {
    ...item,
    isolation: {
      state: mask.status === "ok" ? "ok" : "failed",
      review: review,
      review_note: `mock note: ${review}`,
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
      basis: AS_PHOTOGRAPHED,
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
    transition: "cut",
    media_id: null,
    trim_in_ms: 0,
    trim_out_ms: null,
    mute: false,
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
  } else if (template === "compare") {
    base.text = {
      headline: "Side by side",
      caption: "{a} and {b}: similarity {similarity}, {shared} shared colours.",
    };
    base.bindings = { items: [{ item: 1 }, { item: 4 }], snapshot: 7 };
    const src = "similarity v1.0.0 · snapshot 7 · n = 6";
    base.tokens = {
      a: { value: "No. 001", kind: "recorded", source: "catalogue number" },
      b: { value: "No. 004", kind: "recorded", source: "catalogue number" },
      similarity: { value: "0.95", kind: "measured", source: src },
      shared: { value: "2", kind: "measured", source: src },
    };
    base.sources = [{ kind: "snapshot", label: src, result_id: 7 }];
    const plate = (id: number) => ({
      id,
      catalogue_number: id,
      name: null,
      cutout: `/api/items/${id}/masks/1/files/cutout`,
      width: 768,
      height: 1024,
      crop: { x: 180, y: 130, width: 480, height: 800 },
      palette: [
        { hex: "#C49A6C", share: 0.76, lab: [66, 9, 26] },
        { hex: "#1C1410", share: 0.24, lab: [7, 3, 6] },
      ],
    });
    base.data = {
      compare: {
        snapshot_id: 7,
        version: "1.0.0",
        n: 6,
        weights: { palette: 0.6, texture: 0.4 },
        threshold: 0.98,
        threshold_rule: "Q3 + 1.5 × IQR of pair similarities (0.980)",
        shared_delta_e00: 5,
        items: [plate(1), plate(4)],
        pairs: [
          {
            a: 0,
            b: 1,
            similarity: 0.9512,
            palette_distance: 1.52,
            texture_distance: 0.66,
            rank: 2,
            near_duplicate: false,
            flows: [
              { a: 0, b: 0, mass: 0.76 },
              { a: 1, b: 1, mass: 0.24 },
            ],
            shared: [
              { a: 0, b: 0, mass: 0.76, delta_e00: 0.4, hex_a: "#C49A6C", hex_b: "#C49A6C" },
              { a: 1, b: 1, mass: 0.24, delta_e00: 0.2, hex_a: "#1C1410", hex_b: "#1C1410" },
            ],
          },
        ],
      },
    };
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
        high_freq_rms: 7.42,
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

/** The server's timeline rule (services/studio.py), for fixtures. */
export function makeTimeline(scenes: Scene[]): Storyboard["timeline"] {
  const rows: Storyboard["timeline"]["scenes"] = [];
  let end = 0;
  let prev = 0;
  scenes.forEach((s, i) => {
    const frames = Math.round((s.duration_ms * 30) / 1000);
    const t =
      i > 0 && s.transition !== "cut"
        ? Math.min(12, Math.floor(prev / 2), Math.floor(frames / 2))
        : 0;
    const start = end - t;
    rows.push({ scene_id: s.id, start_frame: start, frames, transition_frames: t });
    end = start + frames;
    prev = frames;
  });
  const total_ms = Math.round((end * 1000) / 30);
  return {
    fps: 30,
    total_frames: end,
    total_ms,
    range_s: [30, 60],
    length_note:
      rows.length && (total_ms < 30000 || total_ms > 60000)
        ? `the board runs ${(total_ms / 1000).toFixed(1)} s; Reels and TikToks in this series run 30–60 s`
        : null,
    scenes: rows,
  };
}

export function makeBoard(scenes: Scene[], over: Partial<Storyboard> = {}): Storyboard {
  const placed = scenes.map((s, i) => ({ ...s, position: i }));
  return {
    id: 1,
    experiment_id: "e001",
    title: "Experiment 001 · Can you quantify an obsession?",
    format: "9:16",
    ground: "ivory",
    safe_zones: {},
    version: 1,
    voiceover: null,
    timeline: makeTimeline(placed),
    created_at: "2026-12-20T08:00:00Z",
    updated_at: "2026-12-20T08:00:00Z",
    scenes: placed,
    ...over,
  };
}

export function makeMedia(id: number, kind: "video" | "photo" | "audio" = "video"): Media {
  return {
    id,
    kind,
    original_filename:
      kind === "video" ? "IMG_0042.MOV" : kind === "photo" ? "IMG_0001.JPG" : "voiceover.webm",
    duration_ms: kind === "photo" ? null : 3000,
    width: kind === "audio" ? null : 1080,
    height: kind === "audio" ? null : 1920,
    has_audio: kind !== "photo",
    had_location: kind !== "audio",
    created_at: "2026-12-20T08:00:00Z",
    urls: {
      poster: `/api/studio/media/${id}/poster`,
      proxy: kind === "video" ? `/api/studio/media/${id}/proxy` : null,
      photo: kind === "photo" ? `/api/studio/media/${id}/photo` : null,
      audio: kind !== "photo" ? `/api/studio/media/${id}/audio` : null,
    },
    used_by: 0,
  };
}

/** A footage scene: your clip (or photo), or a placeholder when `media` is null. */
export function makeFootageScene(id: number, media: Media | null): Scene {
  return makeScene(id, "footage", {
    text: { caption: "" },
    media_id: media?.id ?? null,
    status: media ? "ok" : "missing",
    issues: media
      ? []
      : [
          {
            level: "block",
            message: "Your footage here: choose a clip or photo of yours for this scene (Media)",
          },
        ],
    sources: media
      ? [{ kind: "media", label: media.kind === "video" ? "Your clip" : "Your photo" }]
      : [],
    data: media
      ? {
          media: {
            id: media.id,
            kind: media.kind,
            width: media.width,
            height: media.height,
            duration_ms: media.duration_ms,
            has_audio: media.has_audio,
            urls: media.urls,
          },
        }
      : {},
  });
}

/** A similarity response for three specimens; 1 and 2 are near-duplicates. */
export function makeSimilarity(over: Partial<Similarity> = {}): Similarity {
  const item = (id: number, hex: string) => ({
    item_id: id,
    catalogue_number: id,
    name: null,
    print_family: null,
    colour_result: id * 10,
    colour_results: [id * 10],
    print_result: id * 10 + 1,
    texture_result: id * 10 + 2,
    cutout: `/api/items/${id}/masks/1/files/cutout`,
    palette: [
      { hex, share: 0.8, name: "tan", lab: [66, 9, 26] },
      { hex: "#1C1410", share: 0.2, name: "black", lab: [7, 3, 6] },
    ],
  });
  return {
    kind: "measured",
    ready: true,
    n: 3,
    min_n: 3,
    excluded: [{ item_id: 4, catalogue_number: 4, reason: "print not measured" }],
    method: { features_version: "1.0.0", similarity_version: "1.0.0", shared_delta_e00: 5 },
    weights: { palette: 0.6, texture: 0.4 },
    formula: "S = 1 − (0.6·d_palette ÷ max + 0.4·d_texture ÷ max) ÷ 1",
    snapshot_id: 7,
    created_at: "2026-12-20T08:00:00Z",
    duration_ms: 12,
    items: [item(1, "#C49A6C"), item(2, "#C3996B"), item(3, "#F0ECE4")],
    order: [0, 1, 2],
    similarity: [
      [1, 0.97, 0.2],
      [0.97, 1, 0.25],
      [0.2, 0.25, 1],
    ],
    palette_distance: [
      [0, 1.1, 30],
      [1.1, 0, 29],
      [30, 29, 0],
    ],
    texture_distance: [
      [0, 0.4, 4],
      [0.4, 0, 3.9],
      [4, 3.9, 0],
    ],
    norms: { palette_max: 30, texture_max: 4 },
    features: [
      {
        key: "edge_density",
        label: "Edge density",
        unit: "edge px ÷ item px",
        analyzer: "print.structure",
        mean: 0.05,
        sd: 0.03,
      },
    ],
    texture_z: [{ edge_density: 1 }, { edge_density: 0.9 }, { edge_density: -1.9 }],
    threshold: {
      value: 0.9,
      rule: "auto",
      auto: 0.9,
      auto_rule: "fence",
      auto_rule_text: "Q3 + 1.5 × IQR of pair similarities (0.900)",
      fence: 0.9,
      p95: 0.95,
      q1: 0.2,
      q3: 0.6,
      iqr: 0.4,
    },
    near_duplicates: [{ a: 1, b: 2, similarity: 0.97 }],
    map: {
      method: "principal coordinates",
      x: [0.3, 0.28, -0.6],
      y: [0.01, -0.02, 0.01],
      explained: [0.95, 0.04],
    },
    ...over,
  };
}

type FindingT = Findings["findings"][number];

function finding(over: Partial<FindingT> & Pick<FindingT, "key" | "number" | "title">): FindingT {
  return {
    kinds: ["measured"],
    status: "ok",
    reason: null,
    value: 1,
    display: "1",
    unit: "",
    formula: "formula",
    reading: "How to read it.",
    n: 6,
    items: [1, 2, 3],
    stats: [],
    chart: { type: "none", unit: "", rows: [], reference: null },
    ...over,
  };
}

/** Experiment 001 findings for six specimens: three available, one recorded, one not yet. */
export function makeFindings(over: Partial<Findings> = {}): Findings {
  const findings: FindingT[] = [
    finding({
      key: "palette_concentration",
      number: 3,
      title: "Palette concentration",
      value: 2.4,
      display: "2.4",
      unit: "effective colours",
      formula: "H = Σ sᵢ²; effective number of colours = 1/H",
      stats: [{ label: "H", value: "0.417", kind: "measured" }],
      chart: {
        type: "swatches",
        unit: "share of the collection",
        rows: [
          { label: "tan", value: 0.55, hex: "#C49A6C", item_id: null, x: null, highlight: false },
          { label: "black", value: 0.3, hex: "#1C1410", item_id: null, x: null, highlight: false },
          { label: "ivory", value: 0.15, hex: "#F0ECE4", item_id: null, x: null, highlight: false },
        ],
        reference: null,
      },
    }),
    finding({
      key: "intensity",
      number: 7,
      title: "Print Intensity Index",
      value: 0.9,
      display: "No. 004",
      unit: "boldest piece",
      items: [4, 1, 2],
      chart: {
        type: "bars",
        unit: "Print Intensity Index (mean z-score)",
        rows: [4, 1, 2].map((id, i) => ({
          label: `No. 00${id}`,
          value: [0.9, 0.1, -1][i]!,
          hex: null,
          item_id: id,
          x: null,
          highlight: false,
        })),
        reference: 0,
      },
    }),
    finding({
      key: "family_mix",
      number: 8,
      title: "Print-family mix",
      kinds: ["recorded"],
      value: 1.9,
      display: "1.9",
      unit: "effective families",
      stats: [{ label: "Most common", value: "leopard, 66.7%", kind: "recorded" }],
      chart: {
        type: "bars",
        unit: "pieces",
        rows: [
          { label: "leopard", value: 4, hex: null, item_id: null, x: null, highlight: false },
          { label: "zebra", value: 2, hex: null, item_id: null, x: null, highlight: false },
        ],
        reference: null,
      },
    }),
    finding({
      key: "escalation",
      number: 9,
      title: "Escalation",
      kinds: ["measured", "recorded"],
      status: "insufficient",
      reason: "needs at least 10 print pieces with an acquisition date and an index; 2 so far",
      value: null,
      display: "—",
      unit: "Spearman ρ",
      n: 2,
      items: [],
    }),
  ];
  const axis = (key: string, label: string, f: string, pct: number | null) => ({
    key,
    label,
    finding: f,
    kind: (key === "family" ? "recorded" : "measured") as "measured" | "recorded",
    status: (pct === null ? "insufficient" : "ok") as "ok" | "insufficient",
    reason: pct === null ? "needs at least 10 dated pieces" : null,
    observed: pct === null ? null : 0.4,
    observed_display: pct === null ? "—" : "H = 0.417",
    percentile: pct,
    null:
      pct === null
        ? null
        : { description: "random shares", draws: 1000, seed: 42, p5: 0.36, median: 0.45, p95: 0.7 },
    reading: "Higher: narrower than chance.",
  });
  return {
    experiment: {
      id: "e001",
      number: "001",
      title: "Can you quantify an obsession?",
      question: "How concentrated, repetitive and distinctive is the collection?",
      version: "1.0.0",
      required_analyzers: ["colour.kmeans_lab"],
    },
    snapshot_id: 9,
    fingerprint: "f".repeat(64),
    created_at: "2026-12-20T08:00:00Z",
    duration_ms: 310,
    as_of: "2026-12-20",
    params: {},
    n_items: 7,
    n_specimens: 6,
    findings,
    profile: {
      axes: [
        axis("concentration", "Palette concentration", "palette_concentration", 82),
        axis("ground", "Ground sameness", "ground_spread", 64),
        axis("redundancy", "Redundancy", "redundancy", 50),
        axis("escalation", "Escalation", "escalation", null),
        axis("family", "Family loyalty", "family_mix", 91),
      ],
      reading: "Each axis is a percentile. The axes are not combined into one score.",
    },
    items: [1, 2, 3, 4, 5, 6].map((id) => ({
      id,
      catalogue_number: id,
      name: id === 4 ? "Leopard coat" : null,
      print_family: null,
      cutout: `/api/items/${id}/masks/1/files/cutout`,
    })),
    excluded: [{ item_id: 7, reason: "partner piece (print family: none)" }],
    basis: NO_MIX,
    ...over,
  };
}

/** An insight scene for one finding of makeFindings(). */
export function makeInsightScene(id: number, key = "palette_concentration"): Scene {
  const data = makeFindings();
  const f = data.findings.find((x) => x.key === key)!;
  const axis = data.profile.axes.find((a) => a.finding === key) ?? null;
  const src = `Experiment 001 v1.0.0 · snapshot 9 · finding ${f.number}, n = ${f.n}`;
  const kind = f.kinds.includes("measured") ? "measured" : "recorded";
  return makeScene(id, "insight", {
    text: { headline: "{title}", caption: "{reading}" },
    bindings: { experiment: "e001", finding: key, snapshot: 9 },
    status: f.status === "ok" ? "ok" : "missing",
    issues: f.status === "ok" ? [] : [{ level: "block", message: `${f.title}: ${f.reason}` }],
    tokens: {
      title: { value: f.title, kind: "recorded", source: "Experiment 001 · EXPERIMENTS.md" },
      reading: { value: f.reading, kind: "recorded", source: "Experiment 001 · EXPERIMENTS.md" },
      ...(f.status === "ok" ? { value: { value: f.display, kind, source: src } } : {}),
    },
    sources: [{ kind: "snapshot", label: src, result_id: 9 }],
    data: {
      insight: {
        experiment: { id: "e001", number: "001", title: data.experiment.title },
        snapshot_id: 9,
        version: "1.0.0",
        as_of: "2026-12-20",
        finding: f,
        axis,
      },
    },
  });
}

const trace = (passed: string[]): Outfit["trace"] => [
  {
    rule: "features-a-print",
    kind: "constraint",
    description: "Every outfit features at least one animal print.",
    status: "pass",
    outcome: "passed",
    excused_by: null,
    weight: null,
    contribution: 0,
    checks: [
      {
        type: "count",
        status: "pass",
        summary: "2 × print (needs ≥ 1)",
        values: [
          {
            label: "print",
            items: [1, 2],
            value: 2,
            unit: "pieces",
            kind: "recorded",
            meets: true,
          },
        ],
      },
    ],
  },
  {
    rule: "one-statement-print",
    kind: "constraint",
    description: "At most one animal print per outfit.",
    status: "fail",
    outcome: passed.includes("tonal-print-pairing") ? "excused" : "rejected",
    excused_by: passed.includes("tonal-print-pairing") ? "tonal-print-pairing" : null,
    weight: null,
    contribution: 0,
    checks: [],
  },
  {
    rule: "tonal-print-pairing",
    kind: "preference",
    description: "Prints may pair if every pair of them has ground colours within ΔE 12.",
    status: passed.includes("tonal-print-pairing") ? "pass" : "n/a",
    outcome: passed.includes("tonal-print-pairing") ? "passed" : "does not apply",
    excused_by: null,
    weight: 0.8,
    contribution: passed.includes("tonal-print-pairing") ? 0.3636 : 0,
    checks: [
      {
        type: "colour_distance",
        status: "pass",
        summary: "ΔE00 between ground colours: print ↔ print (all ≤ 12 ΔE00)",
        values: [
          {
            label: "No. 001 ↔ No. 002",
            items: [1, 2],
            value: 1.96,
            unit: "ΔE00",
            kind: "measured",
            meets: true,
          },
        ],
      },
    ],
  },
  {
    rule: "echo-the-ground",
    kind: "preference",
    description: "A plain piece close to the print's ground colour (ΔE under 15).",
    status: passed.includes("echo-the-ground") ? "pass" : "fail",
    outcome: passed.includes("echo-the-ground") ? "passed" : "failed",
    excused_by: null,
    weight: 1,
    contribution: passed.includes("echo-the-ground") ? 0.4545 : 0,
    checks: [],
  },
];

export function makeOutfits(over: Partial<Outfits> = {}): Outfits {
  const piece = (id: number, family: string, category: string) => ({
    id,
    catalogue_number: id,
    name: `piece ${id}`,
    type: "garment" as const,
    category,
    print_family: family as Outfits["pieces"][number]["print_family"],
    hexes: ["#B8875A", "#1A1614"],
    cutout: `/api/items/${id}/masks/1/files/cutout`,
  });
  return {
    kind: "opinion",
    run_id: 3,
    fingerprint: "f".repeat(64),
    engine_version: "1.0.0",
    rule_set: { id: 1, version: 1 },
    created_at: "2026-12-20T12:00:00Z",
    duration_ms: 41,
    stats: {
      pieces: 4,
      candidates: 11,
      pruned: 3,
      evaluated: 8,
      rejected: 6,
      valid: 2,
      rejected_by: { "features-a-print": 2, "one-statement-print": 7 },
    },
    outfits: [
      {
        kind: "opinion",
        id: 11,
        rank: 1,
        item_ids: [1, 2, 4],
        score: 0.818182,
        passed: ["tonal-print-pairing", "echo-the-ground"],
        trace: trace(["tonal-print-pairing", "echo-the-ground"]),
        explanation: [
          {
            rule: "tonal-print-pairing",
            text: "Leopard on leopard works here: the leopard coat and the leopard skirt share a close tan background.",
            items: [1, 2],
          },
          {
            rule: "echo-the-ground",
            text: "The knitwear in tan repeats the tan background of the leopard coat.",
            items: [4, 1],
          },
        ],
        feedback: null,
      },
      {
        kind: "opinion",
        id: 12,
        rank: 2,
        item_ids: [1, 4],
        score: 0.454545,
        passed: ["echo-the-ground"],
        trace: trace(["echo-the-ground"]),
        explanation: [
          {
            rule: "echo-the-ground",
            text: "The knitwear in tan repeats the tan background of the leopard coat.",
            items: [4, 1],
          },
        ],
        feedback: { kind: "recorded", verdict: "worn", created_at: "2026-12-19T09:00:00Z" },
      },
    ],
    pieces: [
      piece(1, "leopard", "coat"),
      piece(2, "leopard", "skirt"),
      piece(4, "none", "knitwear"),
    ],
    excluded: [{ item_id: 9, reason: "type not recorded" }],
    pool: { pieces: 4, by_type: { garment: 3, bag: 1 }, prints: 3, partners: 1 },
    ...over,
  };
}

export function makeOutfitScene(id: number, override = false): Scene {
  const o = makeOutfits().outfits[0]!;
  const pieces = makeOutfits().pieces.map((p) => ({
    ...p,
    crop: { x: 0, y: 0, width: 400, height: 500 },
    width: 400,
    height: 500,
  }));
  const src = override
    ? "outfit engine v1.0.0 · rules v1 · your choice"
    : "outfit engine v1.0.0 · rules v1 · run 3 · recommendation 11";
  return makeScene(id, "outfit", {
    text: {
      headline: "{title}",
      caption: "Score {score}: the share of the rules' preference weight it earns.",
    },
    bindings: override
      ? { override: true, items: [1, 2, 4], rule_set: 1, fingerprint: "f" }
      : { override: false, recommendation: 11, run: 3, rule_set: 1, fingerprint: "f" },
    tokens: {
      title: {
        value: override ? "Your choice" : "Outfit 01",
        kind: override ? "recorded" : "opinion",
        source: src,
      },
      score: { value: "0.82", kind: "opinion", source: src },
    },
    sources: [{ kind: "outfit", label: src, analyzer: "styling.rules", version: "1.0.0" }],
    data: {
      outfit: {
        override,
        recommendation_id: override ? null : 11,
        run_id: override ? null : 3,
        rank: override ? null : 1,
        score: o.score,
        valid: true,
        rejected_by: [],
        passed: o.passed,
        trace: o.trace,
        explanation: o.explanation,
        rule_set: { id: 1, version: 1 },
        engine_version: "1.0.0",
        pieces,
      },
    },
  });
}
