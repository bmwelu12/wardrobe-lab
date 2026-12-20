import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, type PrintIndex } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { DataTable, Figure, SectionHeading, StatementMarker, type Column } from "../../design";
import { StripPlot } from "../../figures/StripPlot";

const STORE = "wardrobe-lab.pii-weights";

function loadWeights(): Record<string, number> {
  try {
    const raw = JSON.parse(localStorage.getItem(STORE) ?? "{}") as unknown;
    if (raw && typeof raw === "object")
      return Object.fromEntries(
        Object.entries(raw as Record<string, unknown>).filter(
          ([, v]) => typeof v === "number" && v >= 0 && v <= 10,
        ),
      ) as Record<string, number>;
  } catch {
    /* ignore a corrupt value */
  }
  return {};
}

const label = (n: number) => `No. ${String(n).padStart(3, "0")}`;

/**
 * Print Intensity Index across the collection (REQUIREMENTS R4.5): z-scores within the
 * collection, weighted mean, weights editable and shown with the formula.
 */
export function PrintIndexSection({ refreshKey }: { refreshKey: string }) {
  const [weights, setWeights] = useState<Record<string, number>>(loadWeights);
  const wkey = JSON.stringify(weights);
  const [index] = useAsync((s) => api.printIndex(weights, s), `pii-${refreshKey}-${wkey}`);
  useEffect(() => localStorage.setItem(STORE, wkey), [wkey]);

  return (
    <section aria-labelledby="pii-title" className="flex flex-col gap-8 border-t border-black pt-8">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <SectionHeading id="pii-title" number="4·C" title="Print Intensity Index" />
        <StatementMarker kind="measured" />
      </div>
      <p className="max-w-measure text-body text-espresso">
        One number per specimen that combines six print measurements. Each measurement becomes a
        z-score (how many standard deviations from this collection's mean), and the index is their
        weighted mean. It ranks specimens <em>against this collection only</em>: adding a specimen
        changes everyone's index. The weights are yours to set; equal by default.
      </p>
      {index.state === "error" && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {index.error}
        </p>
      )}
      {index.state === "ready" && (
        <IndexView index={index.data} weights={weights} onWeights={setWeights} />
      )}
    </section>
  );
}

function IndexView({
  index,
  weights,
  onWeights,
}: {
  index: PrintIndex;
  weights: Record<string, number>;
  onWeights: (w: Record<string, number>) => void;
}) {
  const ranked = useMemo(
    () =>
      [...index.rows].sort(
        (a, b) =>
          (a.rank ?? Infinity) - (b.rank ?? Infinity) || a.catalogue_number - b.catalogue_number,
      ),
    [index.rows],
  );
  const scored = ranked.filter((r) => r.index != null);
  const enough = index.n >= index.min_n;
  const xs = scored.map((r) => r.index!);
  const lo = Math.min(-1, ...xs);
  const hi = Math.max(1, ...xs);
  const table = (
    <DataTable<Record<string, unknown>>
      caption="Print Intensity Index and its z-scores"
      columns={[
        { key: "rank", label: "Rank", numeric: true },
        { key: "no", label: "No." },
        { key: "name", label: "Name" },
        { key: "index", label: "Index", numeric: true },
        ...index.metrics.map((m): Column<Record<string, unknown>> => ({
          key: m.key,
          label: `z ${m.label}`,
          numeric: true,
        })),
      ]}
      rows={ranked.map((r) => ({
        rank: r.rank ?? "—",
        no: label(r.catalogue_number),
        name: r.name ?? "—",
        index: r.index == null ? "—" : r.index.toFixed(2),
        ...Object.fromEntries(
          index.metrics.map((m) => [m.key, r.z[m.key] == null ? "—" : r.z[m.key]!.toFixed(2)]),
        ),
      }))}
    />
  );

  return (
    <div className="grid gap-10 xl:grid-cols-[2fr_1fr]">
      <div className="flex flex-col gap-8">
        {!enough ? (
          <p className="font-display text-lead italic text-espresso">
            The index needs at least {index.min_n} specimens with every weighted measurement;{" "}
            {index.n} {index.n === 1 ? "has" : "have"} them so far.
          </p>
        ) : (
          <Figure
            number={1}
            title="Specimens by print intensity"
            kind="measured"
            caption={`Index of each specimen (n = ${index.n}); 0 is this collection's average, ±1 is one standard deviation on average across the weighted measurements.`}
            method="print.structure and texture.glcm_fft results · z-scores use the population SD · formula beside the weights"
            data={table}
          >
            <StripPlot
              points={scored.map((r) => ({
                id: String(r.item_id),
                label: label(r.catalogue_number),
                value: r.index!,
              }))}
              domain={[lo, hi]}
              unit="index (mean z)"
              highlightId={scored[0] ? String(scored[0].item_id) : undefined}
              title="Print Intensity Index strip plot"
            />
          </Figure>
        )}
        <ol className="flex flex-col border-t border-black" aria-label="Ranking">
          {ranked.map((r) => (
            <li
              key={r.item_id}
              className="grid grid-cols-[3rem_6rem_1fr_6rem] items-baseline gap-4 border-b border-bone py-2"
            >
              <span className="font-mono text-label text-taupe">{r.rank ?? "—"}</span>
              <Link
                to={`/specimens/${r.item_id}`}
                className="font-mono text-caption text-oxblood underline"
              >
                {label(r.catalogue_number)}
              </Link>
              <span className="font-display text-body italic text-black">
                {r.name ?? "Untitled"}
              </span>
              <span className="text-right font-mono text-body text-black">
                {r.index == null ? (
                  <span className="text-taupe">not ranked</span>
                ) : (
                  r.index.toFixed(2)
                )}
              </span>
            </li>
          ))}
        </ol>
      </div>
      <aside className="flex flex-col gap-4" aria-label="Weights">
        <p className="label text-taupe">Weights</p>
        {index.metrics.map((m) => (
          <label key={m.key} className="grid grid-cols-[1fr_4.5rem] items-baseline gap-3">
            <span className="flex flex-col">
              <span className="text-body text-black">{m.label}</span>
              <span className="font-mono text-label text-taupe">
                {m.unit} · {m.analyzer}
              </span>
            </span>
            <input
              type="number"
              min={0}
              max={10}
              step={0.5}
              aria-label={`Weight for ${m.label}`}
              value={index.weights[m.key] ?? 1}
              onChange={(e) => {
                const v = Number(e.target.value);
                if (Number.isFinite(v) && v >= 0 && v <= 10) onWeights({ ...weights, [m.key]: v });
              }}
              className="border-b border-espresso bg-transparent py-1 text-right font-mono text-body outline-none focus:border-oxblood"
            />
          </label>
        ))}
        <button
          type="button"
          className="label self-start text-oxblood underline underline-offset-4"
          onClick={() => onWeights({})}
        >
          Equal weights
        </button>
        <p className="font-mono text-label text-espresso" data-testid="pii-formula">
          {index.formula}
        </p>
      </aside>
    </div>
  );
}
