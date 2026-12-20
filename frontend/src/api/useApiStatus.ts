import { useEffect, useState } from "react";
import { api, type Health } from "./client";

export type ApiStatus =
  | { state: "checking" }
  | { state: "connected"; health: Health }
  | { state: "offline"; error: string };

export function useApiStatus(): ApiStatus {
  const [status, setStatus] = useState<ApiStatus>({ state: "checking" });
  useEffect(() => {
    const ctrl = new AbortController();
    api
      .health(ctrl.signal)
      .then((health) => setStatus({ state: "connected", health }))
      .catch((e: unknown) => {
        if (!ctrl.signal.aborted) setStatus({ state: "offline", error: String(e) });
      });
    return () => ctrl.abort();
  }, []);
  return status;
}
