import { BasisNote } from "../../pages/sessions/BasisNote";
import { Link } from "react-router-dom";
import { api, type FindingOut, type Findings } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { DataTable, Figure, SectionHeading, StatementMarker } from "../../design";
import { FindingChart } from "../../figures/FindingChart";
import { ProfileFigure } from "../../figures/ProfileFigure";

const no = (id: number) => `No. ${String(id).padStart(3, "0")}`;

/** Experiment 001 findings (ROADMAP M8): the Obsession Profile, then one section per metric. */
export function FindingsPage() {
  const [res] = useAsync((s) => api.findings("e001", s), "findings-e001");
  return (
    <article className="flex flex-col gap-12">
      {res.state === "error" && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {res.error}
        </p>
      )}
      {res.state === "loading" && <p className="label text-taupe">Computing the findings…</p>}
      {res.state === "ready" && <FindingsView data={res.data} />}
    </article>
  );
}

// Wear frequency is still recorded and computed, but not shown: colour and print findings
// describe what is photographed, never how often something is worn.
const HIDDEN = new Set(["wear_rate"]);

function FindingsView({ data: all }: { data: Findings }) {
  const data = { ...all, findings: all.findings.filter((f) => !HIDDEN.has(f.key)) };
  const items = new Map(data.items.map((i) => [i.id, i]));
  const method = `Experiment ${data.experiment.number} v${data.experiment.version} · snapshot ${data.snapshot_id} · as of ${data.as_of} · ${data.duration_ms} ms`;
  const ready = data.findings.filter((f) => f.status === "ok").length;
  return (
    <>
      <header className="flex flex-col gap-5 border-b border-black pb-8">
        <p className="label text-taupe">Experiment {data.experiment.number} · Findings</p>
        <h1 className="max-w-measure font-display text-h2 leading-tight text-black md:text-h1">
          {data.experiment.title}
        </h1>
        <p className="max-w-measure text-lead text-espresso">{data.experiment.question}</p>
        <p className="max-w-measure text-body text-espresso">
          &ldquo;Obsession&rdquo; cannot be measured directly. Here it becomes nine findings, each
          with its formula, its <em>n</em> and the pieces behind it, and a profile of five axes
          compared with chance. There is deliberately no single obsession score: adding unlike
          quantities together would hide the method.
        </p>
        <p className="font-mono text-label text-taupe" data-testid="findings-meta">
          {data.n_specimens} measured print piece{data.n_specimens === 1 ? "" : "s"} of{" "}
          {data.n_items} catalogued · {ready} of {data.findings.length} findings available ·{" "}
          {method}
        </p>
      </header>

      <section aria-labelledby="profile-title" className="flex flex-col gap-6">
        <SectionHeading id="profile-title" number="0" title="Obsession Profile" />
        <Figure
          number={1}
          title="Obsession Profile"
          kind="measured"
          caption={
            <>
              {data.profile.reading} The shaded band holds 90 % of each null reference&rsquo;s
              draws. Family loyalty rests on recorded print families; escalation combines measured
              intensity with recorded dates.
            </>
          }
          method={`${method} · seeded null references`}
          data={
            <DataTable<Record<string, unknown>>
              caption="Profile axes"
              columns={[
                { key: "axis", label: "Axis" },
                { key: "kind", label: "Kind" },
                { key: "observed", label: "Observed" },
                { key: "pct", label: "Percentile", numeric: true },
                { key: "null", label: "Null reference" },
              ]}
              rows={data.profile.axes.map((a) => ({
                axis: a.label,
                kind: a.kind,
                observed: a.observed_display,
                pct: a.percentile === null ? "—" : a.percentile.toFixed(1),
                null: a.null
                  ? `${a.null.description} (${a.null.draws.toLocaleString("en-GB")} draws, seed ${a.null.seed})`
                  : (a.reason ?? ""),
              }))}
            />
          }
        >
          <ProfileFigure axes={data.profile.axes} />
        </Figure>
        <dl className="grid gap-x-8 gap-y-4 md:grid-cols-2">
          {data.profile.axes.map((a) => (
            <div key={a.key} className="flex flex-col gap-1 border-t border-bone pt-3">
              <dt className="flex items-baseline justify-between gap-4">
                <span className="font-display text-lead italic text-black">{a.label}</span>
                <StatementMarker kind={a.kind} />
              </dt>
              <dd className="text-caption text-espresso">
                {a.status === "ok" ? a.reading : a.reason}
              </dd>
              {a.null && (
                <dd className="font-mono text-label text-taupe">
                  Null: {a.null.description}. Median {fmtNum(a.null.median)}, 90 % between{" "}
                  {fmtNum(a.null.p5)} and {fmtNum(a.null.p95)}.
                </dd>
              )}
            </div>
          ))}
        </dl>
      </section>

      <BasisNote basis={data.basis} />

      {data.findings.map((f, i) => (
        <FindingSection key={f.key} finding={f} figure={i + 2} method={method} items={items} />
      ))}

      {data.excluded.length > 0 && (
        <p className="font-mono text-label text-taupe">
          Not in the print metrics:{" "}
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

function fmtNum(v: number) {
  return Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(3);
}

function FindingSection({
  finding: f,
  figure,
  method,
  items,
}: {
  finding: FindingOut;
  figure: number;
  method: string;
  items: Map<number, Findings["items"][number]>;
}) {
  const id = `finding-${f.key}`;
  return (
    <section
      aria-labelledby={id}
      className="grid gap-8 border-t border-black pt-8 xl:grid-cols-[1fr_1.4fr]"
      data-testid={id}
    >
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-baseline justify-between gap-4">
          <SectionHeading id={id} number={f.number} title={f.title} />
          <span className="flex gap-4">
            {f.kinds.map((k) => (
              <StatementMarker key={k} kind={k} />
            ))}
          </span>
        </div>
        {f.status === "ok" ? (
          <p className="font-mono text-h3 leading-none text-black" data-testid={`${id}-value`}>
            {f.display}
            {f.unit && <span className="ml-2 text-lead text-taupe">{f.unit}</span>}
          </p>
        ) : (
          <p className="font-display text-lead italic text-espresso" data-testid={`${id}-reason`}>
            Not available yet: {f.reason}.
          </p>
        )}
        <p className="max-w-measure text-body text-espresso">{f.reading}</p>
        <p className="font-mono text-label text-taupe">
          {f.formula} · n = {f.n}
        </p>
        {f.stats.length > 0 && (
          <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-1 border-t border-bone pt-3">
            {f.stats.map((s) => (
              <div key={s.label} className="contents">
                <dt className="label text-taupe">{s.label}</dt>
                <dd className="font-mono text-label text-black">{s.value}</dd>
              </div>
            ))}
          </dl>
        )}
        {f.items.length > 0 && (
          <div className="flex flex-col gap-2">
            <p className="label text-taupe">Pieces behind this finding</p>
            <ul className="flex flex-wrap gap-2" aria-label={`Pieces behind ${f.title}`}>
              {f.items.map((itemId) => {
                const it = items.get(itemId);
                return (
                  <li key={itemId}>
                    <Link
                      to={`/specimens/${itemId}`}
                      className="flex items-center gap-2 border border-bone px-2 py-1 font-mono text-label text-black hover:border-black"
                    >
                      {it?.cutout && (
                        <img src={it.cutout} alt="" className="h-6 w-6 object-contain" />
                      )}
                      {no(itemId)}
                      {it?.name ? <span className="text-taupe">{it.name}</span> : null}
                    </Link>
                  </li>
                );
              })}
            </ul>
          </div>
        )}
      </div>
      {f.status === "ok" && f.chart.type !== "none" && (
        <Figure
          number={figure}
          title={f.title}
          kind={f.kinds.includes("measured") ? "measured" : "recorded"}
          caption={`${f.chart.unit.charAt(0).toUpperCase()}${f.chart.unit.slice(1)}. ${f.reading}`}
          method={`${method} · finding ${f.number}`}
          data={
            <DataTable<Record<string, unknown>>
              caption={f.title}
              columns={[
                { key: "label", label: f.chart.type === "curve" ? "Threshold" : "Label" },
                ...(f.chart.type === "scatter" ? [{ key: "x", label: "Year", numeric: true }] : []),
                { key: "value", label: f.chart.unit, numeric: true },
              ]}
              rows={f.chart.rows.map((r) => ({
                label: r.hex && !r.item_id ? `${r.label} ${r.hex}` : r.label,
                x: r.x === null || r.x === undefined ? "" : r.x.toFixed(2),
                value: String(r.value),
              }))}
            />
          }
        >
          <FindingChart chart={f.chart} title={f.title} />
        </Figure>
      )}
    </section>
  );
}
