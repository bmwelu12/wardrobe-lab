import { useCallback, useEffect, useState } from "react";

export type AsyncState<T> =
  | { state: "idle" }
  | { state: "loading" }
  | { state: "ready"; data: T }
  | { state: "error"; error: string };

/**
 * Run `load` when `key` changes; `reload()` runs it again. Responses from an
 * outdated key are discarded.
 */
/** Load data for `key`; a `null` key loads nothing and clears earlier data. */
export function useAsync<T>(load: (signal: AbortSignal) => Promise<T>, key: string | null) {
  const [result, setResult] = useState<AsyncState<T>>({ state: "loading" });
  const [tick, setTick] = useState(0);
  useEffect(() => {
    if (key === null) {
      setResult({ state: "idle" });
      return;
    }
    const ctrl = new AbortController();
    setResult((r) => (r.state === "ready" ? r : { state: "loading" }));
    load(ctrl.signal)
      .then((data) => setResult({ state: "ready", data }))
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted)
          setResult({ state: "error", error: e instanceof Error ? e.message : String(e) });
      });
    return () => ctrl.abort();
    // `load` is expected to change with `key`; `key` is the dependency.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, tick]);
  const reload = useCallback(() => setTick((t) => t + 1), []);
  /** Replace the data with a value the caller already has (e.g. a PATCH response). */
  const replace = useCallback((data: T) => setResult({ state: "ready", data }), []);
  return [result, reload, replace] as const;
}
