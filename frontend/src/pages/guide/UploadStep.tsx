import { WEB } from "../../web/mode";
import { useRef, useState } from "react";
import {
  api,
  type Item,
  type ItemType,
  type PrintFamily,
  type UploadResult,
} from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { UploadReport } from "../archive/UploadReport";
import { UploadZone } from "../archive/UploadZone";
import { NextStep, StepHeader } from "./steps";
import { needsDetails, pieceName } from "./stage";
import { fresh, PieceActions } from "./PieceActions";

const TYPES: Array<{ value: ItemType; label: string }> = [
  { value: "garment", label: "Clothing" },
  { value: "shoe", label: "Shoes" },
  { value: "bag", label: "Bag" },
  { value: "accessory", label: "Accessory" },
];

const FAMILIES: Array<{ value: PrintFamily; label: string }> = [
  { value: "leopard", label: "Leopard" },
  { value: "cheetah", label: "Cheetah" },
  { value: "jaguar", label: "Jaguar" },
  { value: "zebra", label: "Zebra" },
  { value: "tiger", label: "Tiger" },
  { value: "snake", label: "Snake" },
  { value: "giraffe", label: "Giraffe" },
  { value: "cow", label: "Cow" },
  { value: "fawn", label: "Fawn" },
  { value: "other", label: "Other animal" },
  { value: "none", label: "No print" },
];

function Choice<T extends string>({
  legend,
  options,
  value,
  onChange,
  disabled,
}: {
  legend: string;
  options: Array<{ value: T; label: string }>;
  value: T | null | undefined;
  onChange: (v: T) => void;
  disabled?: boolean;
}) {
  return (
    <fieldset className="flex flex-col gap-2" disabled={disabled}>
      <legend className="label mb-2 text-taupe">{legend}</legend>
      <div className="flex flex-wrap gap-2">
        {options.map((o) => {
          const on = value === o.value;
          return (
            <button
              key={o.value}
              type="button"
              aria-pressed={on}
              onClick={() => onChange(o.value)}
              className={`border px-3 py-1.5 font-mono text-caption transition-colors ${
                on
                  ? "border-black bg-black text-ivory"
                  : "border-bone text-espresso hover:border-oxblood hover:text-oxblood"
              }`}
            >
              {o.label}
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

export function PieceDetails({
  item,
  suggestions,
  onSaved,
  onChanged,
}: {
  item: Item;
  suggestions: Record<string, string[]>;
  onSaved: (item: Item) => void;
  onChanged: () => void;
}) {
  const [saving, setSaving] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const rec = item.record;
  // Saves run one after another, in the order made, and never block the controls: leaving
  // the name field to click a button saves both, and the last answer is the newest record.
  const queue = useRef<Promise<void>>(Promise.resolve());
  const save = (update: Parameters<typeof api.updateRecord>[1]) => {
    setSaving((n) => n + 1);
    setError(null);
    queue.current = queue.current.then(async () => {
      try {
        onSaved(await api.updateRecord(item.id, update));
      } catch (e) {
        setError(e instanceof Error ? e.message : String(e));
      } finally {
        setSaving((n) => n - 1);
      }
    });
    return queue.current;
  };
  const listId = `categories-${item.id}`;
  const cats = rec.type ? (suggestions[rec.type] ?? []) : [];
  const missing = needsDetails(item);
  return (
    <article
      data-testid={`piece-${item.id}`}
      className="grid gap-6 border-t border-bone py-6 md:grid-cols-[160px_1fr]"
    >
      <img
        src={fresh(item.files.thumb, item)}
        alt={`Photograph of ${pieceName({ catalogue_number: item.catalogue_number, name: rec.name })}`}
        className="aspect-square w-full bg-ivory-deep object-contain md:w-40"
      />
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <p className="font-display text-h3 leading-tight text-black">
            {pieceName({ catalogue_number: item.catalogue_number, name: rec.name })}
          </p>
          <p className={`label ${missing ? "text-oxblood" : "text-taupe"}`} role="status">
            {saving > 0 ? "Saving…" : missing ? "Needs details" : "Details saved"}
          </p>
        </div>
        <label className="flex max-w-md flex-col gap-1">
          <span className="label text-taupe">Name (optional)</span>
          <input
            defaultValue={rec.name ?? ""}
            placeholder="e.g. Leopard coat"
            onBlur={(e) => {
              const v = e.target.value.trim();
              if (v !== (rec.name ?? "")) void save({ name: v || null });
            }}
            className="border-b border-espresso bg-transparent py-1.5 font-serif text-body text-black outline-none focus:border-oxblood"
          />
        </label>
        <Choice
          legend="What is it?"
          options={TYPES}
          value={rec.type}
          onChange={(v) => void save({ type: v })}
        />
        {rec.type && (
          <label className="flex max-w-md flex-col gap-1">
            <span className="label text-taupe">Category (optional)</span>
            <input
              list={listId}
              defaultValue={rec.category ?? ""}
              key={`${item.id}-${rec.type}`}
              placeholder={cats[0] ? `e.g. ${cats[0]}` : ""}
              onBlur={(e) => {
                const v = e.target.value.trim();
                if (v !== (rec.category ?? "")) void save({ category: v || null });
              }}
              className="border-b border-espresso bg-transparent py-1.5 font-serif text-body text-black outline-none focus:border-oxblood"
            />
            <datalist id={listId}>
              {cats.map((c) => (
                <option key={c} value={c} />
              ))}
            </datalist>
          </label>
        )}
        <Choice
          legend="Animal print"
          options={FAMILIES}
          value={rec.print_family}
          onChange={(v) => void save({ print_family: v })}
        />
        {error && (
          <p role="alert" className="font-mono text-label text-oxblood">
            Not saved: {error}
          </p>
        )}
        <PieceActions item={item} onChanged={onChanged} />
      </div>
    </article>
  );
}

export function UploadStep() {
  const [items, reload, replace] = useAsync((s) => api.listItems({}, s), "guide-upload");
  const [vocab] = useAsync((s) => api.vocabulary(s), "guide-vocab");
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState<UploadResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  // Pieces described on this visit stay where they are, so the form does not jump away.
  const [touched, setTouched] = useState<Set<number>>(new Set());

  const upload = async (files: File[]) => {
    setBusy(true);
    setError(null);
    try {
      setReport(await api.uploadItems(files));
      reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  const list = items.state === "ready" ? items.data : [];
  const latest = useRef(list);
  latest.current = list;
  const missing = list.filter(needsDetails);
  const todo = list.filter((i) => needsDetails(i) || touched.has(i.id));
  const done = list.filter((i) => !needsDetails(i) && !touched.has(i.id));
  const suggestions = vocab.state === "ready" ? vocab.data.category_suggestions : {};
  const onSaved = (it: Item) => {
    setTouched((t) => new Set(t).add(it.id));
    replace(latest.current.map((x) => (x.id === it.id ? it : x)));
  };

  return (
    <div className="pb-16">
      <StepHeader
        n={1}
        title="Upload your pieces"
        lead={`Add a photograph of every garment, pair of shoes and accessory. Then tell the lab what each one is and which animal print it carries. Photographs stay on ${WEB ? "this device, in this browser" : "this computer"}.`}
      />
      <div className="mt-10 flex flex-col gap-4">
        <UploadZone onFiles={(f) => void upload(f)} busy={busy} />
        {error && (
          <p role="alert" className="font-mono text-label text-oxblood">
            Upload failed: {error}
          </p>
        )}
        {report && <UploadReport result={report} onDismiss={() => setReport(null)} />}
      </div>

      {items.state === "error" && (
        <p role="alert" className="mt-8 font-mono text-label text-oxblood">
          Could not load your pieces: {items.error}
        </p>
      )}

      {todo.length > 0 && (
        <section aria-labelledby="todo-h" className="mt-12">
          <h2 id="todo-h" className="font-display text-h3 text-black">
            {missing.length === 0
              ? "Described on this visit"
              : `Tell us about ${missing.length === 1 ? "this piece" : `these ${missing.length} pieces`}`}
          </h2>
          {todo.map((it) => (
            <PieceDetails
              key={it.id}
              item={it}
              suggestions={suggestions}
              onSaved={onSaved}
              onChanged={reload}
            />
          ))}
        </section>
      )}

      {done.length > 0 && (
        <section aria-labelledby="done-h" className="mt-12">
          <div className="flex flex-wrap items-baseline justify-between gap-4">
            <h2 id="done-h" className="font-display text-h3 text-black">
              {done.length} piece{done.length === 1 ? "" : "s"} ready
            </h2>
            <button
              type="button"
              className="label text-oxblood underline"
              onClick={() => setShowAll((v) => !v)}
            >
              {showAll ? "Hide details" : "Change, replace or delete"}
            </button>
          </div>
          {showAll ? (
            done.map((it) => (
              <PieceDetails
                key={it.id}
                item={it}
                suggestions={suggestions}
                onSaved={onSaved}
                onChanged={reload}
              />
            ))
          ) : (
            <ul className="mt-4 grid grid-cols-3 gap-3 sm:grid-cols-5 md:grid-cols-8">
              {done.map((it) => (
                <li key={it.id} className="flex flex-col gap-1">
                  <img
                    src={fresh(it.files.thumb, it)}
                    alt=""
                    className="aspect-square w-full bg-ivory-deep object-contain"
                  />
                  <span className="label text-espresso">
                    {pieceName({ catalogue_number: it.catalogue_number, name: it.record.name })}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      <NextStep
        n={1}
        ready={list.length > 0 && missing.length === 0}
        note={
          list.length === 0
            ? "Start by adding photographs."
            : missing.length
              ? `${missing.length} piece${missing.length === 1 ? " still needs" : "s still need"} a type and a print.`
              : "Every piece is described."
        }
      />
    </div>
  );
}
