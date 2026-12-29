import type { Item } from "../../api/client";
import { PLACE } from "../../web/mode";

/** Facts about the stored file and its normalisation. Not analysis results. */
export function Provenance({ item }: { item: Item }) {
  const p = item.provenance;
  const rows: Array<[string, string]> = [
    ["File", p.original_filename],
    ["Format", `${p.source_format} · ${(p.byte_size / 1_000_000).toFixed(2)} MB`],
    ["SHA-256", `${p.sha256.slice(0, 16)}…`],
    ["Source", `${p.source_width} × ${p.source_height} px`],
    ["Working", `${p.working_width} × ${p.working_height} px · scale ${p.scale_factor.toFixed(4)}`],
    ["Orientation", p.exif_orientation === 1 ? "upright" : `EXIF ${p.exif_orientation}, corrected`],
    ["Colour profile", p.had_icc_profile ? "embedded, converted to sRGB" : "none, assumed sRGB"],
    ["Transparency", p.had_alpha ? "composited on white" : "none"],
    ["Normalisation", `v${p.normalise_version}`],
    ["Taken", item.captured_on ?? "no date in the file"],
    [
      "Session",
      item.session
        ? `${item.session.name} · ${item.session.corrected ? "grey card accepted: measured colour-corrected" : "no accepted grey card: measured as photographed"}`
        : "none: measured as photographed",
    ],
    ["Added", new Date(item.created_at).toISOString().slice(0, 10)],
  ];
  return (
    <section aria-label="Provenance" className="flex flex-col gap-3">
      <p className="label border-b border-bone pb-2 text-black">Provenance</p>
      <dl className="grid grid-cols-[8rem_1fr] gap-x-4 gap-y-1 font-mono text-label">
        {rows.map(([k, v]) => (
          <div key={k} className="contents">
            <dt className="uppercase tracking-label text-taupe">{k}</dt>
            <dd className="break-all text-espresso">{v}</dd>
          </div>
        ))}
      </dl>
      {p.low_resolution && (
        <p className="font-mono text-label text-oxblood">
          Low resolution: the long side is under 1024 px, so this photo was not scaled. Print
          measurements will be less reliable.
        </p>
      )}
      <p className="font-mono text-label text-taupe">
        The working copy carries no metadata (location data removed). The original is kept unchanged
        in {PLACE} for reproducibility and is never displayed.
      </p>
    </section>
  );
}
