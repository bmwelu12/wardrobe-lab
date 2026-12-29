// Where a visitor's wardrobe is kept, and what they can do with it: download a backup,
// restore one, or delete everything. Only in the web app.
import { useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { notifyLabChanged } from "../api/client";
import { Button, Rule } from "../design";
import { BackupRefused } from "../engine/client";
import { useWebEngine } from "./boot";

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

export function DataPage() {
  const engine = useWebEngine();
  const navigate = useNavigate();
  const file = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [note, setNote] = useState<{ error: boolean; text: string } | null>(null);
  const [erasing, setErasing] = useState(false);
  const [restoring, setRestoring] = useState<File | null>(null);
  if (!engine) return null;

  const run = async (label: string, work: () => Promise<string>) => {
    setBusy(label);
    setNote(null);
    try {
      setNote({ error: false, text: await work() });
    } catch (e) {
      const text = e instanceof Error ? e.message : String(e);
      setNote({ error: true, text: e instanceof BackupRefused ? text : `Failed: ${text}` });
    } finally {
      setBusy(null);
    }
  };

  const backup = () =>
    run("Preparing the backup …", async () => {
      const zip = (await engine.data("backup"))!;
      const url = URL.createObjectURL(new Blob([zip as Uint8Array<ArrayBuffer>]));
      const a = document.createElement("a");
      a.href = url;
      a.download = `wardrobe-lab-backup-${today()}.zip`;
      a.click();
      URL.revokeObjectURL(url);
      return `Backup downloaded (${(zip.length / 1e6).toFixed(1)} MB).`;
    });

  const restore = (f: File) =>
    run("Restoring …", async () => {
      await engine.data("restore", new Uint8Array(await f.arrayBuffer()));
      setRestoring(null);
      notifyLabChanged();
      navigate("/");
      return `Restored from ${f.name}.`;
    });

  const erase = () =>
    run("Deleting …", async () => {
      await engine.data("erase");
      setErasing(false);
      notifyLabChanged();
      navigate("/");
      return "Everything was deleted from this browser.";
    });

  return (
    <article className="flex max-w-measure flex-col gap-10 py-12">
      <header className="flex flex-col gap-3">
        <p className="label text-taupe">The Wardrobe Lab · Your data</p>
        <h1 className="font-display text-h2 leading-tight text-black md:text-h1">
          Your wardrobe stays in this browser
        </h1>
        <p className="font-serif text-lead text-espresso">
          The photographs you add, their measurements, your records and your styling rules are kept
          in this browser’s own storage on this device. They are measured here, by the same code as
          the Lab’s local app, and never uploaded: this site has no server that could receive them.
        </p>
      </header>

      <section className="flex flex-col gap-3">
        <h2 className="font-display text-h3 text-black">What to know</h2>
        <ul className="flex list-disc flex-col gap-2 pl-5 font-serif text-body text-espresso">
          <li>
            Another browser, another device or a private window starts with an empty wardrobe.
          </li>
          <li>
            Clearing this site’s data in the browser’s settings deletes your wardrobe. A browser
            short of space may also clear it; download a backup now and then.
          </li>
          <li>
            Saving happens after every change: {storageText(engine.storage?.state)}
            {engine.storage?.state === "failed" && engine.storage.message
              ? ` (${engine.storage.message})`
              : ""}
            .
          </li>
        </ul>
      </section>

      <Rule />

      <section className="flex flex-col gap-3">
        <h2 className="font-display text-h3 text-black">Backup</h2>
        <p className="font-serif text-body text-espresso">
          One file with every photograph, measurement, record and rule. Restoring it, here or in
          another browser, gives back the same wardrobe.
        </p>
        <div>
          <Button disabled={busy !== null} onClick={() => void backup()}>
            Download a backup
          </Button>
        </div>
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="font-display text-h3 text-black">Restore</h2>
        <p className="font-serif text-body text-espresso">
          Replaces the wardrobe in this browser with the one in a backup file.
        </p>
        <input
          ref={file}
          type="file"
          accept=".zip,application/zip"
          className="sr-only"
          aria-label="Choose a backup file"
          onChange={(e) => {
            const f = e.target.files?.[0];
            if (f) setRestoring(f);
            e.target.value = "";
          }}
        />
        {!restoring ? (
          <div>
            <Button variant="text" disabled={busy !== null} onClick={() => file.current?.click()}>
              Choose a backup file
            </Button>
          </div>
        ) : (
          <div role="alertdialog" aria-label="Confirm restore" className="flex flex-col gap-3">
            <p className="text-caption text-espresso">
              Replace everything in this browser with {restoring.name}? What is here now is deleted.
            </p>
            <div className="flex gap-6">
              <Button disabled={busy !== null} onClick={() => void restore(restoring)}>
                Replace and restore
              </Button>
              <Button variant="text" onClick={() => setRestoring(null)}>
                Cancel
              </Button>
            </div>
          </div>
        )}
      </section>

      <section className="flex flex-col gap-3">
        <h2 className="font-display text-h3 text-black">Delete everything</h2>
        {!erasing ? (
          <div>
            <Button variant="text" disabled={busy !== null} onClick={() => setErasing(true)}>
              Delete everything in this browser
            </Button>
          </div>
        ) : (
          <div role="alertdialog" aria-label="Confirm deletion" className="flex flex-col gap-3">
            <p className="text-caption text-espresso">
              This deletes every photograph, measurement, record and rule from this browser. It
              cannot be undone, unless you have a backup.
            </p>
            <div className="flex gap-6">
              <Button disabled={busy !== null} onClick={() => void erase()}>
                Delete permanently
              </Button>
              <Button variant="text" onClick={() => setErasing(false)}>
                Cancel
              </Button>
            </div>
          </div>
        )}
      </section>

      <p role="status" className="font-mono text-label text-taupe">
        {busy}
      </p>
      {note && (
        <p
          role={note.error ? "alert" : "status"}
          className={`font-mono text-label ${note.error ? "text-oxblood" : "text-black"}`}
        >
          {note.text}
        </p>
      )}
    </article>
  );
}

export function storageText(state: string | undefined): string {
  if (state === "saving") return "saving now";
  if (state === "failed") return "the last save failed";
  if (state === "saved") return "everything is saved";
  return "nothing has changed yet";
}
