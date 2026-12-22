import type { Item } from "../../../api/client";
import { DataTable, StatementMarker, type Column } from "../../../design";
import { PaletteStrip } from "../../../figures/PaletteStrip";
import { photoLabel } from "./photos";

type Row = { hex: string; name: string; share: string };
const COLUMNS: Column<Row>[] = [
  { key: "hex", label: "HEX" },
  { key: "name", label: "Nearest name" },
  { key: "share", label: "Share" },
];

/**
 * features v2 of a specimen with several photographs: which photograph each part came
 * from, and the palette pooled over the full views. Measured; the rule that picks the
 * photographs (by the kind you recorded) is stated beside it.
 */
export function AggregateSection({ item }: { item: Item }) {
  const agg = item.aggregate;
  const byId = new Map(item.photos.map((p) => [p.id, p]));
  const name = (id: number) => {
    const p = byId.get(id);
    return p ? photoLabel(p) : `photo ${id}`;
  };
  return (
    <section
      aria-labelledby="aggregate-title"
      data-testid="aggregate"
      className="flex flex-col gap-6 border-t border-bone pt-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h2 id="aggregate-title" className="flex items-baseline gap-4">
          <span className="label text-taupe">§ 1a</span>
          <span className="font-display text-h3 leading-none text-black">
            The specimen, across its photographs
          </span>
        </h2>
        <StatementMarker kind="measured" />
      </div>
      <dl className="grid grid-cols-[10rem_1fr] gap-x-4 gap-y-1 font-mono text-label">
        <dt className="uppercase tracking-label text-taupe">Palette from</dt>
        <dd className="text-espresso" data-testid="aggregate-colour">
          {agg.colour_photo_ids.map(name).join(" + ")}
        </dd>
        <dt className="uppercase tracking-label text-taupe">Print and texture from</dt>
        <dd className="text-espresso" data-testid="aggregate-print">
          {name(agg.print_photo_id)}
        </dd>
      </dl>
      <p className="max-w-prose text-caption text-espresso">{agg.rule}</p>
      {agg.state === "waiting" ? (
        <p className="font-mono text-label text-oxblood" data-testid="aggregate-waiting">
          Not in collection results yet · {agg.reason}
        </p>
      ) : (
        <div className="flex flex-col gap-3">
          <PaletteStrip
            clusters={agg.palette.map((c) => ({ hex: c.hex, share: c.share }))}
            title="Pooled palette strip"
          />
          <DataTable
            columns={COLUMNS}
            caption="Pooled palette"
            rows={agg.palette.map((c) => ({
              hex: c.hex,
              name: c.name,
              share: `${(c.share * 100).toFixed(1)} %`,
            }))}
          />
          <p className="font-mono text-label text-taupe">
            Each photograph weighs by its isolated area; colours of different photographs within 5
            ΔE00 (the shared-colour distance used by similarity) are pooled. Similarity and
            Experiment 001 read these values.
          </p>
        </div>
      )}
    </section>
  );
}
