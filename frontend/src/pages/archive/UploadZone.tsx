import { useRef, useState, type DragEvent } from "react";
import { PLACE, WEB } from "../../web/mode";

const ACCEPT = "image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif";

export function UploadZone({ onFiles, busy }: { onFiles: (files: File[]) => void; busy: boolean }) {
  const input = useRef<HTMLInputElement>(null);
  const [over, setOver] = useState(false);

  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    const files = Array.from(e.dataTransfer.files);
    if (files.length && !busy) onFiles(files);
  };

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        setOver(true);
      }}
      onDragLeave={() => setOver(false)}
      onDrop={drop}
      data-testid="upload-zone"
      className={`flex flex-col items-start gap-3 border px-8 py-10 transition-colors md:flex-row md:items-center md:justify-between ${
        over ? "border-oxblood bg-ivory-deep" : "border-espresso"
      }`}
    >
      <div className="flex flex-col gap-1">
        <p className="font-display text-h3 italic leading-tight text-black">
          {busy ? "Measuring the arrivals…" : "Drop photographs here"}
        </p>
        <p className="font-mono text-label text-taupe">
          {WEB ? "JPEG · PNG · WebP" : "JPEG · PNG · WebP · HEIC"} · up to 50 MB each · stored in{" "}
          {PLACE} only
        </p>
      </div>
      <button
        type="button"
        disabled={busy}
        onClick={() => input.current?.click()}
        className="label bg-black px-5 py-3 text-ivory transition-colors hover:bg-oxblood disabled:bg-taupe"
      >
        Choose files
      </button>
      <input
        ref={input}
        type="file"
        multiple
        accept={ACCEPT}
        className="sr-only"
        aria-label="Choose photographs to upload"
        onChange={(e) => {
          const files = Array.from(e.target.files ?? []);
          e.target.value = "";
          if (files.length) onFiles(files);
        }}
      />
    </div>
  );
}
