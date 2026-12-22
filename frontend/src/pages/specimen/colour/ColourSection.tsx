import { useEffect, useState } from "react";
import { format } from "d3";
import { api, type ColourResult, type Item } from "../../../api/client";
import { useAsync } from "../../../api/useAsync";
import { DataTable, Figure, Select, StatementMarker, type Column } from "../../../design";
import { LabPlot } from "../../../figures/LabPlot";
import { PaletteStrip } from "../../../figures/PaletteStrip";

const pct = format(".1%");
const K_OPTIONS = [1, 2, 3, 4, 5, 6, 7, 8].map((k) => ({ value: String(k), label: `${k}` }));

interface Row extends Record<string, unknown> {
  swatch: string;
  hex: string;
  name: string;
  lab: string;
  srgb: string;
  share: number;
  pixels: number;
  role: string;
}

const COLUMNS: Column<Row>[] = [
  { key: "hex", label: "HEX" },
  { key: "name", label: "Nearest name", unit: "ΔE₀₀" },
  { key: "lab", label: "L* a* b*", numeric: true },
  { key: "srgb", label: "sRGB", numeric: true },
  { key: "share", label: "Share", numeric: true, format: (v) => pct(v as number) },
  {
    key: "pixels",
    label: "Pixels",
    numeric: true,
    format: (v) => (v as number).toLocaleString("en-GB"),
  },
  { key: "role", label: "Role" },
];

export function ColourSection({
  item,
  onChanged,
  figureStart = 1,
  photoId,
}: {
  item: Item;
  onChanged: () => void;
  figureStart?: number;
  /** A photograph other than the primary one (M14); undefined: the primary. */
  photoId?: number;
}) {
  const summary = item.analysis.colour;
  const [result, , replace] = useAsync(
    (s) => api.getColour(item.id, s, photoId),
    summary.state === "ok" || summary.state === "failed" ? `colour-${summary.result_id}` : null,
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Colour is measured in the background after isolation; check back until it lands.
  useEffect(() => {
    if (summary.state !== "pending") return;
    const t = setInterval(onChanged, 1500);
    return () => clearInterval(t);
  }, [summary.state, onChanged]);

  const rerun = async (k: number | null) => {
    setBusy(true);
    setError(null);
    try {
      replace(await api.runColour(item.id, k, photoId));
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      aria-labelledby="colour-title"
      className="flex flex-col gap-6 border-t border-bone pt-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h2 id="colour-title" className="flex items-baseline gap-4">
          <span className="label text-taupe">§ 3</span>
          <span className="font-display text-h3 leading-none text-black">Colour</span>
        </h2>
        <StatementMarker kind="measured" />
      </div>
      {summary.state === "waiting" && (
        <p className="font-mono text-label text-taupe">
          Not measured yet · colour is measured on the isolated item, once § 2 has a usable mask.
        </p>
      )}
      {summary.state === "pending" && <p className="label text-taupe">Measuring colour…</p>}
      {error && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {error}
        </p>
      )}
      {result.state === "ready" && (item.isolation.current?.quality?.warnings.length ?? 0) > 0 && (
        <p role="note" className="border-l-2 border-oxblood pl-4 text-caption text-oxblood">
          Measured on a mask with isolation warnings (§ 2). If the mask misses part of the item or
          includes backdrop, these colours do too: correct the mask first, and colour is measured
          again.
        </p>
      )}
      {result.state === "ready" && (
        <ColourResultView
          result={result.data}
          figureStart={figureStart}
          busy={busy}
          onRerun={rerun}
        />
      )}
    </section>
  );
}

function ColourResultView({
  result,
  figureStart,
  busy,
  onRerun,
}: {
  result: ColourResult;
  figureStart: number;
  busy: boolean;
  onRerun: (k: number | null) => void;
}) {
  const v = result.values;
  const prov = result.provenance;
  const p = prov.params as Record<string, unknown>;
  if (result.status === "failed" || !v)
    return (
      <p role="alert" className="font-display text-lead italic text-oxblood">
        Colour could not be measured: {result.failure_reason}.
      </p>
    );
  const method =
    `${prov.analyzer} v${prov.version} · K-means in CIELAB (D65) on ${v.n_pixels.toLocaleString("en-GB")} item pixels ` +
    `(mask v${prov.mask_version}, eroded ${String(p.erode_px)} px) · seed ${String(p.seed)} · ${prov.basis.label} · ${(prov.duration_ms / 1000).toFixed(1)} s`;
  const rows: Row[] = v.clusters.map((c) => ({
    swatch: c.hex,
    hex: c.hex,
    name: `${c.name} (${c.name_delta_e00.toFixed(1)})`,
    lab: c.lab.map((x) => x.toFixed(1)).join("  "),
    srgb: c.srgb.join(" "),
    share: c.share,
    pixels: c.pixel_count,
    role: c.role === "ground" ? "ground" : "print",
  }));
  const table = (
    <DataTable columns={COLUMNS} rows={rows} caption="Measured clusters, largest first" />
  );
  const hexOf = (i: number) => v.clusters[i]?.hex ?? "#000000";
  const samples = v.samples.rows.map((r) => ({ a: r[4]!, b: r[5]!, hex: hexOf(r[2]!) }));
  const chosenK = v.k_method === "owner" ? String(v.k_fitted) : "";
  const scores = Object.entries(v.silhouette).sort(([a], [b]) => Number(a) - Number(b));

  return (
    <div className="flex flex-col gap-10">
      <div className="grid gap-10 lg:grid-cols-[3fr_2fr]">
        <div className="flex flex-col gap-10">
          <Figure
            number={figureStart}
            title="Palette"
            kind="measured"
            caption={`${v.k} colour${v.k > 1 ? "s" : ""}, each as wide as its share of the item's pixels. The ground is the largest; the others are print colours.`}
            method={method}
            data={table}
          >
            <PaletteStrip
              clusters={v.clusters.map((c) => ({ hex: c.hex, share: c.share }))}
              title="Palette strip"
            />
          </Figure>
          <Figure
            number={figureStart + 1}
            title="Where the colours sit"
            kind="measured"
            caption={`Cluster centres in the CIELAB a*–b* plane, area proportional to share, over ${samples.length} sampled item pixels coloured by their cluster. Lightness (L*) is not shown; it is in the table.`}
            method={`${method} · ${samples.length} pixels sampled with the same seed`}
            data={table}
          >
            <LabPlot
              title="Colour positions in CIELAB a*–b*"
              centres={v.clusters.map((c) => ({
                hex: c.hex,
                a: c.lab[1]!,
                b: c.lab[2]!,
                share: c.share,
              }))}
              samples={samples}
            />
          </Figure>
        </div>

        <aside className="flex flex-col gap-6">
          <div>
            <p className="label text-taupe">Number of colours</p>
            <p className="font-mono text-h3 leading-none text-black">k = {v.k}</p>
            <p className="mt-2 text-caption text-espresso">
              {v.k_method === "owner"
                ? `Set by you (${v.k_fitted} clusters fitted).`
                : v.k_method === "uniform"
                  ? "The item is a single colour."
                  : `Chosen automatically: the largest k whose silhouette score is within ${Math.round(Number(p.silhouette_tolerance) * 100)} % of the best.`}
              {v.merges.length > 0 &&
                ` ${v.k_fitted} clusters fitted, ${v.merges.length} merged as the same colour.`}
            </p>
          </div>
          {scores.length > 0 && (
            <table className="w-48 font-mono text-label" aria-label="Silhouette score by k">
              <thead>
                <tr className="border-b border-bone text-left">
                  <th className="py-1 font-medium uppercase tracking-label text-taupe">k</th>
                  <th className="py-1 text-right font-medium uppercase tracking-label text-taupe">
                    silhouette
                  </th>
                </tr>
              </thead>
              <tbody>
                {scores.map(([k, s]) => (
                  <tr
                    key={k}
                    className={Number(k) === v.k_fitted ? "text-oxblood" : "text-espresso"}
                  >
                    <td className="py-0.5">{k}</td>
                    <td className="py-0.5 text-right tabular-nums">
                      {s.toFixed(3)}
                      {Number(k) === v.k_fitted ? " ←" : ""}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {v.merges.length > 0 && (
            <ul aria-label="Merged clusters" className="flex flex-col gap-1">
              {v.merges.map((m, i) => (
                <li key={i} className="font-mono text-label text-espresso">
                  {m.colours.join(" + ")} ·{" "}
                  {m.reason === "close"
                    ? `ΔE₀₀ ${m.delta_e00.toFixed(1)} < ${String(p.merge_delta_e00)}`
                    : `no gap between them (ΔE₀₀ ${m.delta_e00.toFixed(1)})`}
                </li>
              ))}
            </ul>
          )}
          <Select
            label="Set k yourself"
            placeholder="Automatic (silhouette)"
            options={K_OPTIONS}
            value={chosenK}
            disabled={busy}
            onChange={(e) => onRerun(e.target.value === "" ? null : Number(e.target.value))}
          />
          {busy && <p className="label text-taupe">Measuring…</p>}
          <p className="text-caption text-taupe">
            Colours are as photographed: lighting and camera change them. Compare items shot in one
            consistent session. Names are the nearest CSS named colour, with the ΔE₀₀ to it.
          </p>
        </aside>
      </div>
      {table}
    </div>
  );
}
