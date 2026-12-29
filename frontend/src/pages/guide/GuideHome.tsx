import { WEB } from "../../web/mode";
import { Link } from "react-router-dom";
import { api } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { STEPS } from "./steps";
import { analyseStage, needsDetails } from "./stage";

/** The front page: Experiment 001 in four steps, with where each one stands. */
export function GuideHome() {
  const [items] = useAsync((s) => api.listItems({}, s), "guide-home");
  const list = items.state === "ready" ? items.data : null;
  const described = list?.filter((i) => !needsDetails(i)) ?? [];
  const measured = described.filter((i) => analyseStage(i) === "done");
  const enough = measured.length >= 3;
  const waiting = described.length - measured.length;

  const status = list
    ? [
        list.length === 0
          ? "No pieces yet"
          : `${list.length} piece${list.length === 1 ? "" : "s"}${
              list.length - described.length
                ? ` · ${list.length - described.length} need details`
                : ""
            }`,
        described.length === 0
          ? "Nothing to analyse yet"
          : `${measured.length} measured${waiting ? ` · ${waiting} to go` : ""}`,
        enough
          ? "Findings ready"
          : `Needs ${3 - measured.length} more measured piece${3 - measured.length === 1 ? "" : "s"}`,
        enough ? "Ready to style" : "After Discover",
      ]
    : ["", "", "", ""];
  const next = !list
    ? null
    : list.length === 0 || described.length < list.length
      ? STEPS[0]
      : waiting > 0 || !enough
        ? STEPS[1]
        : STEPS[2];

  return (
    <div className="pb-16 pt-10">
      <p className="label text-taupe">Experiment 001</p>
      <h1 className="mt-3 max-w-4xl font-display text-h2 leading-[1.05] text-black md:text-display md:leading-[0.95]">
        Can you quantify an obsession?
      </h1>
      <p className="mt-6 max-w-measure font-serif text-lead text-espresso">
        Photograph your animal prints, let the lab measure them, and find out what your wardrobe
        says about you, in numbers taken from your own photographs. Four steps, all{" "}
        {WEB ? "in this browser, on this device" : "on this computer"}.
      </p>
      {next && (
        <Link
          to={next.to}
          className="label mt-8 inline-block bg-black px-6 py-4 text-ivory transition-colors hover:bg-oxblood"
        >
          {list && list.length === 0 ? "Start: upload your pieces →" : `Continue: ${next.label} →`}
        </Link>
      )}
      {items.state === "error" && (
        <p role="alert" className="mt-6 font-mono text-label text-oxblood">
          Could not reach the lab: {items.error}
        </p>
      )}
      <ol className="mt-14 grid gap-px border border-black bg-black md:grid-cols-4">
        {STEPS.map((s, i) => (
          <li key={s.to} className="bg-ivory">
            <Link
              to={s.to}
              className="flex h-full flex-col gap-3 p-6 transition-colors hover:bg-ivory-deep"
            >
              <span className="label text-taupe">Step {s.n}</span>
              <span className="font-display text-h3 uppercase tracking-[0.06em] text-black">
                {s.label}
              </span>
              <span className="font-serif text-body text-espresso">{s.summary}</span>
              <span className="label mt-auto pt-4 text-oxblood" data-testid={`home-status-${s.n}`}>
                {status[i]}
              </span>
            </Link>
          </li>
        ))}
      </ol>
    </div>
  );
}
