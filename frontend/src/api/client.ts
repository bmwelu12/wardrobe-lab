import type { components } from "./schema";

type Schemas = components["schemas"];
export type Health = Schemas["Health"];
export type Item = Schemas["ItemOut"];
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
export type ColourResult = Schemas["ColourResult"];
export type ColourValues = Schemas["ColourValues"];
export type ColourCluster = Schemas["ColourCluster"];
export type ColourSummary = Schemas["ColourSummary"];
export type Method = Schemas["MethodOut"];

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

async function errorFrom(res: Response): Promise<ApiError> {
  let message = `HTTP ${res.status}`;
  try {
    const body = (await res.json()) as { detail?: string | ValidationIssue[] };
    if (typeof body.detail === "string") message = body.detail;
    else if (Array.isArray(body.detail))
      message = body.detail
        .map((d) => `${String(d.loc[d.loc.length - 1])}: ${d.msg.replace(/^Value error, /, "")}`)
        .join("; ");
  } catch {
    /* not JSON */
  }
  return new ApiError(res.status, message);
}

/** All API calls go to /api on the same origin; Vite proxies them to 127.0.0.1:8000. */
async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const res = await fetch(`/api${path}`, {
    ...init,
    headers: { Accept: "application/json", ...init.headers },
  });
  if (!res.ok) throw await errorFrom(res);
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

function query(filters: ItemFilters): string {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries(filters)) if (v) params.set(k, String(v));
  const s = params.toString();
  return s ? `?${s}` : "";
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
  getColour: (id: number, signal?: AbortSignal) =>
    request<ColourResult>(`/items/${id}/colour`, { signal }),
  runColour: (id: number, k: number | null) =>
    request<ColourResult>(`/items/${id}/colour`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ k }),
    }),
  methods: (signal?: AbortSignal) => request<Method[]>("/methods", { signal }),
  listMasks: (id: number, signal?: AbortSignal) =>
    request<MaskDetail[]>(`/items/${id}/masks`, { signal }),
  rerunIsolation: (id: number) =>
    request<MaskDetail>(`/items/${id}/masks/auto`, { method: "POST" }),
  correctMask: (id: number, correction: MaskCorrection) =>
    request<MaskDetail>(`/items/${id}/masks`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(correction),
    }),
  useMaskVersion: (id: number, version: number) =>
    request<MaskDetail>(`/items/${id}/masks/current`, {
      method: "PUT",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ version }),
    }),
};
