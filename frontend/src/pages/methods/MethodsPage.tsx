import { api, type Method } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { SectionHeading, StatementMarker } from "../../design";

const STAGE: Record<Method["stage"], string> = {
  preparation: "Preparation",
  isolation: "Isolation",
  measurement: "Measurement",
  collection: "Collection",
  experiment: "Experiment",
  styling: "Styling (opinion)",
};

function paramValue(v: unknown): string {
  if (v === null) return "auto";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

export function MethodsPage() {
  const [methods] = useAsync((s) => api.methods(s), "methods");
  return (
    <section className="flex flex-col gap-10 py-12">
      <SectionHeading number="§ M" title="Methods" />
      <p className="max-w-measure text-lead text-espresso">
        Every step that produces a measurement, with its version and parameters. Results are stored
        with the version and parameters that made them, so any figure can be traced back here and
        reproduced.
      </p>
      {methods.state === "error" && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {methods.error}
        </p>
      )}
      {methods.state === "ready" &&
        methods.data.map((m, i) => (
          <article
            key={m.name}
            aria-labelledby={`method-${i}`}
            className="grid gap-8 border-t border-black pt-6 lg:grid-cols-[2fr_3fr]"
          >
            <div className="flex flex-col gap-3">
              <p className="label text-taupe">
                {String(i + 1).padStart(2, "0")} · {STAGE[m.stage]}
              </p>
              <h2 id={`method-${i}`} className="font-mono text-lead text-black">
                {m.name} <span className="text-taupe">v{m.version}</span>
              </h2>
              <p className="text-body text-espresso">{m.summary}</p>
              <p className="font-mono text-label text-taupe">
                {m.runs} run{m.runs === 1 ? "" : "s"} stored
                {m.last_run ? ` · last ${m.last_run.slice(0, 10)}` : ""}
              </p>
              {m.stage === "styling" ? (
                <StatementMarker kind="opinion" />
              ) : (
                m.stage !== "preparation" && <StatementMarker kind="measured" />
              )}
            </div>
            <div className="flex flex-col gap-6">
              <table
                className="w-full border-y border-black text-left"
                aria-label={`${m.name} parameters`}
              >
                <thead>
                  <tr className="border-b border-bone">
                    <th scope="col" className="label px-2 py-1.5 font-medium text-black">
                      Parameter
                    </th>
                    <th scope="col" className="label px-2 py-1.5 text-right font-medium text-black">
                      Value
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(m.params).map(([k, v]) => (
                    <tr key={k} className="even:bg-ivory-deep">
                      <td className="px-2 py-1 font-mono text-caption">{k}</td>
                      <td className="px-2 py-1 text-right font-mono text-caption tabular-nums">
                        {paramValue(v)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
              <div>
                <p className="label mb-2 text-black">Limitations</p>
                <ul className="flex list-disc flex-col gap-1 pl-5">
                  {m.limitations.map((l) => (
                    <li key={l} className="text-caption text-espresso">
                      {l}
                    </li>
                  ))}
                </ul>
              </div>
            </div>
          </article>
        ))}
    </section>
  );
}
