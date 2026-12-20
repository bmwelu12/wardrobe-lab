import { useState, type FormEvent } from "react";
import type { Item, ItemRecord, RecordUpdate, Vocabulary } from "../../api/client";
import { Button, Select, StatementMarker, TextArea, TextInput } from "../../design";
import { printLabel, typeLabel } from "../labels";

type FieldKey = keyof RecordUpdate & keyof ItemRecord;
const FIELDS: FieldKey[] = [
  "name",
  "type",
  "category",
  "print_family",
  "brand",
  "acquired_on",
  "price",
  "times_worn",
  "notes",
];

type Draft = Record<FieldKey, string>;

const toDraft = (r: ItemRecord): Draft =>
  Object.fromEntries(FIELDS.map((f) => [f, r[f] == null ? "" : String(r[f])])) as Draft;

/** Only the fields the owner changed, converted to API types. */
export function changedFields(record: ItemRecord, draft: Draft): RecordUpdate {
  const original = toDraft(record);
  const update: Record<string, unknown> = {};
  for (const f of FIELDS) {
    if (draft[f].trim() === original[f].trim()) continue;
    const v = draft[f].trim();
    if (v === "") update[f] = null;
    else if (f === "times_worn") update[f] = Number(v);
    else update[f] = v;
  }
  return update as RecordUpdate;
}

export function RecordForm({
  item,
  vocabulary,
  onSave,
}: {
  item: Item;
  vocabulary: Vocabulary | undefined;
  /** Persist the update and return the saved item. */
  onSave: (update: RecordUpdate) => Promise<Item>;
}) {
  const [draft, setDraft] = useState<Draft>(() => toDraft(item.record));
  const [state, setState] = useState<
    { s: "idle" } | { s: "saving" } | { s: "saved" } | { s: "error"; msg: string }
  >({ s: "idle" });
  const set = (f: FieldKey) => (e: { target: { value: string } }) => {
    setDraft((d) => ({ ...d, [f]: e.target.value }));
    setState({ s: "idle" });
  };
  const update = changedFields(item.record, draft);
  const dirty = Object.keys(update).length > 0;
  const suggestions = draft.type
    ? (vocabulary?.category_suggestions[draft.type as keyof Vocabulary["category_suggestions"]] ??
      [])
    : Object.values(vocabulary?.category_suggestions ?? {}).flat();

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    if (!dirty) return;
    setState({ s: "saving" });
    try {
      const saved = await onSave(update);
      // Show the record as the API stored it (trimmed, lower-cased category…).
      setDraft(toDraft(saved.record));
      setState({ s: "saved" });
    } catch (err) {
      setState({ s: "error", msg: err instanceof Error ? err.message : String(err) });
    }
  };

  return (
    <form onSubmit={submit} aria-label="Owner's record" className="flex flex-col gap-6">
      <div className="flex items-baseline justify-between border-b border-bone pb-2">
        <p className="font-display text-lead italic text-black">The record</p>
        <StatementMarker kind="recorded" />
      </div>
      <p className="font-mono text-label text-taupe">
        Entered by you. Nothing here is measured, and analysis never changes it.
      </p>
      <TextInput label="Name" value={draft.name} onChange={set("name")} maxLength={200} />
      <div className="grid grid-cols-2 gap-6">
        <Select
          label="Type"
          value={draft.type}
          onChange={set("type")}
          options={(vocabulary?.types ?? []).map((t) => ({ value: t, label: typeLabel[t] }))}
        />
        <TextInput
          label="Category"
          value={draft.category}
          onChange={set("category")}
          list="category-suggestions"
          maxLength={80}
        />
        <datalist id="category-suggestions">
          {suggestions.map((c) => (
            <option key={c} value={c} />
          ))}
        </datalist>
      </div>
      <Select
        label="Print family"
        value={draft.print_family}
        onChange={set("print_family")}
        options={(vocabulary?.print_families ?? []).map((p) => ({
          value: p,
          label: printLabel[p],
        }))}
      />
      <div className="grid grid-cols-2 gap-6">
        <TextInput label="Brand" value={draft.brand} onChange={set("brand")} maxLength={120} />
        <TextInput
          label="Acquired on"
          type="date"
          value={draft.acquired_on}
          onChange={set("acquired_on")}
        />
        <TextInput
          label="Price"
          type="number"
          min={0}
          step="0.01"
          inputMode="decimal"
          value={draft.price}
          onChange={set("price")}
        />
        <TextInput
          label="Times worn"
          type="number"
          min={0}
          step={1}
          inputMode="numeric"
          value={draft.times_worn}
          onChange={set("times_worn")}
        />
      </div>
      <TextArea label="Notes" value={draft.notes} onChange={set("notes")} maxLength={5000} />
      <div className="flex items-center gap-6">
        <Button type="submit" disabled={!dirty || state.s === "saving"}>
          {state.s === "saving" ? "Saving…" : "Save record"}
        </Button>
        <span role="status" className="font-mono text-label">
          {state.s === "saved" && <span className="text-espresso">Saved.</span>}
          {state.s === "error" && <span className="text-oxblood">{state.msg}</span>}
          {state.s === "idle" && dirty && <span className="text-taupe">Unsaved changes</span>}
        </span>
      </div>
    </form>
  );
}
