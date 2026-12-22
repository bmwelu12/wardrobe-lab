import { useRef, useState } from "react";
import { api, type Item, type Photo, type PhotoKind } from "../../../api/client";
import { Button, Select } from "../../../design";
import { REVIEW_LABEL } from "../isolation/IsolationSection";
import { KIND_LABEL, photoLabel } from "./photos";

const KINDS: PhotoKind[] = ["front", "back", "detail"];
const KIND_OPTIONS = KINDS.map((k) => ({ value: k, label: KIND_LABEL[k] }));

/**
 * The photographs of a specimen (M14): front, back and detail views. Each is isolated and
 * measured on its own; the kind, recorded by the owner, decides which measurements the
 * specimen's aggregate reads from it.
 */
export function PhotoStrip({
  item,
  selected,
  onSelect,
  onChanged,
}: {
  item: Item;
  selected: Photo;
  onSelect: (photoId: number, from?: Item) => void;
  onChanged: (item: Item) => void;
}) {
  const [kind, setKind] = useState<PhotoKind>("detail");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirmRemove, setConfirmRemove] = useState(false);
  const fileRef = useRef<HTMLInputElement>(null);

  const act = async (run: () => Promise<Item>, select?: (it: Item) => number) => {
    setBusy(true);
    setError(null);
    try {
      const it = await run();
      onChanged(it);
      if (select) onSelect(select(it), it);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
      setConfirmRemove(false);
    }
  };

  const add = (file: File) =>
    act(
      () => api.addPhoto(item.id, file, kind),
      (it) => Math.max(...it.photos.map((p) => p.id)),
    );

  return (
    <section aria-label="Photographs" className="flex flex-col gap-4" data-testid="photo-strip">
      <div className="flex flex-wrap items-baseline justify-between gap-4 border-b border-bone pb-2">
        <p className="label text-black">
          Photographs · {item.photos.length}
          {item.photos.length > 1 && item.review.photos_to_review > 0 && (
            <span className="text-oxblood"> · {item.review.photos_to_review} to review</span>
          )}
        </p>
        <p className="font-mono text-label text-taupe">Kind recorded by you</p>
      </div>

      <ul className="flex flex-wrap gap-4">
        {item.photos.map((p) => {
          const active = p.id === selected.id;
          const review = p.isolation.review;
          const settled = review === "analysis_complete";
          return (
            <li key={p.id}>
              <button
                type="button"
                onClick={() => onSelect(p.id)}
                aria-pressed={active}
                aria-label={`${photoLabel(p)}${p.is_primary ? ", primary" : ""}: ${REVIEW_LABEL[review]}`}
                className={`flex w-28 flex-col gap-1.5 border-b-2 pb-1.5 text-left ${active ? "border-oxblood" : "border-transparent hover:border-bone"}`}
              >
                <span className="flex h-28 items-center justify-center bg-ivory-deep">
                  <img
                    src={p.files.thumb}
                    alt=""
                    className="max-h-full max-w-full object-contain"
                  />
                </span>
                <span className="label text-black">
                  {KIND_LABEL[p.kind]}
                  {p.is_primary && <span className="text-taupe"> · primary</span>}
                </span>
                <span className={`font-mono text-label ${settled ? "text-taupe" : "text-oxblood"}`}>
                  {REVIEW_LABEL[review]}
                </span>
              </button>
            </li>
          );
        })}
      </ul>

      <div className="flex flex-wrap items-end gap-x-8 gap-y-4">
        {item.photos.length > 1 && (
          <Select
            label={`Kind of photo ${selected.id}`}
            options={KIND_OPTIONS}
            value={selected.kind}
            disabled={busy}
            onChange={(e) => {
              const k = e.target.value as PhotoKind | "";
              if (k) void act(() => api.updatePhoto(selected.id, { kind: k }));
            }}
            className="w-36"
          />
        )}
        {!selected.is_primary && (
          <Button
            variant="text"
            disabled={busy}
            onClick={() => act(() => api.updatePhoto(selected.id, { is_primary: true }))}
          >
            Make primary
          </Button>
        )}
        {item.photos.length > 1 &&
          (confirmRemove ? (
            <span className="flex items-baseline gap-4">
              <span className="font-mono text-label text-oxblood">
                Remove {photoLabel(selected)} and what was measured on it?
              </span>
              <Button
                variant="text"
                disabled={busy}
                onClick={() =>
                  act(
                    () => api.deletePhoto(selected.id),
                    (it) => it.primary_photo_id,
                  )
                }
              >
                Remove
              </Button>
              <Button variant="text" onClick={() => setConfirmRemove(false)}>
                Keep
              </Button>
            </span>
          ) : (
            <Button variant="text" disabled={busy} onClick={() => setConfirmRemove(true)}>
              Remove this photograph
            </Button>
          ))}
      </div>

      <div className="flex flex-wrap items-end gap-6 border-t border-bone pt-4">
        <Select
          label="Add a photograph of"
          options={KIND_OPTIONS}
          value={kind}
          onChange={(e) => setKind((e.target.value || "detail") as PhotoKind)}
          className="w-36"
        />
        <input
          ref={fileRef}
          type="file"
          accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif"
          className="sr-only"
          aria-label="Photograph to add"
          data-testid="add-photo-input"
          onChange={(e) => {
            const f = e.target.files?.[0];
            e.target.value = "";
            if (f) void add(f);
          }}
        />
        <Button disabled={busy} onClick={() => fileRef.current?.click()}>
          {busy ? "Working…" : "Add photograph"}
        </Button>
        <p className="max-w-prose text-caption text-espresso">
          A back view adds to the palette; a close detail of the print is used for print and
          texture. Stored on this machine only, like every photograph.
        </p>
      </div>
      {error && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {error}
        </p>
      )}
    </section>
  );
}
