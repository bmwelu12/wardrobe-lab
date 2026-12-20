import { useSearchParams } from "react-router-dom";
import type { ItemFilters, ItemType, PrintFamily } from "../../api/client";

/** Filters live in the URL, so a filtered view can be linked to (REQUIREMENTS R6.3). */
export function useFilters() {
  const [params, setParams] = useSearchParams();
  const filters: ItemFilters = {
    type: (params.get("type") as ItemType | null) ?? undefined,
    print_family: (params.get("print_family") as PrintFamily | null) ?? undefined,
    category: params.get("category") ?? undefined,
    q: params.get("q") ?? undefined,
  };
  const setFilter = (key: keyof ItemFilters, value: string) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  const clear = () => setParams(new URLSearchParams(), { replace: true });
  const active = Object.values(filters).some(Boolean);
  return { filters, setFilter, clear, active, key: params.toString() };
}
