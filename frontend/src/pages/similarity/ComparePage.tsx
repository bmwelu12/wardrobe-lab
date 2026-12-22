import { Link, useParams } from "react-router-dom";
import { api, type Compare, type SimilarityItem } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { DataTable, Figure, SectionHeading, StatementMarker } from "../../design";
import { PaletteFlow } from "../../figures/PaletteFlow";
import { label, useSimilarityParams } from "./params";

const ordinal = (n: number) => {
  const s = n % 100 >= 11 && n % 100 <= 13 ? "th" : ({ 1: "st", 2: "nd", 3: "rd" }[n % 10] ?? "th");
  return `${n}${s}`;
};

/** Two specimens side by side (REQUIREMENTS R5.3): what the similarity is made of. */
export function ComparePage() {
  const { a, b } = useParams();
  const [params, , key] = useSimilarityParams();
  const [res] = useAsync(
    (s) => api.compare(Number(a), Number(b), params, s),
    `compare-${a}-${b}-${key}`,
  );
  return (
    <article className="flex flex-col gap-10">
      <Link to="/similarity" className="label text-oxblood underline underline-offset-4">
        ← Similarity
      </Link>
      {res.state === "loading" && <p className="label text-taupe">Measuring…</p>}
      {res.state === "error" && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {res.error}
        </p>
      )}
      {res.state === "ready" && <CompareView data={res.data} />}
    </article>
  );
}

function Plate({ item }: { item: SimilarityItem }) {
  return (
    <div className="flex flex-col gap-3">
      <div className="flex aspect-[4/5] items-center justify-center bg-ivory-deep p-6">
        {item.cutout ? (
          <img
            src={item.cutout}
            alt={`${label(item.catalogue_number)}, isolated`}
            className="max-h-full max-w-full object-contain"
          />
        ) : (
          <span className="label text-taupe">No photograph</span>
        )}
      </div>
      <Link
        to={`/specimens/${item.item_id}`}
        className="label text-oxblood underline underline-offset-4"
      >
        {label(item.catalogue_number)}
      </Link>
      <p className="font-display text-lead italic leading-tight text-black">
        {item.name ?? "Untitled specimen"}
      </p>
      <p className="font-mono text-label text-taupe">
        colour result {item.colour_result} · print result {item.print_result} · texture result{" "}
        {item.texture_result}
      </p>
    </div>
  );
}

function CompareView({ data }: { data: Compare }) {
  const A = label(data.a.catalogue_number);
  const B = label(data.b.catalogue_number);
  const wp = data.weights.palette ?? 0;
  const wt = data.weights.texture ?? 0;
  const contribution = (w: number, d: number) => (w * d) / (wp + wt);
  const method = `similarity snapshot ${data.snapshot_id} · n = ${data.n} · ${data.formula}`;
  return (
    <>
      <header className="flex flex-col gap-4 border-b border-black pb-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <SectionHeading id="compare-title" number="5·C" title={`${A} and ${B}`} />
          <StatementMarker kind="measured" />
        </div>
      </header>
      <div className="grid gap-10 md:grid-cols-[1fr_1fr_1.2fr]">
        <Plate item={data.a} />
        <Plate item={data.b} />
        <div className="flex flex-col gap-4">
          <p className="label text-taupe">Similarity</p>
          <p className="font-mono text-display leading-none text-black" data-testid="similarity">
            {data.similarity.toFixed(2)}
          </p>
          {data.near_duplicate && (
            <p className="label text-oxblood">
              Near-duplicate (≥ {data.threshold.toFixed(3)}: {data.threshold_rule})
            </p>
          )}
          <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-2 border-t border-black pt-3 font-mono text-caption">
            <dt className="text-espresso">Palette distance</dt>
            <dd className="text-right">{data.palette_distance.toFixed(1)} ΔE00</dd>
            <dt className="text-taupe">÷ collection max → × {wp}</dt>
            <dd className="text-right text-taupe">
              {data.palette_norm.toFixed(3)} → {contribution(wp, data.palette_norm).toFixed(3)}
            </dd>
            <dt className="text-espresso">Texture distance</dt>
            <dd className="text-right">{data.texture_distance.toFixed(2)}</dd>
            <dt className="text-taupe">÷ collection max → × {wt}</dt>
            <dd className="text-right text-taupe">
              {data.texture_norm.toFixed(3)} → {contribution(wt, data.texture_norm).toFixed(3)}
            </dd>
            <dt className="border-t border-bone pt-2 text-black">1 − sum</dt>
            <dd className="border-t border-bone pt-2 text-right text-black">
              {data.similarity.toFixed(3)}
            </dd>
          </dl>
          <p className="text-caption text-espresso">
            {B} is {A}'s {ordinal(data.rank_of_b_for_a)} most similar specimen, and {A} is {B}'s{" "}
            {ordinal(data.rank_of_a_for_b)}, out of {data.n - 1}.
          </p>
        </div>
      </div>

      <Figure
        number={1}
        title="Palette flow"
        kind="measured"
        caption={`The cheapest way to repaint ${A}'s palette into ${B}'s: each ribbon carries a share of the surface from one colour to another. The palette distance is the average colour change over all ribbons, ${data.palette_distance.toFixed(1)} ΔE00.`}
        method={method}
        data={
          <DataTable<Record<string, unknown>>
            caption="Palette flows"
            columns={[
              { key: "from", label: A },
              { key: "to", label: B },
              { key: "mass", label: "Share moved", numeric: true },
              { key: "de", label: "ΔE00", numeric: true },
            ]}
            rows={data.flows.map((f) => ({
              from: data.a.palette[f.a]?.hex,
              to: data.b.palette[f.b]?.hex,
              mass: `${(f.mass * 100).toFixed(1)}%`,
              de: f.delta_e00.toFixed(1),
            }))}
          />
        }
      >
        <PaletteFlow
          a={data.a.palette}
          b={data.b.palette}
          flows={data.flows}
          labelA={A}
          labelB={B}
          title={`Palette flow from ${A} to ${B}`}
        />
      </Figure>

      <section aria-labelledby="shared-title" className="flex flex-col gap-3">
        <h3 id="shared-title" className="font-display text-heading text-black">
          Shared colours
        </h3>
        <p className="max-w-measure text-caption text-espresso">
          Colours whose flow moves them by at most {data.shared_delta_e00} ΔE00: close enough to
          read as the same colour side by side under the same light.
        </p>
        {data.shared.length === 0 ? (
          <p className="font-display text-body italic text-taupe">None within that distance.</p>
        ) : (
          <ul className="flex flex-col border-t border-black" aria-label="Shared colours">
            {data.shared.map((s) => {
              const ca = data.a.palette[s.a];
              const cb = data.b.palette[s.b];
              return (
                <li
                  key={`${s.a}-${s.b}`}
                  className="grid grid-cols-[2rem_2rem_1fr_6rem_6rem] items-center gap-4 border-b border-bone py-2 font-mono text-caption"
                >
                  <span className="h-6 w-6" style={{ background: ca?.hex }} />
                  <span className="h-6 w-6" style={{ background: cb?.hex }} />
                  <span>
                    {ca?.hex} · {cb?.hex}
                    {ca?.name ? ` · ${ca.name}` : ""}
                  </span>
                  <span className="text-right">{(s.mass * 100).toFixed(1)}%</span>
                  <span className="text-right text-taupe">ΔE00 {s.delta_e00.toFixed(1)}</span>
                </li>
              );
            })}
          </ul>
        )}
      </section>

      <section aria-labelledby="texture-title" className="flex flex-col gap-3">
        <h3 id="texture-title" className="font-display text-heading text-black">
          Print and texture
        </h3>
        <p className="max-w-measure text-caption text-espresso">
          The features behind the texture distance. z is the distance from the collection mean in
          standard deviations; the texture distance is the straight-line distance between the two
          columns of z. A feature not measured on either piece is left out, and the distance over
          the remaining features is scaled up to the full set (Methods).
        </p>
        <DataTable<Record<string, unknown>>
          caption="Texture features compared"
          columns={[
            { key: "f", label: "Feature" },
            { key: "a", label: A, numeric: true },
            { key: "b", label: B, numeric: true },
            { key: "za", label: `z ${A}`, numeric: true },
            { key: "zb", label: `z ${B}`, numeric: true },
            { key: "d", label: "|Δz|", numeric: true },
          ]}
          rows={data.texture.map((t) => ({
            f: `${t.label} (${t.unit})`,
            a: t.a === null ? "not measured" : t.a.toPrecision(3),
            b: t.b === null ? "not measured" : t.b.toPrecision(3),
            za: t.z_a === null ? "—" : t.z_a.toFixed(2),
            zb: t.z_b === null ? "—" : t.z_b.toFixed(2),
            d: t.z_a === null || t.z_b === null ? "left out" : Math.abs(t.z_a - t.z_b).toFixed(2),
          }))}
        />
      </section>
    </>
  );
}
