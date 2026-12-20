import type { ItemFilters, Vocabulary } from "../../api/client";
import { Select, TextInput } from "../../design";
import { capitalise, printLabel, typeLabel } from "../labels";

export function Filters({
  vocabulary,
  categories,
  filters,
  setFilter,
  clear,
  active,
}: {
  vocabulary: Vocabulary | undefined;
  categories: string[];
  filters: ItemFilters;
  setFilter: (key: keyof ItemFilters, value: string) => void;
  clear: () => void;
  active: boolean;
}) {
  return (
    <form
      role="search"
      aria-label="Filter the archive"
      className="grid grid-cols-2 items-end gap-x-8 gap-y-4 md:grid-cols-[1fr_1fr_1fr_1.5fr_auto]"
      onSubmit={(e) => e.preventDefault()}
    >
      <Select
        label="Type"
        placeholder="All types"
        value={filters.type ?? ""}
        onChange={(e) => setFilter("type", e.target.value)}
        options={(vocabulary?.types ?? []).map((t) => ({ value: t, label: typeLabel[t] }))}
      />
      <Select
        label="Print family"
        placeholder="All prints"
        value={filters.print_family ?? ""}
        onChange={(e) => setFilter("print_family", e.target.value)}
        options={(vocabulary?.print_families ?? []).map((p) => ({
          value: p,
          label: printLabel[p],
        }))}
      />
      <Select
        label="Category"
        placeholder="All categories"
        value={filters.category ?? ""}
        onChange={(e) => setFilter("category", e.target.value)}
        options={categories.map((c) => ({ value: c, label: capitalise(c) }))}
      />
      <TextInput
        label="Search"
        type="search"
        placeholder="Name, brand, notes"
        value={filters.q ?? ""}
        onChange={(e) => setFilter("q", e.target.value)}
      />
      <button
        type="button"
        onClick={clear}
        disabled={!active}
        className="label pb-2 text-oxblood underline underline-offset-4 disabled:text-taupe disabled:no-underline"
      >
        Clear
      </button>
    </form>
  );
}
