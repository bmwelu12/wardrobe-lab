import { useRef, useState } from "react";
import { PLACE } from "../../web/mode";
import { api, type Item } from "../../api/client";
import { Button } from "../../design";
import { DeleteSpecimen } from "../specimen/DeleteSpecimen";

/** The same image again after its photograph changed: the address names the photograph, so the
 * browser does not show the old one from its cache. */
export function fresh(url: string, item: Item): string {
  return `${url}${url.includes("?") ? "&" : "?"}v=${item.primary_photo_id}`;
}

/** Swap a piece's photograph for a new one: the new file becomes its main photograph, of the same
 * kind, and the old one is removed with everything measured on it. The record (name, type,
 * print, catalogue number) stays. */
export async function replacePhoto(item: Item, file: File): Promise<Item> {
  const old = item.photos.find((p) => p.is_primary) ?? item.photos[0]!;
  const added = await api.addPhoto(item.id, file, old.kind);
  const known = new Set(item.photos.map((p) => p.id));
  const next = added.photos.find((p) => !known.has(p.id));
  if (!next) throw new Error("the new photograph was not added");
  await api.updatePhoto(next.id, { is_primary: true });
  return api.deletePhoto(old.id);
}

export function PieceActions({
  item,
  onChanged,
}: {
  item: Item;
  onChanged: (removed: boolean) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const replace = async () => {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      await replacePhoto(item, file);
      setFile(null);
      onChanged(false);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-3" data-testid={`actions-${item.id}`}>
      <input
        ref={input}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif"
        className="hidden"
        aria-label="New photograph"
        onChange={(e) => {
          setFile(e.target.files?.[0] ?? null);
          e.target.value = "";
        }}
      />
      {file ? (
        <div role="alertdialog" aria-label="Confirm replacement" className="flex flex-col gap-3">
          <p className="max-w-measure text-caption text-espresso">
            Replace the photograph with {file.name}? The old photograph and everything measured on
            it are removed from {PLACE}; the name, type and print stay. You will check the new
            cut-out on the Analyse step.
          </p>
          <div className="flex gap-6">
            <Button disabled={busy} onClick={() => void replace()}>
              {busy ? "Replacing…" : "Replace photograph"}
            </Button>
            <Button variant="text" disabled={busy} onClick={() => setFile(null)}>
              Keep the old one
            </Button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-start gap-6">
          <Button variant="text" onClick={() => input.current?.click()}>
            Replace photograph
          </Button>
          <DeleteSpecimen
            label="Delete piece"
            onDelete={async () => {
              await api.deleteItem(item.id);
              onChanged(true);
            }}
          />
        </div>
      )}
      {error && (
        <p role="alert" className="font-mono text-label text-oxblood">
          Not replaced: {error}
        </p>
      )}
    </div>
  );
}
