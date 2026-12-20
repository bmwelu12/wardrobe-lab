import { useEffect, useState } from "react";
import type { SimilarityParams } from "../../api/client";

const STORE = "wardrobe-lab.similarity";

function load(): SimilarityParams {
  try {
    const raw = JSON.parse(localStorage.getItem(STORE) ?? "{}") as Record<string, unknown>;
    const out: SimilarityParams = {};
    for (const k of ["palette", "texture"] as const) {
      const v = raw[k];
      if (typeof v === "number" && v >= 0 && v <= 10) out[k] = v;
    }
    const t = raw.threshold;
    if (typeof t === "number" && t >= 0 && t <= 1) out.threshold = t;
    return out;
  } catch {
    return {};
  }
}

/** Weights and threshold, shared by the Similarity, Compare and Specimen pages. */
export function useSimilarityParams() {
  const [params, setParams] = useState<SimilarityParams>(load);
  const key = JSON.stringify(params);
  useEffect(() => localStorage.setItem(STORE, key), [key]);
  return [params, setParams, key] as const;
}

export const label = (n: number) => `No. ${String(n).padStart(3, "0")}`;
export const short = (n: number) => String(n).padStart(3, "0");
