import { WEB } from "../../web/mode";
import { useEffect, useMemo, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import {
  api,
  type Discover,
  type Evaluation,
  type Outfit,
  type OutfitPiece,
  type Storyboard,
} from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { StatementMarker } from "../../design";
import { buildBundle, bundleName, download } from "../../studio/export";
import { FORMATS, zoneFor, type Format, type Ground, type SafeZone } from "../../studio/formats";
import { checkScene } from "../../studio/manifest";
import { renderScene } from "../../studio/SceneSvg";
import { FINDING_TITLE, headline, OUTFIT_TEXT, type FindingKey } from "./copy";
import { StepHeader } from "./steps";
import { pieceName } from "./stage";

const today = () => new Date().toISOString().slice(0, 10);
const KEYS: FindingKey[] = ["palette", "roles", "prints", "shorts"];

/** The pieces a finding points to, its largest row first. */
export function findingItems(d: Discover, key: FindingKey): number[] {
  const rows =
    key === "palette"
      ? d.palette.colours.map((c) => c.items)
      : key === "roles"
        ? d.roles.base.map((c) => c.items)
        : key === "prints"
          ? d.prints.families.map((f) => f.items)
          : [d.shorts.pieces.map((p) => p.item_id)];
  return [...new Set(rows.flat())];
}

/** Why an outfit works, written from its own pieces and the rules it passed (opinion). */
export function reasons(outfit: Pick<Outfit, "explanation">): string[] {
  return (outfit.explanation ?? []).map((l) => l.text);
}

/** Up to `n` outfits in rank order, keeping at least one single-print and one mixed-print
 * outfit when the ranked list has them. */
export function mixOfPrints<T>(ranked: T[], prints: (x: T) => number, n = 4): T[] {
  const top = ranked.slice(0, n);
  for (const want of [(k: number) => k === 1, (k: number) => k >= 2]) {
    if (top.some((x) => want(prints(x)))) continue;
    const extra = ranked.slice(n).find((x) => want(prints(x)));
    if (!extra) continue;
    const others = top.filter((x) => !want(prints(x)));
    // Replace the lowest-ranked outfit of the kind there is most of.
    const drop = others[others.length - 1];
    if (drop !== undefined && top.length >= n) top.splice(top.indexOf(drop), 1);
    top.push(extra);
  }
  return top;
}

/** The rules an outfit breaks (constraints that rejected it). */
export function breaks(trace: Outfit["trace"]): string[] {
  return trace
    .filter((t) => t.kind === "constraint" && t.outcome === "rejected")
    .map((t) => t.description);
}

/** The rules behind an outfit in measurement terms, for Technical details only. */
function TechnicalTrace({ trace }: { trace: Outfit["trace"] }) {
  const used = trace.filter((t) => t.outcome === "passed" || t.outcome === "rejected");
  if (used.length === 0) return null;
  return (
    <ul className="flex flex-col gap-2">
      {used.map((t) => (
        <li key={t.rule}>
          <span className="text-black">{t.description}</span>
          {t.technical && <span> {t.technical}</span>}
          {t.checks.map((c, i) => (
            <span key={i} className="block text-taupe">
              {c.summary}
            </span>
          ))}
        </li>
      ))}
    </ul>
  );
}

function PieceImg({ p, className = "" }: { p: OutfitPiece | undefined; className?: string }) {
  if (!p) return <div className={`bg-ivory-deep ${className}`} />;
  return (
    <img
      src={p.cutout ?? ""}
      alt={pieceName(p)}
      title={pieceName(p)}
      className={`bg-ivory-deep object-contain ${className}`}
    />
  );
}

function Section({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section
      className="flex flex-col gap-5 border-t border-black py-8"
      aria-labelledby={`style-${n}`}
    >
      <h2 id={`style-${n}`} className="flex items-baseline gap-4">
        <span className="label text-taupe">{n}</span>
        <span className="font-display text-h3 text-black">{title}</span>
      </h2>
      {children}
    </section>
  );
}

export function StyleStep() {
  const [params, setParams] = useSearchParams();
  const [disc] = useAsync((s) => api.discover(s), "guide-style-discover");
  const [outs] = useAsync((s) => api.outfits(s), "guide-style-outfits");
  const d: Discover | null = disc.state === "ready" ? disc.data : null;
  const o = outs.state === "ready" ? outs.data : null;
  const shown = useMemo(() => (d ? KEYS.filter((k) => d[k].available) : []), [d]);

  const asked = params.get("finding") as FindingKey | null;
  const findingKey = asked && shown.includes(asked) ? asked : (shown[0] ?? null);
  const pool = useMemo(() => o?.pieces ?? [], [o]);
  const byId = (id: number) => pool.find((p) => p.id === id);

  const candidates = useMemo(() => {
    const items = d && findingKey ? findingItems(d, findingKey) : [];
    const inPool = items.filter((id) => pool.some((p) => p.id === id));
    return inPool.length ? inPool : pool.filter((p) => p.print_family !== "none").map((p) => p.id);
  }, [d, findingKey, pool]);
  const [hero, setHero] = useState<number | null>(null);
  useEffect(() => {
    if (hero === null || !candidates.includes(hero)) setHero(candidates[0] ?? null);
  }, [candidates, hero]);

  const suggestions = useMemo(() => {
    if (!o || hero === null) return [];
    const printed = new Set(o.pieces.filter((p) => p.print_family !== "none").map((p) => p.id));
    return mixOfPrints(
      o.outfits.filter((x) => x.item_ids.includes(hero)),
      (x) => x.item_ids.filter((id) => printed.has(id)).length,
    );
  }, [o, hero]);
  const [picked, setChosen] = useState<{ ids: number[]; recommendation: number | null } | null>(
    null,
  );
  // An outfit counts only while it still holds the piece being built around.
  const chosen = picked && hero !== null && picked.ids.includes(hero) ? picked : null;

  // The owner's own combination, checked against the styling rules.
  const [own, setOwn] = useState<number[]>([]);
  const [evaln, setEvaln] = useState<Evaluation | null>(null);
  const [evalError, setEvalError] = useState<string | null>(null);
  useEffect(() => {
    setOwn([]);
    setEvaln(null);
  }, [hero]);
  useEffect(() => {
    if (hero === null || own.length === 0) return setEvaln(null);
    let live = true;
    setEvalError(null);
    api
      .evaluateOutfit([hero, ...own])
      .then((e) => live && setEvaln(e))
      .catch((e: unknown) => live && setEvalError(e instanceof Error ? e.message : String(e)));
    return () => {
      live = false;
    };
  }, [hero, own]);

  const [title, setTitle] = useState("");
  const [saving, setSaving] = useState<string | null>(null);
  const [saved, setSaved] = useState<Storyboard | null>(null);
  const [saveError, setSaveError] = useState<string | null>(null);

  const save = async () => {
    if (!chosen || hero === null) return;
    setSaving("Saving the outfit…");
    setSaveError(null);
    setSaved(null);
    try {
      let board = await api.createStoryboard(title.trim() || defaultTitle);
      board =
        chosen.recommendation !== null
          ? await api.addScene(board.id, "outfit", null, null, null, chosen.recommendation)
          : await api.addScene(board.id, "outfit", null, chosen.ids);
      const [scene] = board.scenes;
      if (scene) await api.updateScene(scene.id, { text: OUTFIT_TEXT });
      board = await api.getStoryboard(board.id);
      setSaved(board);
      const blocked = board.scenes.filter((s) => !checkScene(s).ok);
      if (blocked.length) {
        setSaveError(
          `Saved, but ${blocked.length === 1 ? "a scene" : "some scenes"} can't be exported yet: ` +
            blocked.flatMap((s) => s.issues.map((i) => i.message)).join("; "),
        );
        return;
      }
      setSaving("Rendering the images…");
      const format = board.format as Format;
      const opts = {
        format,
        ground: board.ground as Ground,
        zone: zoneFor(format, board.safe_zones as Partial<Record<Format, SafeZone>>),
        date: today(),
      };
      const blob = await buildBundle(board, opts, new Date().toISOString());
      download(blob, bundleName(board, format, opts.date));
    } catch (e) {
      setSaveError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(null);
    }
  };

  const heroPiece = hero !== null ? byId(hero) : undefined;
  const defaultTitle = `Experiment 001 · Styled around ${heroPiece ? pieceName(heroPiece) : "a piece"}`;
  const loading = disc.state === "loading" || outs.state === "loading";
  return (
    <div className="pb-16">
      <StepHeader
        n={4}
        title="Style"
        lead="Pick a finding, choose the piece to build around, and the lab suggests outfits from your own wardrobe. Save one and download its images."
      />
      {loading && <p className="label mt-10 text-taupe">Loading your wardrobe…</p>}
      {(disc.state === "error" || outs.state === "error") && (
        <p role="alert" className="mt-10 font-mono text-label text-oxblood">
          Could not load:{" "}
          {disc.state === "error" ? disc.error : outs.state === "error" ? outs.error : ""}
        </p>
      )}
      {d && shown.length === 0 && (
        <p className="mt-10 font-serif text-body text-espresso">
          There are no findings to style around yet.{" "}
          <Link to="/discover" className="text-oxblood underline">
            See Discover
          </Link>{" "}
          for what is missing.
        </p>
      )}

      {d && o && shown.length > 0 && (
        <div className="mt-10">
          <Section n={1} title="Choose a finding">
            <div
              className="grid gap-3 md:grid-cols-2 xl:grid-cols-3"
              role="radiogroup"
              aria-label="Finding"
            >
              {shown.map((k) => {
                const on = k === findingKey;
                return (
                  <button
                    key={k}
                    type="button"
                    role="radio"
                    aria-checked={on}
                    onClick={() => setParams({ finding: k }, { replace: true })}
                    className={`flex flex-col gap-2 border p-4 text-left transition-colors ${
                      on ? "border-black bg-ivory-deep" : "border-bone hover:border-oxblood"
                    }`}
                  >
                    <span className="label text-oxblood">{FINDING_TITLE[k]}</span>
                    <span className="font-serif text-body text-black">{headline(d, k)}</span>
                  </button>
                );
              })}
            </div>
          </Section>

          <Section n={2} title="Choose the piece to build around">
            {candidates.length === 0 ? (
              <p className="font-serif text-body text-espresso">
                No print piece can be styled yet: outfits need pieces with a type and measured
                colours.
              </p>
            ) : (
              <div
                className="flex flex-wrap gap-4"
                role="radiogroup"
                aria-label="Piece to build around"
              >
                {candidates.map((id) => {
                  const p = byId(id);
                  const on = id === hero;
                  return (
                    <button
                      key={id}
                      type="button"
                      role="radio"
                      aria-checked={on}
                      onClick={() => setHero(id)}
                      className={`flex w-32 flex-col gap-2 border p-2 text-left transition-colors ${
                        on ? "border-black bg-ivory-deep" : "border-bone hover:border-oxblood"
                      }`}
                    >
                      <PieceImg p={p} className="aspect-square w-full" />
                      <span className="label text-espresso">{p ? pieceName(p) : `No. ${id}`}</span>
                    </button>
                  );
                })}
              </div>
            )}
          </Section>

          {hero !== null && (
            <Section n={3} title="Choose an outfit">
              <div className="flex items-center gap-3">
                <StatementMarker kind="opinion" />
                <span className="font-serif text-caption text-taupe">
                  Suggestions follow your styling rules; they are taste, not measurement.
                </span>
              </div>
              {suggestions.length === 0 && (
                <p className="font-serif text-body text-espresso" data-testid="no-suggestions">
                  The rules suggest no outfit with this piece yet. Put one together below.
                </p>
              )}
              <ul className="grid gap-4 md:grid-cols-2">
                {suggestions.map((x) => {
                  const on = chosen?.recommendation === x.id;
                  return (
                    <li key={x.id ?? x.rank} data-testid={`suggestion-${x.rank}`}>
                      <button
                        type="button"
                        aria-pressed={on}
                        onClick={() => setChosen({ ids: x.item_ids, recommendation: x.id })}
                        className={`flex w-full flex-col gap-3 border p-4 text-left transition-colors ${
                          on ? "border-black bg-ivory-deep" : "border-bone hover:border-oxblood"
                        }`}
                      >
                        <div className="flex gap-2">
                          {x.item_ids.map((id) => (
                            <PieceImg key={id} p={byId(id)} className="h-24 w-24" />
                          ))}
                        </div>
                        <span className="font-serif text-body text-black">
                          {x.item_ids
                            .map((id) => (byId(id) ? pieceName(byId(id)!) : `No. ${id}`))
                            .join(" + ")}
                        </span>
                        {reasons(x).length > 0 && (
                          <ul className="list-inside list-disc font-serif text-caption text-espresso">
                            {reasons(x).map((r) => (
                              <li key={r}>{r}</li>
                            ))}
                          </ul>
                        )}
                        <span className="label text-taupe">
                          {on ? "Chosen" : "Choose this outfit"}
                        </span>
                      </button>
                    </li>
                  );
                })}
              </ul>
              {suggestions.length > 0 && (
                <details data-testid="style-technical">
                  <summary className="label cursor-pointer text-taupe hover:text-oxblood">
                    Technical details
                  </summary>
                  <ol className="mt-3 flex max-w-measure flex-col gap-4 font-mono text-caption text-espresso">
                    {suggestions.map((x) => (
                      <li key={x.id ?? x.rank}>
                        <p className="label text-black">
                          {x.item_ids
                            .map((id) => (byId(id) ? pieceName(byId(id)!) : `No. ${id}`))
                            .join(" + ")}
                        </p>
                        <TechnicalTrace trace={x.trace} />
                      </li>
                    ))}
                  </ol>
                </details>
              )}

              <details className="border-t border-bone pt-4" open={suggestions.length === 0}>
                <summary className="label cursor-pointer text-oxblood">
                  Or put one together yourself
                </summary>
                <div className="mt-4 flex flex-wrap gap-3">
                  {pool
                    .filter((p) => p.id !== hero)
                    .map((p) => {
                      const on = own.includes(p.id);
                      return (
                        <button
                          key={p.id}
                          type="button"
                          aria-pressed={on}
                          disabled={!on && own.length >= 3}
                          onClick={() =>
                            setOwn((cur) => (on ? cur.filter((i) => i !== p.id) : [...cur, p.id]))
                          }
                          className={`flex w-24 flex-col gap-1 border p-1 text-left transition-colors disabled:opacity-40 ${
                            on ? "border-black bg-ivory-deep" : "border-bone hover:border-oxblood"
                          }`}
                        >
                          <PieceImg p={p} className="aspect-square w-full" />
                          <span className="label text-espresso">{pieceName(p)}</span>
                        </button>
                      );
                    })}
                </div>
                {evalError && (
                  <p role="alert" className="mt-3 font-mono text-label text-oxblood">
                    {evalError}
                  </p>
                )}
                {evaln && (
                  <div className="mt-4 flex flex-col gap-2" data-testid="own-outfit">
                    <p className="font-serif text-body text-black">
                      {evaln.valid
                        ? "This combination follows your styling rules."
                        : `This combination breaks ${breaks(evaln.trace).length === 1 ? "a rule" : "some rules"}: ${breaks(evaln.trace).join(" ")}`}
                    </p>
                    {reasons(evaln).length > 0 && (
                      <ul className="list-inside list-disc font-serif text-caption text-espresso">
                        {reasons(evaln).map((r) => (
                          <li key={r}>{r}</li>
                        ))}
                      </ul>
                    )}
                    <details>
                      <summary className="label cursor-pointer text-taupe hover:text-oxblood">
                        Technical details
                      </summary>
                      <div className="mt-2 max-w-measure font-mono text-caption text-espresso">
                        <TechnicalTrace trace={evaln.trace} />
                      </div>
                    </details>
                    <button
                      type="button"
                      onClick={() => setChosen({ ids: evaln.item_ids, recommendation: null })}
                      className="label self-start border border-black px-4 py-2 text-black hover:bg-black hover:text-ivory"
                    >
                      {chosen && chosen.recommendation === null ? "Chosen" : "Use my combination"}
                    </button>
                  </div>
                )}
              </details>
            </Section>
          )}

          {chosen && (
            <Section n={4} title="Save and export">
              <p className="max-w-measure font-serif text-body text-espresso">
                {WEB
                  ? "Downloads a folder of portrait images (with and without background), captions and a list of every value’s source."
                  : "Saves the outfit as a storyboard, then downloads a folder of portrait images (with and without background), captions and a list of every value’s source."}{" "}
                Each Discover finding has its own download on the Discover page.
              </p>
              <label className="flex max-w-md flex-col gap-1">
                <span className="label text-taupe">Title</span>
                <input
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                  placeholder={defaultTitle}
                  className="border-b border-espresso bg-transparent py-1.5 font-serif text-body text-black outline-none focus:border-oxblood"
                />
              </label>
              <div className="flex flex-wrap items-center gap-5">
                <button
                  type="button"
                  disabled={saving !== null}
                  onClick={() => void save()}
                  className="label bg-black px-5 py-3 text-ivory transition-colors hover:bg-oxblood disabled:bg-taupe"
                >
                  {saving ?? "Save outfit and download images"}
                </button>
                {saved && !WEB && (
                  <Link to={`/studio?board=${saved.id}`} className="label text-oxblood underline">
                    Open in the Studio to fine-tune
                  </Link>
                )}
              </div>
              {saveError && (
                <p role="alert" className="font-mono text-label text-oxblood">
                  {saveError}
                </p>
              )}
              {saved && !saveError && saving === null && (
                <p role="status" className="font-serif text-body text-espresso">
                  Saved as “{saved.title}”. The download has started.
                </p>
              )}
              {saved && (
                <div className="flex flex-wrap gap-4" data-testid="export-preview">
                  {saved.scenes.map((s) => (
                    <div
                      key={s.id}
                      className="w-40 border border-black [&>svg]:h-full [&>svg]:w-full"
                      style={{
                        aspectRatio: `${FORMATS["9:16"].width} / ${FORMATS["9:16"].height}`,
                      }}
                    >
                      {
                        renderScene({
                          scene: s,
                          format: saved.format as Format,
                          ground: saved.ground as Ground,
                          zone: zoneFor(
                            saved.format as Format,
                            saved.safe_zones as Partial<Record<Format, SafeZone>>,
                          ),
                          date: today(),
                        }).node
                      }
                    </div>
                  ))}
                </div>
              )}
            </Section>
          )}
        </div>
      )}
    </div>
  );
}
