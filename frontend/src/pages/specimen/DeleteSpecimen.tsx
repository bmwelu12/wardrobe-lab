import { useState } from "react";
import { PLACE } from "../../web/mode";
import { Button } from "../../design";

export function DeleteSpecimen({
  onDelete,
  label = "Delete specimen",
}: {
  onDelete: () => Promise<void>;
  label?: string;
}) {
  const [confirming, setConfirming] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  if (!confirming)
    return (
      <Button variant="text" onClick={() => setConfirming(true)}>
        {label}
      </Button>
    );
  return (
    <div role="alertdialog" aria-label="Confirm deletion" className="flex flex-col gap-3">
      <p className="max-w-measure text-caption text-espresso">
        This removes the original photograph, its working copy and the record from {PLACE}. It
        cannot be undone, and the catalogue number will not be reused.
      </p>
      <div className="flex gap-6">
        <Button
          disabled={busy}
          onClick={async () => {
            setBusy(true);
            try {
              await onDelete();
            } catch (e) {
              setError(e instanceof Error ? e.message : String(e));
              setBusy(false);
            }
          }}
        >
          Delete permanently
        </Button>
        <Button variant="text" onClick={() => setConfirming(false)}>
          Keep it
        </Button>
      </div>
      {error && <p className="font-mono text-label text-oxblood">{error}</p>}
    </div>
  );
}
