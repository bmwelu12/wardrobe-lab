import { Link } from "react-router-dom";
import { api, type Outfits } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { DataTable, SectionHeading, StatementMarker } from "../../design";
import { no, OutfitEntry } from "./OutfitEntry";

export function runLine(data: Outfits): string {
  const s = data.stats;
  return [
    `${s.pieces} pieces in the pool`,
    `${s.candidates.toLocaleString("en-GB")} combinations`,
    `${s.pruned.toLocaleString("en-GB")} pruned by constraints`,
    `${s.rejected.toLocaleString("en-GB")} rejected`,
    `${s.valid.toLocaleString("en-GB")} valid`,
    data.rule_set.version ? `rules v${data.rule_set.version}` : "unsaved rules",
    `engine v${data.engine_version}`,
    data.run_id ? `run ${data.run_id}` : null,
    data.duration_ms !== null ? `${data.duration_ms} ms` : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** Outfit recommendations (REQUIREMENTS §7). Every outfit is a styling opinion. */
export function OutfitsPage() {
  const [res, reload] = useAsync((s) => api.outfits(s), "outfits");
  return (
    <article className="flex flex-col gap-10">
      <header className="flex flex-col gap-4 border-b border-black pb-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <SectionHeading id="outfits-title" number="7" title="Outfits" />
          <StatementMarker kind="opinion" />
        </div>
        <p className="max-w-measure text-body text-espresso">
          Combinations of two to four pieces proposed by the styling rules. The rules are opinions
          written down in a readable file; they use measured colours and print intensity and your
          records of type and print family. A score says how much of the rules&rsquo; preference
          weight an outfit earns, not whether it is good. Each outfit shows every rule it met or
          broke, and the values behind it.
        </p>
        <p>
          <Link to="/outfits/rules" className="label text-oxblood underline underline-offset-4">
            Read and edit the rules
          </Link>
        </p>
      </header>
      {res.state === "error" && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {res.error}
        </p>
      )}
      {res.state === "loading" && <p className="label text-taupe">Trying combinations…</p>}
      {res.state === "ready" && (
        <OutfitsView
          data={res.data}
          onFeedback={async (ids, verdict, rec) => {
            await api.outfitFeedback(ids, verdict, rec);
            reload();
          }}
        />
      )}
    </article>
  );
}

export function OutfitsView({
  data,
  onFeedback,
}: {
  data: Outfits;
  onFeedback?: (
    ids: number[],
    verdict: "worn" | "rejected" | "cleared",
    rec: number | null,
  ) => Promise<void>;
}) {
  const pieces = new Map(data.pieces.map((p) => [p.id, p]));
  const rejected = Object.entries(data.stats.rejected_by).filter(([, n]) => n > 0);
  return (
    <>
      <p className="font-mono text-label text-taupe" data-testid="outfits-meta">
        {runLine(data)}
      </p>
      {data.outfits.length === 0 ? (
        <p className="max-w-measure text-body text-espresso" data-testid="no-outfits">
          {data.stats.pieces < 2
            ? "No outfits yet: a piece joins the pool once its type is recorded and its colours and print are measured."
            : "The rules allow none of the combinations. Loosen a constraint in the rules."}
        </p>
      ) : (
        <ol className="flex flex-col">
          {data.outfits.map((o) => (
            <OutfitEntry
              key={`${o.rank}-${o.item_ids.join(",")}`}
              outfit={o}
              pieces={pieces}
              onFeedback={onFeedback && ((v) => void onFeedback(o.item_ids, v, o.id))}
            />
          ))}
        </ol>
      )}
      {rejected.length > 0 && (
        <section aria-labelledby="not-shown" className="flex flex-col gap-3">
          <h2 id="not-shown" className="font-display text-h3 italic text-black">
            Why the other combinations are not shown
          </h2>
          <DataTable<Record<string, unknown>>
            caption="Combinations removed by each constraint (each counted once, under the first rule that removed it)"
            columns={[
              { key: "rule", label: "Constraint" },
              { key: "n", label: "Combinations removed", numeric: true },
            ]}
            rows={rejected.map(([rule, n]) => ({ rule, n: n.toLocaleString("en-GB") }))}
          />
        </section>
      )}
      {data.excluded.length > 0 && (
        <p className="font-mono text-label text-taupe">
          Not in the pool:{" "}
          {data.excluded.map((e, k) => (
            <span key={e.item_id}>
              {k > 0 && " · "}
              <Link to={`/specimens/${e.item_id}`} className="text-oxblood underline">
                {no(e.item_id)}
              </Link>{" "}
              ({e.reason})
            </span>
          ))}
        </p>
      )}
    </>
  );
}
