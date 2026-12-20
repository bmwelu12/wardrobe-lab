import { Link } from "react-router-dom";
import { api, type Item } from "../../../api/client";
import { useAsync } from "../../../api/useAsync";
import { StatementMarker } from "../../../design";
import { PaletteStrip } from "../../../figures/PaletteStrip";
import { label, useSimilarityParams } from "../../similarity/params";

/** § 5: the five most similar specimens (REQUIREMENTS R5.3), with the current weights. */
export function NeighboursSection({ item }: { item: Item }) {
  const [params, , pkey] = useSimilarityParams();
  const p = item.analysis.print;
  const key = p.state === "ok" ? `nb-${item.id}-${p.structure_id}-${p.texture_id}-${pkey}` : null;
  const [res] = useAsync((s) => api.neighbours(item.id, params, s), key);
  return (
    <section
      aria-labelledby="neighbours-title"
      className="flex flex-col gap-6 border-t border-bone pt-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h2 id="neighbours-title" className="flex items-baseline gap-4">
          <span className="label text-taupe">§ 5</span>
          <span className="font-display text-h3 leading-none text-black">Nearest neighbours</span>
        </h2>
        <StatementMarker kind="measured" />
      </div>
      {key === null && (
        <p className="font-mono text-label text-taupe">
          Not measured yet · similarity uses the colour (§ 3) and print (§ 4) measurements.
        </p>
      )}
      {res.state === "error" && key !== null && (
        <p className="font-mono text-label text-taupe">{res.error}</p>
      )}
      {res.state === "ready" && (
        <>
          <ol className="grid grid-cols-2 gap-6 md:grid-cols-5" aria-label="Nearest neighbours">
            {res.data.neighbours.map((n) => (
              <li key={n.item.item_id} className="flex flex-col gap-2">
                <Link
                  to={`/similarity/compare/${item.id}/${n.item.item_id}`}
                  className="flex aspect-[4/5] items-center justify-center bg-ivory-deep p-3"
                  aria-label={`Compare with ${label(n.item.catalogue_number)}`}
                >
                  {n.item.cutout && (
                    <img
                      src={n.item.cutout}
                      alt=""
                      className="max-h-full max-w-full object-contain"
                    />
                  )}
                </Link>
                <PaletteStrip
                  clusters={n.item.palette}
                  height={8}
                  compact
                  title={`Palette of ${label(n.item.catalogue_number)}`}
                />
                <p className="flex items-baseline justify-between font-mono text-label">
                  <span className="text-taupe">
                    {n.rank} ·{" "}
                    <Link to={`/specimens/${n.item.item_id}`} className="text-oxblood underline">
                      {label(n.item.catalogue_number)}
                    </Link>
                  </span>
                  <span className="text-body text-black">{n.similarity.toFixed(2)}</span>
                </p>
                {n.similarity >= res.data.threshold && (
                  <p className="label text-oxblood">Near-duplicate</p>
                )}
              </li>
            ))}
          </ol>
          <p className="font-mono text-label text-taupe">
            similarity snapshot {res.data.snapshot_id} · n = {res.data.n} · weights palette{" "}
            {res.data.weights.palette}, texture {res.data.weights.texture} ·{" "}
            <Link to="/similarity" className="text-oxblood underline">
              the whole collection
            </Link>
          </p>
        </>
      )}
    </section>
  );
}
