import { useMemo } from "react";
import { BasisNote } from "../sessions/BasisNote";
import { Link, useNavigate } from "react-router-dom";
import { api, type Similarity, type SimilarityParams } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { DataTable, Figure, SectionHeading, StatementMarker } from "../../design";
import { at, pairKey, SimilarityMatrix } from "../../figures/SimilarityMatrix";
import { SimilarityMap } from "../../figures/SimilarityMap";
import { label, short, useSimilarityParams } from "./params";

/** Similarity across the collection (REQUIREMENTS §5): matrix, map, near-duplicates. */
export function SimilarityPage() {
  const [params, setParams, key] = useSimilarityParams();
  const [res] = useAsync((s) => api.similarity(params, s), `similarity-${key}`);
  return (
    <article className="flex flex-col gap-10">
      <header className="flex flex-col gap-4 border-b border-black pb-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <SectionHeading id="similarity-title" number="5" title="Similarity" />
          <StatementMarker kind="measured" />
        </div>
        <p className="max-w-measure text-body text-espresso">
          How alike each pair of specimens is, from two measured distances: how far one palette has
          to move to become the other (Earth Mover's Distance in ΔE00), and how far apart their
          print and texture measurements are (z-scores within the collection). Each distance is
          scaled by the largest in the collection, so scores are{" "}
          <em>relative to this collection</em>: adding a specimen can change every one.
        </p>
      </header>
      {res.state === "error" && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {res.error}
        </p>
      )}
      {res.state === "loading" && <p className="label text-taupe">Measuring…</p>}
      {res.state === "ready" && (
        <SimilarityView data={res.data} params={params} onParams={setParams} />
      )}
    </article>
  );
}

function Excluded({ data }: { data: Similarity }) {
  if (!data.excluded.length) return null;
  return (
    <p className="font-mono text-label text-taupe">
      Not included:{" "}
      {data.excluded.map((e, k) => (
        <span key={e.item_id}>
          {k > 0 && " · "}
          <Link to={`/specimens/${e.item_id}`} className="text-oxblood underline">
            {label(e.catalogue_number)}
          </Link>{" "}
          ({e.reason})
        </span>
      ))}
    </p>
  );
}

function SimilarityView({
  data,
  params,
  onParams,
}: {
  data: Similarity;
  params: SimilarityParams;
  onParams: (p: SimilarityParams) => void;
}) {
  const navigate = useNavigate();
  const idx = useMemo(() => new Map(data.items.map((it, i) => [it.item_id, i])), [data.items]);
  const flagged = useMemo(
    () => new Set(data.near_duplicates.map((p) => pairKey(idx.get(p.a)!, idx.get(p.b)!))),
    [data.near_duplicates, idx],
  );
  if (!data.ready) {
    return (
      <div className="flex flex-col gap-4">
        <p className="font-display text-lead italic text-espresso">
          Similarity needs at least {data.min_n} specimens with colour and print measured; {data.n}{" "}
          {data.n === 1 ? "has" : "have"} them so far.
        </p>
        <Excluded data={data} />
      </div>
    );
  }
  const items = data.items;
  const labels = items.map((it) => short(it.catalogue_number));
  const th = data.threshold!;
  const open = (a: number, b: number) => navigate(`/similarity/compare/${a}/${b}`);
  const pairs = items.flatMap((a, i) =>
    items
      .slice(i + 1)
      .map((b, k) => ({ a, b, s: at(data.similarity, i, i + 1 + k), i, j: i + 1 + k })),
  );
  const method = `similarity v${data.method.similarity_version} · features v${data.method.features_version} · snapshot ${data.snapshot_id} · ${data.duration_ms} ms`;

  return (
    <div className="grid gap-12 xl:grid-cols-[2fr_1fr]">
      <div className="flex flex-col gap-12">
        <Figure
          number={1}
          title="Similarity matrix"
          kind="measured"
          caption={`Each cell is one pair (n = ${data.n}); darker is more alike. Rows and columns are ordered by average-linkage clustering, so groups of alike specimens sit together. Outlined cells are near-duplicates (≥ ${th.value.toFixed(2)}). Select a cell to compare the two.`}
          method={method}
          data={
            <DataTable<Record<string, unknown>>
              caption="Pairwise similarity"
              columns={[
                { key: "a", label: "A" },
                { key: "b", label: "B" },
                { key: "s", label: "Similarity", numeric: true },
                { key: "p", label: "Palette ΔE00", numeric: true },
                { key: "t", label: "Texture distance", numeric: true },
              ]}
              rows={pairs
                .sort((x, y) => y.s - x.s)
                .map((p) => ({
                  a: label(p.a.catalogue_number),
                  b: label(p.b.catalogue_number),
                  s: p.s.toFixed(3),
                  p: at(data.palette_distance, p.i, p.j).toFixed(1),
                  t: at(data.texture_distance, p.i, p.j).toFixed(2),
                }))}
            />
          }
        >
          <SimilarityMatrix
            labels={labels}
            order={data.order}
            matrix={data.similarity}
            flagged={flagged}
            onSelect={(i, j) => {
              const a = items[i];
              const b = items[j];
              if (a && b) open(a.item_id, b.item_id);
            }}
            title="Similarity matrix"
          />
        </Figure>
        {data.map && (
          <Figure
            number={2}
            title="Map of the collection"
            kind="measured"
            caption="Specimens placed so that distances on the page approximate 1 − similarity (principal coordinates). Dots take each specimen's ground colour; near-duplicates are joined in oxblood. The axes have no units: only distances matter."
            method={`${data.map.method} · axes explain ${data.map.explained.map((e) => `${(e * 100).toFixed(0)}%`).join(" + ")}`}
            data={
              <DataTable<Record<string, unknown>>
                caption="Map coordinates"
                columns={[
                  { key: "no", label: "No." },
                  { key: "x", label: "Axis 1", numeric: true },
                  { key: "y", label: "Axis 2", numeric: true },
                ]}
                rows={items.map((it, i) => ({
                  no: label(it.catalogue_number),
                  x: (data.map!.x[i] ?? 0).toFixed(3),
                  y: (data.map!.y[i] ?? 0).toFixed(3),
                }))}
              />
            }
          >
            <SimilarityMap
              points={items.map((it, i) => ({
                id: it.item_id,
                label: labels[i] ?? "",
                x: data.map!.x[i] ?? 0,
                y: data.map!.y[i] ?? 0,
                hex: it.palette[0]?.hex ?? "#000000",
              }))}
              links={data.near_duplicates.map((p) => [p.a, p.b])}
              explained={data.map.explained}
              onSelect={(id) => navigate(`/specimens/${id}`)}
              title="Principal-coordinates map of the collection"
            />
          </Figure>
        )}
        <section aria-labelledby="dupes-title" className="flex flex-col gap-4">
          <h3 id="dupes-title" className="font-display text-heading text-black">
            Near-duplicates
          </h3>
          <p className="max-w-measure text-caption text-espresso">
            {th.rule === "owner"
              ? `Pairs at or above your threshold, ${th.value.toFixed(2)} (the automatic threshold would be ${th.auto.toFixed(3)}).`
              : th.auto_rule === "p95"
                ? `Pairs at or above ${th.value.toFixed(3)}: the 95th percentile of all ${pairs.length} pair similarities. The usual rule, the upper Tukey fence (Q3 ${th.q3.toFixed(3)} + 1.5 × IQR ${th.iqr.toFixed(3)} = ${th.fence.toFixed(3)}), is above 1 on a collection this size, so no pair could reach it. These are the collection's most alike pairs, not necessarily copies.`
                : `Pairs at or above ${th.value.toFixed(3)}: the upper Tukey fence of all ${pairs.length} pair similarities (Q3 ${th.q3.toFixed(3)} + 1.5 × IQR ${th.iqr.toFixed(3)}). A pair counts as unusually alike for this collection, not as identical.`}
          </p>
          {data.near_duplicates.length === 0 ? (
            <p className="font-display text-body italic text-taupe">None at this threshold.</p>
          ) : (
            <ul className="flex flex-col border-t border-black" aria-label="Near-duplicate pairs">
              {data.near_duplicates.map((p) => (
                <li
                  key={`${p.a}-${p.b}`}
                  className="grid grid-cols-[1fr_6rem_8rem] items-baseline gap-4 border-b border-bone py-2"
                >
                  <span className="font-mono text-caption">
                    {label(p.a)} · {label(p.b)}
                  </span>
                  <span className="text-right font-mono text-body">{p.similarity.toFixed(3)}</span>
                  <Link
                    to={`/similarity/compare/${p.a}/${p.b}`}
                    className="label text-right text-oxblood underline underline-offset-4"
                  >
                    Compare
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </section>
        <Excluded data={data} />
        <BasisNote basis={data.basis} />
      </div>
      <Controls data={data} params={params} onParams={onParams} />
    </div>
  );
}

function NumberField({
  label: text,
  note,
  value,
  min,
  max,
  step,
  onChange,
}: {
  label: string;
  note: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
}) {
  return (
    <label className="grid grid-cols-[1fr_4.5rem] items-baseline gap-3">
      <span className="flex flex-col">
        <span className="text-body text-black">{text}</span>
        <span className="font-mono text-label text-taupe">{note}</span>
      </span>
      <input
        type="number"
        min={min}
        max={max}
        step={step}
        aria-label={text}
        value={value}
        onChange={(e) => {
          const v = Number(e.target.value);
          if (e.target.value !== "" && Number.isFinite(v) && v >= min && v <= max) onChange(v);
        }}
        className="border-b border-espresso bg-transparent py-1 text-right font-mono text-body outline-none focus:border-oxblood"
      />
    </label>
  );
}

function Controls({
  data,
  params,
  onParams,
}: {
  data: Similarity;
  params: SimilarityParams;
  onParams: (p: SimilarityParams) => void;
}) {
  const th = data.threshold!;
  return (
    <aside className="flex flex-col gap-4" aria-label="Weights and threshold">
      <p className="label text-taupe">Weights</p>
      <NumberField
        label="Palette weight"
        note="EMD between palettes, ΔE00"
        value={data.weights.palette ?? 0.6}
        min={0}
        max={10}
        step={0.1}
        onChange={(v) => onParams({ ...params, palette: v })}
      />
      <NumberField
        label="Texture weight"
        note={`Euclidean over ${data.features.length} z-scored features`}
        value={data.weights.texture ?? 0.4}
        min={0}
        max={10}
        step={0.1}
        onChange={(v) => onParams({ ...params, texture: v })}
      />
      <p className="label mt-4 text-taupe">Near-duplicate threshold</p>
      <label className="flex items-center gap-3 text-body">
        <input
          type="checkbox"
          checked={th.rule === "auto"}
          onChange={(e) =>
            onParams({
              ...params,
              threshold: e.target.checked ? null : Number(th.value.toFixed(2)),
            })
          }
        />
        Automatic (Q3 + 1.5 × IQR; 95th percentile when that is 1 or more)
      </label>
      {th.rule === "owner" && (
        <NumberField
          label="Threshold"
          note="similarity, 0–1"
          value={th.value}
          min={0}
          max={1}
          step={0.01}
          onChange={(v) => onParams({ ...params, threshold: v })}
        />
      )}
      <button
        type="button"
        className="label self-start text-oxblood underline underline-offset-4"
        onClick={() => onParams({})}
      >
        Defaults
      </button>
      <p className="font-mono text-label text-espresso" data-testid="similarity-formula">
        {data.formula}
      </p>
      <p className="label mt-4 text-taupe">Texture features</p>
      <ul className="flex flex-col gap-1 font-mono text-label text-espresso">
        {data.features.map((f) => (
          <li key={f.key}>
            {f.label} · {f.unit} · {f.analyzer}
          </li>
        ))}
      </ul>
    </aside>
  );
}
