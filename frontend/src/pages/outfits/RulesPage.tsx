import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { api, type RuleSet, type RulesPreview } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { Button, SectionHeading, StatementMarker } from "../../design";
import { OutfitEntry } from "./OutfitEntry";
import { runLine } from "./OutfitsPage";

const PREVIEW_DELAY = 600;
const PREVIEW_SHOWN = 5;

/** Character offset of the start of a 1-based line. */
export function lineOffset(text: string, line: number): number {
  let at = 0;
  for (let i = 1; i < line; i++) {
    const next = text.indexOf("\n", at);
    if (next < 0) return text.length;
    at = next + 1;
  }
  return at;
}

const CHECKS: [string, string][] = [
  ["count", "How many pieces match a filter: min, max or both."],
  [
    "colour_distance",
    "CIEDE2000 between two pieces' colours (between: [filter, filter]) or to a fixed colour (to: '#6B1E24'). colour: ground (largest cluster) or any (closest colour covering at least min_share).",
  ],
  [
    "metric_difference",
    "|difference| of a measured metric between two pieces: print_intensity, edge_density, motif_density, print_scale, contrast_rms, entropy_bits, glcm_contrast, glcm_homogeneity, high_freq_rms, high_freq_share.",
  ],
  ["combination", "require: filters that must each be present; forbid: pairs that must not meet."],
];

/** The styling rules editor (REQUIREMENTS R7.1): YAML, validation and a live preview. */
export function RulesPage() {
  const [res, , replace] = useAsync((s) => api.rules(s), "styling-rules");
  return (
    <article className="flex flex-col gap-10">
      <header className="flex flex-col gap-4 border-b border-black pb-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <SectionHeading id="rules-title" number="7.1" title="Styling rules" />
          <StatementMarker kind="opinion" />
        </div>
        <p className="max-w-measure text-body text-espresso">
          The opinions behind every outfit, in a file you can read and change. A <em>constraint</em>{" "}
          removes outfits that break it; a <em>preference</em> adds its weight to the score of
          outfits that meet it. Rules can only combine the four check types below; they cannot run
          code. Each saved version is kept.
        </p>
        <p>
          <Link to="/outfits" className="label text-oxblood underline underline-offset-4">
            Back to the outfits
          </Link>
        </p>
      </header>
      {res.state === "error" && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {res.error}
        </p>
      )}
      {res.state === "ready" && <Editor saved={res.data} onSaved={replace} />}
    </article>
  );
}

function Editor({ saved, onSaved }: { saved: RuleSet; onSaved: (r: RuleSet) => void }) {
  const [text, setText] = useState(saved.yaml);
  const [preview, setPreview] = useState<RulesPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [note, setNote] = useState<string | null>(null);
  const area = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    const ctrl = new AbortController();
    const timer = window.setTimeout(() => {
      setBusy(true);
      api
        .previewRules(text, ctrl.signal)
        .then(setPreview)
        .catch((e: unknown) => {
          if (!ctrl.signal.aborted) setNote(e instanceof Error ? e.message : String(e));
        })
        .finally(() => !ctrl.signal.aborted && setBusy(false));
    }, PREVIEW_DELAY);
    return () => {
      window.clearTimeout(timer);
      ctrl.abort();
    };
  }, [text]);

  const goto = (line: number | null) => {
    const el = area.current;
    if (!el || !line) return;
    const start = lineOffset(text, line);
    const end = text.indexOf("\n", start);
    el.focus();
    el.setSelectionRange(start, end < 0 ? text.length : end);
  };

  const changed = text !== saved.yaml;
  const valid = preview?.valid ?? false;
  const result = preview?.result;
  const pieces = new Map((result?.pieces ?? []).map((p) => [p.id, p]));

  return (
    <div className="grid gap-10 lg:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
      <section aria-labelledby="yaml-title" className="flex flex-col gap-3">
        <div className="flex flex-wrap items-baseline justify-between gap-3">
          <h2 id="yaml-title" className="font-display text-h3 italic text-black">
            styling_rules.yaml
          </h2>
          <p className="font-mono text-label text-taupe" data-testid="rules-version">
            Saved: v{saved.version} · {new Date(saved.created_at).toLocaleString("en-GB")}
            {saved.is_default ? " · the default" : ""}
          </p>
        </div>
        <label htmlFor="rules-yaml" className="sr-only">
          Styling rules (YAML)
        </label>
        <textarea
          id="rules-yaml"
          ref={area}
          value={text}
          spellCheck={false}
          onChange={(e) => {
            setText(e.target.value);
            setNote(null);
          }}
          rows={32}
          className="w-full resize-y border border-bone bg-ivory p-4 font-mono text-label leading-relaxed text-black outline-none focus:border-oxblood"
        />
        <div className="flex flex-wrap items-center gap-5">
          <Button
            disabled={!changed || !valid || busy}
            onClick={async () => {
              try {
                const r = await api.saveRules(text);
                onSaved(r);
                setNote(`Saved as version ${r.version}. The outfits now use it.`);
              } catch (e) {
                setNote(e instanceof Error ? e.message : String(e));
              }
            }}
          >
            Save as v{saved.version + 1}
          </Button>
          <Button variant="text" disabled={!changed} onClick={() => setText(saved.yaml)}>
            Discard changes
          </Button>
          <Button variant="text" onClick={async () => setText((await api.defaultRules()).yaml)}>
            Load the default rules
          </Button>
        </div>
        {note && (
          <p role="status" className="font-mono text-label text-espresso">
            {note}
          </p>
        )}
        <dl className="mt-4 flex flex-col gap-2 border-t border-bone pt-4">
          {CHECKS.map(([k, v]) => (
            <div key={k} className="grid grid-cols-[10rem_1fr] gap-4">
              <dt className="font-mono text-label text-black">{k}</dt>
              <dd className="text-caption text-espresso">{v}</dd>
            </div>
          ))}
          <div className="grid grid-cols-[10rem_1fr] gap-4">
            <dt className="font-mono text-label text-black">filters</dt>
            <dd className="text-caption text-espresso">
              print (true / false), type, category, print_family: recorded fields. A list means any
              of them. Pieces with no recorded print family count as print.
            </dd>
          </div>
        </dl>
      </section>

      <section aria-labelledby="preview-title" className="flex flex-col gap-4" aria-live="polite">
        <h2 id="preview-title" className="font-display text-h3 italic text-black">
          Preview{changed ? " (unsaved)" : ""}
        </h2>
        {busy && <p className="label text-taupe">Trying combinations…</p>}
        {preview && !preview.valid && (
          <ul className="flex flex-col gap-1" data-testid="rule-errors">
            {preview.errors.map((e, i) => (
              <li key={i} className="font-mono text-label text-oxblood">
                <button type="button" className="underline" onClick={() => goto(e.line)}>
                  {e.line ? `line ${e.line}` : "file"}
                </button>{" "}
                {e.path}: {e.message}
              </li>
            ))}
          </ul>
        )}
        {result && (
          <>
            <p className="font-mono text-label text-taupe" data-testid="preview-meta">
              {runLine(result)}
            </p>
            {result.outfits.length === 0 ? (
              <p className="text-body text-espresso">These rules allow no outfit.</p>
            ) : (
              <ol className="flex flex-col">
                {result.outfits.slice(0, PREVIEW_SHOWN).map((o) => (
                  <OutfitEntry key={o.item_ids.join(",")} outfit={o} pieces={pieces} />
                ))}
              </ol>
            )}
            {result.outfits.length > PREVIEW_SHOWN && (
              <p className="label text-taupe">
                + {result.outfits.length - PREVIEW_SHOWN} more after saving
              </p>
            )}
          </>
        )}
      </section>
    </div>
  );
}
