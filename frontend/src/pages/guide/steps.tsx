import { Link, NavLink } from "react-router-dom";

export const STEPS = [
  { to: "/upload", n: 1, label: "Upload", summary: "Photograph each piece and say what it is." },
  { to: "/analyse", n: 2, label: "Analyse", summary: "Check each cut-out, then measure." },
  { to: "/discover", n: 3, label: "Discover", summary: "What the measurements say." },
  { to: "/style", n: 4, label: "Style", summary: "Build an outfit and export it for TikTok." },
] as const;

/** The four steps of Experiment 001, always in view. */
export function StepNav() {
  return (
    <nav aria-label="Experiment 001 steps" className="mt-6">
      <ol className="grid grid-cols-2 gap-px border border-black bg-black md:grid-cols-4">
        {STEPS.map((s) => (
          <li key={s.to} className="bg-ivory">
            <NavLink
              to={s.to}
              className={({ isActive }) =>
                `flex h-full flex-col gap-1 px-4 py-3 transition-colors hover:bg-ivory-deep ${
                  isActive ? "bg-ivory-deep" : ""
                }`
              }
            >
              {({ isActive }) => (
                <>
                  <span className={`label ${isActive ? "text-oxblood" : "text-taupe"}`}>
                    Step {s.n}
                  </span>
                  <span
                    className={`font-display text-lead uppercase tracking-[0.06em] ${
                      isActive
                        ? "text-black underline decoration-oxblood decoration-2 underline-offset-[6px]"
                        : "text-espresso"
                    }`}
                  >
                    {s.label}
                  </span>
                </>
              )}
            </NavLink>
          </li>
        ))}
      </ol>
    </nav>
  );
}

/** A step page's heading, with the way on to the next step. */
export function StepHeader({ n, title, lead }: { n: 1 | 2 | 3 | 4; title: string; lead: string }) {
  return (
    <header className="flex flex-col gap-3 pt-10">
      <p className="label text-taupe">Experiment 001 · Step {n} of 4</p>
      <h1 className="font-display text-h2 leading-tight text-black md:text-h1">{title}</h1>
      <p className="max-w-measure font-serif text-lead text-espresso">{lead}</p>
    </header>
  );
}

export function NextStep({ n, ready, note }: { n: 1 | 2 | 3; ready: boolean; note?: string }) {
  const next = STEPS[n];
  return (
    <div className="mt-12 flex flex-wrap items-center gap-6 border-t border-black pt-6">
      <Link
        to={next.to}
        className={`label px-5 py-3 transition-colors ${
          ready
            ? "bg-black text-ivory hover:bg-oxblood"
            : "border border-espresso text-espresso hover:border-oxblood hover:text-oxblood"
        }`}
      >
        Next: {next.label} →
      </Link>
      {note && <p className="font-serif text-body text-taupe">{note}</p>}
    </div>
  );
}
