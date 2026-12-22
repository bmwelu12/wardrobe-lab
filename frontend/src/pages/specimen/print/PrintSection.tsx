import { useEffect, useState } from "react";
import { api, type Item, type PrintIndex, type PrintResult } from "../../../api/client";
import { useAsync } from "../../../api/useAsync";
import { DataTable, Figure, StatementMarker, type Column } from "../../../design";
import { PrintOverlay, type OverlayMode } from "../../../figures/PrintOverlay";
import { RadialProfile } from "../../../figures/RadialProfile";
import { StripPlot } from "../../../figures/StripPlot";

const MODES: { mode: OverlayMode; label: string }[] = [
  { mode: "edges", label: "Edges" },
  { mode: "layer", label: "Print layer" },
  { mode: "motifs", label: "Motifs" },
  { mode: "photo", label: "Photograph" },
];

const n0 = (x: number) => x.toLocaleString("en-GB", { maximumFractionDigits: 0 });
const f = (x: number | null | undefined, d: number) => (x == null ? "—" : x.toFixed(d));
const pc = (x: number | null | undefined) => (x == null ? "—" : `${(x * 100).toFixed(1)}%`);

interface MRow extends Record<string, unknown> {
  group: string;
  metric: string;
  value: string;
  unit: string;
  method: string;
}

const COLUMNS: Column<MRow>[] = [
  { key: "group", label: "Measures" },
  { key: "metric", label: "Metric" },
  { key: "value", label: "Value", numeric: true },
  { key: "unit", label: "Unit" },
  { key: "method", label: "Method" },
];

export function measurementRows(r: PrintResult): MRow[] {
  const s = r.structure?.values;
  const t = r.texture?.values;
  const rows: MRow[] = [];
  if (s) {
    const m = s.motifs;
    rows.push(
      {
        group: "Density",
        metric: "Edge density",
        value: pc(s.edges.density),
        unit: "edge px ÷ item px",
        method: "Canny on L*, fixed thresholds",
      },
      {
        group: "Density",
        metric: "Motifs",
        value: n0(m.count),
        unit: "components",
        method: `print layer, ≥ ${m.min_area_px} px each`,
      },
      {
        group: "Density",
        metric: "Motif density",
        value: f(m.density_per_10k, 2),
        unit: "per 10,000 item px",
        method: "motifs ÷ item pixels",
      },
      {
        group: "Scale",
        metric: "Median motif area",
        value: m.area_median_px == null ? "—" : n0(m.area_median_px),
        unit: "px",
        method: `IQR ${m.area_q25_px == null ? "—" : n0(m.area_q25_px)}–${m.area_q75_px == null ? "—" : n0(m.area_q75_px)} px`,
      },
      {
        group: "Scale",
        metric: "Median motif diameter",
        value: f(m.diameter_median_px, 1),
        unit: "px",
        method: "circle of equal area",
      },
      {
        group: "Scale",
        metric: "Print layer",
        value: pc(s.print_share),
        unit: "of item pixels",
        method: "not in the ground colour",
      },
      {
        group: "Contrast",
        metric: "RMS contrast",
        value: f(s.contrast.rms, 3),
        unit: "sd(L*) ÷ 100",
        method: "item pixels",
      },
      {
        group: "Contrast",
        metric: "Michelson contrast",
        value: f(s.contrast.michelson, 3),
        unit: "(P95 − P5) ÷ (P95 + P5) of L*",
        method: `L* P5 ${f(s.contrast.l_p5, 1)}, P95 ${f(s.contrast.l_p95, 1)}`,
      },
      {
        group: "Contrast",
        metric: "Ground ↔ darkest print",
        value: f(s.contrast.ground_darkest_print?.delta_e00, 1),
        unit: "ΔE₀₀",
        method: s.contrast.ground_darkest_print
          ? `${s.ground.hex} ↔ ${s.contrast.ground_darkest_print.hex}`
          : "single colour: no print",
      },
    );
  }
  if (t) {
    rows.push(
      {
        group: "Complexity",
        metric: "L* entropy",
        value: f(t.entropy_bits, 2),
        unit: "bits (64 bins)",
        method: "Shannon entropy",
      },
      {
        group: "Complexity",
        metric: "GLCM contrast",
        value: f(t.glcm.mean.contrast, 2),
        unit: "levels²",
        method: "32 levels, d 1 & 4, 4 directions",
      },
      {
        group: "Complexity",
        metric: "GLCM homogeneity",
        value: f(t.glcm.mean.homogeneity, 3),
        unit: "0–1",
        method: "same matrices",
      },
      ...(t.fft.high_freq_rms != null
        ? [
            {
              group: "Complexity",
              metric: "High-frequency energy",
              value: f(t.fft.high_freq_rms, 2),
              unit: "RMS L* above 0.1 cycles/px",
              method: "FFT of the analysed patch",
            },
          ]
        : []),
      {
        group: "Complexity",
        metric: "High-frequency share",
        value: pc(t.fft.high_freq_share),
        unit: "of energy, above 0.1 cycles/px",
        method:
          t.fft.high_freq_rms != null
            ? "for reference: mostly noise on plain items"
            : "measured before v1.1: run make remeasure",
      },
      {
        group: "Scale",
        metric: "Dominant period",
        value: f(t.fft.period_px, 1),
        unit: "px",
        method:
          t.fft.peak_prominence == null
            ? "no spectrum"
            : `peak ${t.fft.peak_prominence.toFixed(1)}× the median ring`,
      },
    );
  }
  return rows;
}

export function PrintSection({
  item,
  onChanged,
  figureStart = 3,
  photoId,
  inCollection = true,
}: {
  item: Item;
  onChanged: () => void;
  figureStart?: number;
  /** A photograph other than the primary one (M14); undefined: the primary. */
  photoId?: number;
  /** Whether this photograph is the one the collection index reads for the specimen. */
  inCollection?: boolean;
}) {
  const summary = item.analysis.print;
  const key =
    summary.state === "ok" || summary.state === "failed"
      ? `print-${summary.structure_id}-${summary.texture_id}`
      : null;
  const [result] = useAsync((s) => api.getPrint(item.id, s, photoId), key);
  const [index] = useAsync(
    (s) => api.printIndex({}, s),
    key && inCollection ? `index-${key}` : null,
  );

  useEffect(() => {
    if (summary.state !== "pending") return;
    const t = setInterval(onChanged, 1500);
    return () => clearInterval(t);
  }, [summary.state, onChanged]);

  return (
    <section
      aria-labelledby="print-title"
      className="flex flex-col gap-6 border-t border-bone pt-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h2 id="print-title" className="flex items-baseline gap-4">
          <span className="label text-taupe">§ 4</span>
          <span className="font-display text-h3 leading-none text-black">Print</span>
        </h2>
        <StatementMarker kind="measured" />
      </div>
      {summary.state === "waiting" && (
        <p className="font-mono text-label text-taupe">
          Not measured yet · the print is measured once colour (§ 3) is, because its ground and
          print colours define the print layer.
        </p>
      )}
      {summary.state === "pending" && <p className="label text-taupe">Measuring the print…</p>}
      {summary.state === "failed" && (
        <p role="alert" className="font-display text-lead italic text-oxblood">
          The print could not be measured: {summary.failure_reason}.
        </p>
      )}
      {result.state === "error" && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {result.error}
        </p>
      )}
      {result.state === "ready" && summary.state === "ok" && (
        <PrintResultView
          item={item}
          result={result.data}
          index={index.state === "ready" ? index.data : null}
          figureStart={figureStart}
        />
      )}
    </section>
  );
}

function PrintResultView({
  item,
  result,
  index,
  figureStart,
}: {
  item: Item;
  result: PrintResult;
  index: PrintIndex | null;
  figureStart: number;
}) {
  const [mode, setMode] = useState<OverlayMode>("edges");
  const s = result.structure;
  const t = result.texture;
  const cutout = item.isolation.current?.files?.cutout;
  if (!s?.values || !t?.values || !cutout) return null;
  const sv = s.values;
  const tv = t.values;
  const sp = s.provenance;
  const tp = t.provenance;
  const sparams = sp.params as Record<string, unknown>;
  const rows = measurementRows(result);
  const table = <DataTable columns={COLUMNS} rows={rows} caption="Print measurements" />;
  const W = item.provenance.working_width;
  const H = item.provenance.working_height;
  const shown = sv.motifs.rows.length;
  const methodS = `${sp.analyzer} v${sp.version} · mask v${sp.mask_version} · colour result ${s.inputs["colour.kmeans_lab"] ?? "—"} · Canny ${String(sparams.canny_low)}/${String(sparams.canny_high)}, σ ${String(sparams.blur_sigma)} · ${sp.basis.label} · ${(sp.duration_ms / 1000).toFixed(1)} s`;
  const methodT = `${tp.analyzer} v${tp.version} · mask v${tp.mask_version} · patch ${tv.fft.patch ? `${tv.fft.patch.side} px at (${tv.fft.patch.x}, ${tv.fft.patch.y})` : "none"} · Hann window · ${tp.basis.label} · ${(tp.duration_ms / 1000).toFixed(1)} s`;

  return (
    <div className="flex flex-col gap-12">
      <div className="grid gap-10 lg:grid-cols-[3fr_2fr]">
        <Figure
          number={figureStart}
          title="Print structure"
          kind="measured"
          caption={
            mode === "edges"
              ? `Edge pixels (oxblood): L* steps of about 10 or more. ${pc(sv.edges.density)} of the item's pixels, outline excluded.`
              : mode === "layer"
                ? `Print layer: every pixel nearer a print colour than the ground (${sv.ground.hex}). ${pc(sv.print_share)} of the item.`
                : mode === "motifs"
                  ? `${n0(sv.motifs.count)} motifs, each drawn as a circle of its area at its centre${shown < sv.motifs.count ? ` (largest ${n0(shown)} shown)` : ""}. ${sv.motifs.discarded} specks under ${sv.motifs.min_area_px} px discarded.`
                  : "The isolated item as photographed."
          }
          method={methodS}
          data={table}
        >
          <div className="flex flex-col gap-3">
            <div className="flex flex-wrap gap-4" role="group" aria-label="Layer shown">
              {MODES.map((m) => (
                <button
                  key={m.mode}
                  type="button"
                  aria-pressed={mode === m.mode}
                  onClick={() => setMode(m.mode)}
                  className={`label ${mode === m.mode ? "text-black underline decoration-oxblood decoration-2 underline-offset-[6px]" : "text-taupe hover:text-black"}`}
                >
                  {m.label}
                </button>
              ))}
            </div>
            <div className="mx-auto w-full max-w-[520px]">
              <PrintOverlay
                cutout={cutout}
                width={W}
                height={H}
                edges={result.files.edges ?? null}
                layer={result.files.print_layer ?? null}
                motifs={sv.motifs.rows}
                patch={tv.fft.patch}
                mode={mode}
                title={`Print structure: ${MODES.find((m) => m.mode === mode)!.label.toLowerCase()}`}
              />
            </div>
          </div>
        </Figure>
        <aside className="flex flex-col gap-4">
          <dl className="grid grid-cols-2 gap-x-6 gap-y-4">
            {[
              ["Motifs", n0(sv.motifs.count), `${f(sv.motifs.density_per_10k, 2)} per 10,000 px`],
              ["Edge density", pc(sv.edges.density), "of item pixels"],
              [
                "Median motif",
                sv.motifs.area_median_px == null ? "—" : `${n0(sv.motifs.area_median_px)} px`,
                `⌀ ${f(sv.motifs.diameter_median_px, 0)} px`,
              ],
              ["RMS contrast", f(sv.contrast.rms, 3), `Michelson ${f(sv.contrast.michelson, 2)}`],
              ["L* entropy", `${f(tv.entropy_bits, 2)} bits`, "of 6 possible"],
              [
                "Period",
                tv.fft.period_px == null ? "—" : `${f(tv.fft.period_px, 1)} px`,
                (tv.fft.peak_prominence ?? 0) < 3 ? "no clear repeat" : "clear repeat",
              ],
            ].map(([k, v, sub]) => (
              <div key={k} className="flex flex-col border-t border-black pt-2">
                <dt className="label text-taupe">{k}</dt>
                <dd className="font-mono text-h4 leading-tight text-black">{v}</dd>
                <dd className="font-mono text-label text-taupe">{sub}</dd>
              </div>
            ))}
          </dl>
          <p className="text-caption text-taupe">
            Sizes and periods are in pixels at the working scale (long side 1024 px), so they depend
            on how much of the frame the item fills: compare items photographed at a similar
            distance. Folds, seams and labels add edges and motifs. The print layer follows § 3: if
            colours were merged there, check it first.
          </p>
        </aside>
      </div>

      <Figure
        number={figureStart + 1}
        title="Frequency content"
        kind="measured"
        caption={
          tv.fft.patch
            ? `Left: the analysed patch, the largest square inside the item (dashed in Fig. ${figureStart}). Centre: its power spectrum (log scale). Right: power by spatial frequency; the shaded band above 0.1 cycles/px holds ${tv.fft.high_freq_rms != null ? `an RMS of ${f(tv.fft.high_freq_rms, 2)} L*, ${pc(tv.fft.high_freq_share)} of the energy (on a plain item most of that share is noise)` : `${pc(tv.fft.high_freq_share)} of the energy`}.${tv.fft.period_px ? ` The strongest repeat is every ${f(tv.fft.period_px, 1)} px${(tv.fft.peak_prominence ?? 0) < 3 ? ", but the peak is weak: no clear repeat" : ""}.` : ""}`
            : (tv.fft.note ?? "No frequency patch.")
        }
        method={methodT}
        data={table}
      >
        {tv.fft.patch && tv.fft.profile && (
          <div className="grid items-center gap-6 md:grid-cols-[1fr_1fr_2fr]">
            <svg
              viewBox={`${tv.fft.patch.x} ${tv.fft.patch.y} ${tv.fft.patch.side} ${tv.fft.patch.side}`}
              className="w-full border border-black"
              role="img"
              aria-label="Analysed patch"
            >
              <image href={cutout} width={W} height={H} />
            </svg>
            {result.files.spectrum && (
              <img
                src={result.files.spectrum}
                alt="Power spectrum of the analysed patch"
                className="w-full border border-black [image-rendering:pixelated]"
              />
            )}
            <RadialProfile
              profile={tv.fft.profile}
              side={tv.fft.patch.side}
              cutoff={Number((tp.params as Record<string, unknown>).fft_cutoff)}
              period={tv.fft.period_px}
              title="Radially averaged power spectrum"
            />
          </div>
        )}
      </Figure>

      {index && <CollectionStrips item={item} index={index} number={figureStart + 2} />}
    </div>
  );
}

function CollectionStrips({
  item,
  index,
  number,
}: {
  item: Item;
  index: PrintIndex;
  number: number;
}) {
  const label = (n: number) => `No. ${String(n).padStart(3, "0")}`;
  const measured = index.rows.filter((r) => Object.values(r.values).some((v) => v != null));
  const me = index.rows.find((r) => r.item_id === item.id);
  const tableRows = index.metrics.map((m) => ({
    metric: m.label,
    unit: m.unit,
    value: me?.values[m.key] ?? null,
    mean: m.mean,
    sd: m.sd,
    z: me?.z[m.key] ?? null,
    n: m.n,
  }));
  const data = (
    <DataTable
      caption={`This specimen against the collection (n = ${measured.length})`}
      columns={[
        { key: "metric", label: "Metric" },
        { key: "unit", label: "Unit" },
        { key: "value", label: "This", numeric: true, format: (v) => f(v as number | null, 3) },
        { key: "mean", label: "Mean", numeric: true, format: (v) => f(v as number | null, 3) },
        { key: "sd", label: "SD", numeric: true, format: (v) => f(v as number | null, 3) },
        { key: "z", label: "z", numeric: true, format: (v) => f(v as number | null, 2) },
        { key: "n", label: "n", numeric: true },
      ]}
      rows={tableRows}
    />
  );
  return (
    <Figure
      number={number}
      title="Against the collection"
      kind="measured"
      caption={`Each dot is one specimen with a print measurement (n = ${measured.length}); this one is in oxblood. Read positions within this collection only.`}
      method={`print.structure and texture.glcm_fft results for every specimen's current mask · z-scores use the population SD`}
      data={data}
    >
      <div className="grid gap-x-10 md:grid-cols-2">
        {index.metrics.map((m) => {
          const points = index.rows
            .filter((r) => r.values[m.key] != null)
            .map((r) => ({
              id: String(r.item_id),
              label: label(r.catalogue_number),
              value: r.values[m.key]!,
            }));
          if (points.length === 0) return null;
          const xs = points.map((p) => p.value);
          let lo = Math.min(...xs);
          let hi = Math.max(...xs);
          if (lo === hi) {
            lo -= Math.abs(lo) * 0.1 + 0.01;
            hi += Math.abs(hi) * 0.1 + 0.01;
          }
          return (
            <div key={m.key} className="flex flex-col">
              <p className="label text-black">{m.label}</p>
              <StripPlot
                points={points}
                domain={[lo, hi]}
                unit={m.unit}
                highlightId={String(item.id)}
                height={96}
                title={`${m.label} across the collection`}
              />
            </div>
          );
        })}
      </div>
    </Figure>
  );
}
