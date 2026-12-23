import type { components } from "./schema";

export type Schemas = components["schemas"];
export type Health = Schemas["Health"];
export type Item = Schemas["ItemOut"];
export type Photo = Schemas["PhotoOut"];
export type PhotoKind = Photo["kind"];
export type ItemAggregate = Schemas["ItemAggregate"];
export type ItemRecord = Schemas["RecordOut"];
export type RecordUpdate = Schemas["RecordUpdate"];
export type UploadResult = Schemas["UploadResult"];
export type Vocabulary = Schemas["Vocabulary"];
export type ItemType = Schemas["ItemType"];
export type PrintFamily = Schemas["PrintFamily"];
export type Mask = Schemas["MaskOut"];
export type MaskDetail = Schemas["MaskDetail"];
export type MaskCorrection = Schemas["MaskCorrection"];
export type MaskQuality = Schemas["MaskQuality"];
export type MaskEditOp =
  | { op: "box"; x: number; y: number; width: number; height: number }
  | { op: "click"; mode: "include" | "exclude"; x: number; y: number }
  | { op: "brush"; mode: "add" | "erase"; width: number; points: Array<[number, number]> }
  | { op: "reset" }
  | { op: "area"; x: number; y: number; width: number; height: number };
export type ReviewState = Schemas["Isolation"]["review"];
export interface MaskPreview {
  blob: Blob;
  pixels: number;
  coverage: number;
  durationMs: number;
}
export type ColourResult = Schemas["ColourResult"];
export type ColourValues = Schemas["ColourValues"];
export type ColourCluster = Schemas["ColourCluster"];
export type ColourSummary = Schemas["ColourSummary"];
export type Method = Schemas["MethodOut"];
export type PrintSummary = Schemas["PrintSummary"];
export type PrintResult = Schemas["PrintResult"];
export type PrintValues = Schemas["PrintValues"];
export type TextureValues = Schemas["TextureValues"];
export type PrintIndex = Schemas["PrintIndex"];
export type Storyboard = Schemas["StoryboardOut"];
export type StoryboardUpdate = Schemas["StoryboardUpdate"];
export type Scene = Schemas["SceneOut"];
export type SceneUpdate = Schemas["SceneUpdate"];
export type Media = Schemas["MediaOut"];
export type SceneMedia = Schemas["SceneMedia"];
export type Timeline = Schemas["Timeline"];
export type Render = Schemas["RenderOut"];
export type RenderCreate = Schemas["RenderCreate"];
export type Template = Schemas["TemplateOut"];
export type Similarity = Schemas["SimilarityOut"];
export type SimilarityItem = Schemas["SimilarityItem"];
export type Neighbours = Schemas["NeighboursOut"];
export type Compare = Schemas["CompareOut"];
export type Experiment = Schemas["ExperimentSummary"];
export type Findings = Schemas["FindingsOut"];
export type ExperimentStatus = Schemas["ExperimentStatus"];
export type FindingOut = Schemas["Finding"];
export type FindingChart = Schemas["FindingChart"];
export type ProfileAxis = Schemas["ProfileAxis"];
export type RuleSet = Schemas["RuleSetOut"];
export type RuleError = Schemas["RuleErrorOut"];
export type Outfits = Schemas["OutfitsOut"];
export type Outfit = Schemas["OutfitOut"];
export type OutfitPiece = Schemas["OutfitPiece"];
export type TraceRule = Schemas["TraceRule"];
export type RulesPreview = Schemas["PreviewOut"];
export type Evaluation = Schemas["EvaluationOut"];
export type FeedbackVerdict = Schemas["FeedbackIn"]["verdict"];
export type PhotoSession = Schemas["SessionOut"];
export type SessionCard = Schemas["CardOut"];
export type CardRect = Schemas["CardRect"];
export type SessionSuggestions = Schemas["SessionSuggestions"];
export type Basis = Schemas["Basis"];
export type BasisMix = Schemas["BasisMix"];
export type Discover = Schemas["DiscoverOut"];
export type GuidePiece = Schemas["GuidePiece"];
export type Swatch = Schemas["ColourSwatch"];
export type PieceColours = Schemas["PieceColours"];
export type ColourRole = Schemas["PieceColour"]["role"];
export type FamilyRow = Schemas["FamilyRow"];

/** Similarity weights and the owner's near-duplicate threshold; unset values use defaults. */
export interface SimilarityParams {
  palette?: number;
  texture?: number;
  threshold?: number | null;
}

function simQuery(p: SimilarityParams, extra: Record<string, string | number> = {}): string {
  const q = new URLSearchParams();
  for (const [k, v] of Object.entries({ ...extra, ...p }))
    if (v !== undefined && v !== null) q.set(k, String(v));
  const s = q.toString();
  return s ? `?${s}` : "";
}

export interface ItemFilters {
  type?: ItemType;
  print_family?: PrintFamily;
  category?: string;
  q?: string;
}

/** An error the API explained; `message` is safe to show to the owner. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

interface ValidationIssue {
  loc: Array<string | number>;
  msg: string;
}

interface RuleErrorLike {
  line: number | null;
  message: string;
}

async function errorFrom(res: Response): Promise<ApiError> {
  let message = `HTTP ${res.status}`;
  try {
    const body = (await res.json()) as {
      detail?:
        | string
        | ValidationIssue[]
        | { message: string; errors?: RuleErrorLike[]; reasons?: string[] };
    };
    if (typeof body.detail === "string") message = body.detail;
    else if (body.detail && !Array.isArray(body.detail))
      message = [
        body.detail.message,
        ...(body.detail.errors ?? []).map((e) => `${e.line ? `line ${e.line}: ` : ""}${e.message}`),
        ...(body.detail.reasons ?? []),
      ].join("; ");
    else if (Array.isArray(body.detail))
      message = body.detail
        .map((d) => `${String(d.loc[d.loc.length - 1])}: ${d.msg.replace(/^Value error, /, "")}`)
        .join("; ");
  } catch {
    /* not JSON */
  }
  return new ApiError(res.status, message);
}

/** Fired after anything that can change the collection or its results, so views that
 * summarise it (the masthead status line) read it again. */
export const LAB_CHANGED = "wardrobe-lab:changed";

export function notifyLabChanged(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(LAB_CHANGED));
}

/** All API calls go to /api on the same origin; Vite proxies them to 127.0.0.1:8000. */
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { Accept: "application/json", ...init.headers },
  });
  if (!res.ok) throw await errorFrom(res);
  const method = (init.method ?? "GET").toUpperCase();
  if (method !== "GET" && method !== "HEAD") notifyLabChanged();
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

function query(filters: ItemFilters): string {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(filters)) if (v) params.set(k, String(v));
  const s = params.toString();
  return s ? `?${s}` : "";
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { "Content-Type": "application/json" },
  body: JSON.stringify(body),
});

/** `?photo=` for an item route: one of its photographs; none means the primary one. */
function pq(photo?: number): string {
  return photo === undefined ? "" : `?photo=${photo}`;
}

export const api = {
  health: (signal?: AbortSignal) => request<Health>("/health", { signal }),
  vocabulary: (signal?: AbortSignal) => request<Vocabulary>("/vocabulary", { signal }),
  listItems: (filters: ItemFilters = {}, signal?: AbortSignal) =>
    request<Item[]>(`/items${query(filters)}`, { signal }),
  getItem: (id: number, signal?: AbortSignal) => request<Item>(`/items/${id}`, { signal }),
  uploadItems: (files: File[]) => {
    const form = new FormData();
    for (const f of files) form.append("files", f, f.name);
    return request<UploadResult>("/items", { method: "POST", body: form });
  },
  updateRecord: (id: number, update: RecordUpdate) =>
    request<Item>(`/items/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(update),
    }),
  deleteItem: (id: number) => request<void>(`/items/${id}`, { method: "DELETE" }),
  /** Another photograph of the same piece (M14): its back, or a close detail. */
  addPhoto: (id: number, file: File, kind: PhotoKind) => {
    const form = new FormData();
    form.append("file", file, file.name);
    form.append("kind", kind);
    return request<Item>(`/items/${id}/photos`, { method: "POST", body: form });
  },
  updatePhoto: (photoId: number, update: { kind?: PhotoKind; is_primary?: true }) =>
    request<Item>(`/photos/${photoId}`, json("PATCH", update)),
  deletePhoto: (photoId: number) => request<Item>(`/photos/${photoId}`, { method: "DELETE" }),
  getColour: (id: number, signal?: AbortSignal, photo?: number) =>
    request<ColourResult>(`/items/${id}/colour${pq(photo)}`, { signal }),
  runColour: (id: number, k: number | null, photo?: number) =>
    request<ColourResult>(`/items/${id}/colour${pq(photo)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ k }),
    }),
  methods: (signal?: AbortSignal) => request<Method[]>("/methods", { signal }),
  getPrint: (id: number, signal?: AbortSignal, photo?: number) =>
    request<PrintResult>(`/items/${id}/print${pq(photo)}`, { signal }),
  printIndex: (weights: Record<string, number> = {}, signal?: AbortSignal) => {
    const q = new URLSearchParams();
    for (const [k, v] of Object.entries(weights)) q.append("weights", `${k}:${v}`);
    const s = q.toString();
    return request<PrintIndex>(`/collection/print${s ? `?${s}` : ""}`, { signal });
  },
  similarity: (p: SimilarityParams = {}, signal?: AbortSignal) =>
    request<Similarity>(`/similarity${simQuery(p)}`, { signal }),
  neighbours: (id: number, p: SimilarityParams = {}, signal?: AbortSignal) =>
    request<Neighbours>(
      `/items/${id}/neighbours${simQuery({ palette: p.palette, texture: p.texture })}`,
      { signal },
    ),
  compare: (a: number, b: number, p: SimilarityParams = {}, signal?: AbortSignal) =>
    request<Compare>(
      `/similarity/compare${simQuery({ palette: p.palette, texture: p.texture }, { a, b })}`,
      { signal },
    ),
  experiments: (signal?: AbortSignal) => request<Experiment[]>("/experiments", { signal }),
  findings: async (experiment: string, signal?: AbortSignal) => {
    // Opening the findings computes them when the collection changed: say so.
    const f = await request<Findings>(`/experiments/${experiment}/findings`, { signal });
    notifyLabChanged();
    return f;
  },
  experimentStatus: (experiment: string, signal?: AbortSignal) =>
    request<ExperimentStatus>(`/experiments/${experiment}/status`, { signal }),
  rules: (signal?: AbortSignal) => request<RuleSet>("/styling/rules", { signal }),
  defaultRules: (signal?: AbortSignal) =>
    request<{ yaml: string }>("/styling/rules/default", { signal }),
  saveRules: (yaml: string) => request<RuleSet>("/styling/rules", json("PUT", { yaml })),
  previewRules: (yaml: string, signal?: AbortSignal) =>
    request<RulesPreview>("/styling/rules/preview", { ...json("POST", { yaml }), signal }),
  discover: (signal?: AbortSignal) => request<Discover>("/guide/discover", { signal }),
  /** Correct one measured colour of a piece to base or accent; null returns it to the rule. */
  setColourRole: (itemId: number, hex: string, role: ColourRole | null) =>
    request<void>(`/guide/colour-roles/${itemId}`, json("PUT", { hex, role })),
  analysePending: () => request<{ queued: number }>("/analysis/pending", { method: "POST" }),
  outfits: (signal?: AbortSignal) => request<Outfits>("/outfits", { signal }),
  evaluateOutfit: (itemIds: number[]) =>
    request<Evaluation>("/outfits/evaluate", json("POST", { item_ids: itemIds })),
  outfitFeedback: (itemIds: number[], verdict: FeedbackVerdict, recommendation: number | null) =>
    request<unknown>(
      "/outfits/feedback",
      json("POST", { item_ids: itemIds, verdict, recommendation_id: recommendation }),
    ),
  listMasks: (id: number, signal?: AbortSignal, photo?: number) =>
    request<MaskDetail[]>(`/items/${id}/masks${pq(photo)}`, { signal }),
  rerunIsolation: (id: number, photo?: number) =>
    request<MaskDetail>(`/items/${id}/masks/auto${pq(photo)}`, { method: "POST" }),
  correctMask: (id: number, correction: MaskCorrection, photo?: number) =>
    request<MaskDetail>(`/items/${id}/masks${pq(photo)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(correction),
    }),
  /** The mask the operations give, computed and returned without storing anything. */
  previewMaskEdit: async (
    id: number,
    baseVersion: number | null,
    ops: MaskEditOp[],
    signal?: AbortSignal,
    photo?: number,
  ): Promise<MaskPreview> => {
    const res = await fetch(`/api/items/${id}/masks/edit/preview${pq(photo)}`, {
      method: "POST",
      signal,
      headers: { Accept: "image/png", "Content-Type": "application/json" },
      body: JSON.stringify({ base_version: baseVersion, ops }),
    });
    if (!res.ok) throw await errorFrom(res);
    return {
      blob: await res.blob(),
      pixels: Number(res.headers.get("X-Mask-Pixels") ?? 0),
      coverage: Number(res.headers.get("X-Mask-Coverage") ?? 0),
      durationMs: Number(res.headers.get("X-Mask-Duration-Ms") ?? 0),
    };
  },
  saveMaskEdit: (id: number, baseVersion: number | null, ops: MaskEditOp[], photo?: number) =>
    request<MaskDetail>(`/items/${id}/masks/edit${pq(photo)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ base_version: baseVersion, ops }),
    }),
  confirmMask: (id: number, version: number, photo?: number) =>
    request<MaskDetail>(`/items/${id}/masks/${version}/confirmation${pq(photo)}`, {
      method: "PUT",
    }),
  withdrawConfirmation: (id: number, version: number, photo?: number) =>
    request<MaskDetail>(`/items/${id}/masks/${version}/confirmation${pq(photo)}`, {
      method: "DELETE",
    }),
  useMaskVersion: (id: number, version: number, photo?: number) =>
    request<MaskDetail>(`/items/${id}/masks/current${pq(photo)}`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ version }),
    }),
  templates: (signal?: AbortSignal) => request<Template[]>("/studio/templates", { signal }),
  listStoryboards: (signal?: AbortSignal) =>
    request<Storyboard[]>("/studio/storyboards", { signal }),
  getStoryboard: (id: number, signal?: AbortSignal) =>
    request<Storyboard>(`/studio/storyboards/${id}`, { signal }),
  createStoryboard: (title: string) =>
    request<Storyboard>("/studio/storyboards", json("POST", { title, experiment_id: "e001" })),
  updateStoryboard: (id: number, update: StoryboardUpdate) =>
    request<Storyboard>(`/studio/storyboards/${id}`, json("PATCH", update)),
  deleteStoryboard: (id: number) =>
    request<void>(`/studio/storyboards/${id}`, { method: "DELETE" }),
  addScene: (
    boardId: number,
    template: string,
    itemId: number | null = null,
    itemIds: number[] | null = null,
    finding: string | null = null,
    recommendation: number | null = null,
    mediaId: number | null = null,
  ) =>
    request<Storyboard>(
      `/studio/storyboards/${boardId}/scenes`,
      json(
        "POST",
        finding
          ? { template, finding }
          : recommendation !== null
            ? { template, recommendation }
            : itemIds
              ? { template, item_ids: itemIds }
              : mediaId !== null
                ? { template, media_id: mediaId }
                : { template, item_id: itemId },
      ),
    ),
  defaultStoryboard: (experiment = "e001") =>
    request<Storyboard>(`/studio/storyboards/default?experiment=${experiment}`, {
      method: "POST",
    }),
  duplicateStoryboard: (id: number) =>
    request<Storyboard>(`/studio/storyboards/${id}/duplicate`, { method: "POST" }),
  listMedia: (signal?: AbortSignal) => request<Media[]>("/studio/media", { signal }),
  uploadMedia: (file: Blob, name: string) => {
    const form = new FormData();
    form.append("file", file, name);
    return request<Media>("/studio/media", { method: "POST", body: form });
  },
  listSessions: (signal?: AbortSignal) => request<PhotoSession[]>("/sessions", { signal }),
  sessionSuggestions: (signal?: AbortSignal) =>
    request<SessionSuggestions>("/sessions/suggestions", { signal }),
  /** A session of these photographs (ids of photographs, not specimens, since M14). */
  createSession: (name: string, photoIds: number[], notes: string | null = null) =>
    request<PhotoSession>("/sessions", json("POST", { name, notes, photo_ids: photoIds })),
  updateSession: (
    id: number,
    update: { name?: string; notes?: string | null; add?: number[]; remove?: number[] },
  ) => request<PhotoSession>(`/sessions/${id}`, json("PATCH", update)),
  deleteSession: (id: number) => request<void>(`/sessions/${id}`, { method: "DELETE" }),
  cardFromPhoto: (id: number, photoId: number, rect: CardRect) =>
    request<PhotoSession>(`/sessions/${id}/card`, json("POST", { photo_id: photoId, rect })),
  cardFromUpload: (id: number, file: File, rect: CardRect) => {
    const form = new FormData();
    form.append("file", file, file.name);
    for (const [k, v] of Object.entries(rect)) form.append(k, String(v));
    return request<PhotoSession>(`/sessions/${id}/card/upload`, { method: "POST", body: form });
  },
  deleteMedia: (id: number) => request<void>(`/studio/media/${id}`, { method: "DELETE" }),
  createRender: (body: RenderCreate) => request<Render>("/studio/renders", json("POST", body)),
  putFrames: (
    id: number,
    sceneId: number,
    layer: "video" | "overlay",
    start: number,
    count: number,
    png: Blob,
  ) =>
    request<{ received: number }>(
      `/studio/renders/${id}/frames?scene_id=${sceneId}&layer=${layer}&start=${start}&count=${count}`,
      { method: "PUT", headers: { "Content-Type": "image/png" }, body: png },
    ),
  encodeRender: (id: number) => request<Render>(`/studio/renders/${id}/encode`, { method: "POST" }),
  getRender: (id: number, signal?: AbortSignal) =>
    request<Render>(`/studio/renders/${id}`, { signal }),
  orderScenes: (boardId: number, sceneIds: number[]) =>
    request<Storyboard>(
      `/studio/storyboards/${boardId}/order`,
      json("PUT", { scene_ids: sceneIds }),
    ),
  updateScene: (id: number, update: SceneUpdate) =>
    request<Scene>(`/studio/scenes/${id}`, json("PATCH", update)),
  updateBindings: (id: number) =>
    request<Scene>(`/studio/scenes/${id}/update-bindings`, { method: "POST" }),
  deleteScene: (id: number) => request<void>(`/studio/scenes/${id}`, { method: "DELETE" }),
  /** Show another photograph of the specimen on this scene (pinned to its results). */
  setScenePhoto: (id: number, photoId: number) =>
    request<Scene>(`/studio/scenes/${id}/photo`, json("PUT", { photo_id: photoId })),
};
