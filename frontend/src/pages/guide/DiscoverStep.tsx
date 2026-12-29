import { useState } from "react";
import { WEB } from "../../web/mode";
import { Link } from "react-router-dom";
import {
  api,
  type ColourRole,
  type Discover,
  type FamilyRow,
  type GuidePiece,
  type Swatch,
} from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { StatementMarker } from "../../design";
import {
  COLOUR_NOTE,
  FAMILY_LABEL,
  FINDING_SCOPE,
  FINDING_TITLE,
  headline,
  nameOf,
  pct,
  ROLE_RULE,
  type FindingKey,
} from "./copy";
import { exportSection, fileName, type SectionImage, type Tile } from "./exportSection";
import { NextStep, StepHeader } from "./steps";

const KEYS: FindingKey[] = ["palette", "roles", "prints", "shorts"];

function Thumbs({ ids, d, max = 5 }: { ids: number[]; d: Discover; max?: number }) {
  const shown = ids.slice(0, max);
  return (
    <div className="flex flex-wrap items-center gap-1.5" aria-label="Photographs it comes from">
      {shown.map((id) => {
        const p = d.pieces.find((x) => x.id === id);
        return p?.cutout ? (
          <img
            key={id}
            src={p.cutout}
            alt={nameOf(d.pieces, id)}
            title={nameOf(d.pieces, id)}
            className="h-10 w-10 bg-ivory-deep object-contain"
          />
        ) : (
          <span key={id} className="label text-taupe">
            {nameOf(d.pieces, id)}
          </span>
        );
      })}
      {ids.length > max && <span className="label text-taupe">+{ids.length - max}</span>}
    </div>
  );
}

function ColourTile({ c, d }: { c: Swatch; d: Discover }) {
  return (
    <li className="flex flex-col gap-2" data-testid="colour-tile">
      <span
        className="aspect-square w-full border border-black"
        style={{ background: c.hex }}
        title={c.hex}
        aria-hidden="true"
      />
      <span className="font-display text-h3 leading-none text-black">{pct(c.share)}</span>
      <span className="font-serif text-body text-espresso">{c.name}</span>
      <Thumbs ids={c.items} d={d} />
    </li>
  );
}

function ColourGrid({ colours, d, label }: { colours: Swatch[]; d: Discover; label: string }) {
  return (
    <ul className="grid grid-cols-3 gap-5 sm:grid-cols-4 lg:grid-cols-6" aria-label={label}>
      {colours.map((c) => (
        <ColourTile key={c.hex} c={c} d={d} />
      ))}
    </ul>
  );
}

function Band({ colours }: { colours: Swatch[] }) {
  return (
    <div className="flex h-24 w-full border border-black md:h-32" aria-hidden="true">
      {colours.map((c) => (
        <span key={c.hex} style={{ background: c.hex, flexGrow: c.share }} />
      ))}
    </div>
  );
}

function PrintCrop({ p }: { p: GuidePiece | undefined }) {
  if (!p?.swatch) return null;
  return (
    <img
      src={p.swatch}
      alt={`The print of ${nameOf([p], p.id)}`}
      title={nameOf([p], p.id)}
      className="h-20 w-20 object-cover md:h-24 md:w-24"
    />
  );
}

function FamilyRows({
  rows,
  total,
  d,
  unit,
}: {
  rows: FamilyRow[];
  total: number;
  d: Discover;
  unit: string;
}) {
  return (
    <ul className="flex flex-col gap-8" aria-label="Pieces by print family">
      {rows.map((r) => (
        <li key={r.family} className="grid gap-4 md:grid-cols-[14rem_1fr]" data-testid="family-row">
          <div className="flex flex-col gap-1">
            <span className="font-display text-h2 leading-none text-black">{pct(r.share)}</span>
            <span className="font-serif text-body text-black">{FAMILY_LABEL(r.family)}</span>
            <span className="label text-taupe">
              {r.count} of {total} {unit}
            </span>
          </div>
          <div className="flex flex-wrap gap-2">
            {r.items.map((id) => (
              <PrintCrop key={id} p={d.pieces.find((p) => p.id === id)} />
            ))}
          </div>
        </li>
      ))}
    </ul>
  );
}

/** The owner's corrections: each measured piece with its colours, base or accent. */
function Corrections({ d, onChanged }: { d: Discover; onChanged: () => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = async (itemId: number, hex: string, role: ColourRole | null) => {
    setBusy(true);
    setError(null);
    try {
      await api.setColourRole(itemId, hex, role);
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <details className="border-t border-bone pt-4" data-testid="role-corrections">
      <summary className="label cursor-pointer text-oxblood">Correct a classification</summary>
      <p className="mt-3 max-w-measure font-serif text-caption text-espresso">
        Click a colour to switch it between base and accent. Your choice is kept until you undo it.
      </p>
      {error && (
        <p role="alert" className="mt-2 font-mono text-label text-oxblood">
          Not saved: {error}
        </p>
      )}
      <ul className="mt-4 flex flex-col gap-4">
        {d.roles.pieces.map((pc) => {
          const p = d.pieces.find((x) => x.id === pc.item_id);
          return (
            <li
              key={pc.item_id}
              className="flex flex-wrap items-center gap-3"
              data-testid={`roles-${pc.item_id}`}
            >
              {p?.cutout && (
                <img src={p.cutout} alt="" className="h-12 w-12 bg-ivory-deep object-contain" />
              )}
              <span className="label w-40 text-espresso">{nameOf(d.pieces, pc.item_id)}</span>
              {pc.colours.map((c) => {
                const next: ColourRole = c.role === "base" ? "accent" : "base";
                return (
                  <span key={c.hex} className="flex items-center gap-1">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void set(pc.item_id, c.hex, next)}
                      aria-label={`${c.name}, ${pct(c.share)} of the piece, ${c.role}${c.corrected ? " (your choice)" : ""}: make it ${next}`}
                      className={`flex items-center gap-2 border px-2 py-1 ${c.role === "base" ? "border-black" : "border-bone"}`}
                    >
                      <span
                        className="h-5 w-5 border border-black"
                        style={{ background: c.hex }}
                        title={c.hex}
                      />
                      <span className="font-mono text-label text-espresso">
                        {c.name} · {pct(c.share)} · {c.role === "base" ? "Base" : "Accent"}
                        {c.corrected ? " *" : ""}
                      </span>
                    </button>
                    {c.corrected && (
                      <button
                        type="button"
                        disabled={busy}
                        onClick={() => void set(pc.item_id, c.hex, null)}
                        className="label text-taupe underline hover:text-oxblood"
                      >
                        Undo
                      </button>
                    )}
                  </span>
                );
              })}
            </li>
          );
        })}
      </ul>
      <p className="mt-3 font-mono text-label text-taupe">* your choice</p>
    </details>
  );
}

const colourTiles = (cs: Swatch[]): Tile[] =>
  cs.map((c) => ({ hex: c.hex, big: pct(c.share), small: c.name }));

export function imageOf(d: Discover, key: FindingKey): SectionImage {
  const base = {
    title: FINDING_TITLE[key],
    scope: FINDING_SCOPE[key],
    lead: headline(d, key) ?? undefined,
  };
  const crop = (ids: number[]) =>
    ids.map((id) => d.pieces.find((x) => x.id === id)?.swatch).find(Boolean) ?? undefined;
  const familyTiles = (rows: FamilyRow[], total: number): Tile[] =>
    rows.map((r) => {
      const image = crop(r.items);
      return {
        image,
        hex: image ? undefined : "#D8CCB8",
        big: pct(r.share),
        small: `${FAMILY_LABEL(r.family)} · ${r.count} of ${total}`,
      };
    });
  switch (key) {
    case "palette":
      return { ...base, groups: [{ tiles: colourTiles(d.palette.colours) }], note: COLOUR_NOTE };
    case "roles":
      return {
        ...base,
        groups: [
          {
            heading: `Base colours · ${pct(d.roles.base_share)}`,
            tiles: colourTiles(d.roles.base),
          },
          {
            heading: `Accent colours · ${pct(d.roles.accent_share)}`,
            tiles: colourTiles(d.roles.accent),
          },
        ],
        note: "A piece’s base colour is its single largest colour; every other colour in it is an accent.",
      };
    case "prints":
      return { ...base, groups: [{ tiles: familyTiles(d.prints.families, d.prints.n) }] };
    case "shorts":
      return {
        ...base,
        groups: [
          ...(d.shorts.colours.length
            ? [{ heading: "Their colours", tiles: colourTiles(d.shorts.colours) }]
            : []),
          { heading: "Their prints", tiles: familyTiles(d.shorts.families, d.shorts.n) },
        ],
      };
  }
}

function ExportButton({ d, k }: { d: Discover; k: FindingKey }) {
  const [state, setState] = useState<{ s: "idle" | "busy" | "done" | "error"; msg?: string }>({
    s: "idle",
  });
  return (
    <span className="flex items-center gap-3">
      <button
        type="button"
        disabled={state.s === "busy"}
        onClick={() => {
          setState({ s: "busy" });
          exportSection(imageOf(d, k), fileName(k))
            .then(() => setState({ s: "done" }))
            .catch((e: unknown) =>
              setState({ s: "error", msg: e instanceof Error ? e.message : String(e) }),
            );
        }}
        className="label border border-black px-3 py-2 text-black transition-colors hover:bg-black hover:text-ivory disabled:opacity-50"
      >
        {state.s === "busy" ? "Preparing…" : "Download image"}
      </button>
      {state.s === "done" && <span className="label text-taupe">Downloaded</span>}
      {state.s === "error" && (
        <span role="alert" className="font-mono text-label text-oxblood">
          {state.msg}
        </span>
      )}
    </span>
  );
}

function Finding({
  k,
  n,
  d,
  kind,
  children,
}: {
  k: FindingKey;
  n: number;
  d: Discover;
  kind: "measured" | "recorded";
  children: React.ReactNode;
}) {
  return (
    <section
      data-testid={`finding-${k}`}
      aria-labelledby={`finding-${k}-h`}
      className="flex flex-col gap-6 border-t border-black py-10"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <div className="flex flex-wrap items-baseline gap-4">
          <span className="label text-taupe">No. {String(n).padStart(2, "0")}</span>
          <StatementMarker kind={kind} />
          <span className="label text-taupe">{FINDING_SCOPE[k]}</span>
        </div>
        <ExportButton d={d} k={k} />
      </div>
      <h2 id={`finding-${k}-h`} className="font-display text-h2 uppercase tracking-wide text-black">
        {FINDING_TITLE[k]}
      </h2>
      <p className="max-w-measure font-serif text-lead text-espresso">{headline(d, k)}</p>
      {children}
    </section>
  );
}

function RolePalette({
  label,
  share,
  colours,
  d,
  testid,
}: {
  label: string;
  share: number;
  colours: Swatch[];
  d: Discover;
  testid: string;
}) {
  return (
    <div className="flex flex-col gap-4" data-testid={testid}>
      <h3 className="flex items-baseline justify-between border-b border-black pb-2">
        <span className="label text-black">{label}</span>
        <span className="font-display text-h3 text-black">{pct(share)}</span>
      </h3>
      <Band colours={colours} />
      <ColourGrid colours={colours} d={d} label={label} />
    </div>
  );
}

function Shorts({ d }: { d: Discover }) {
  return (
    <>
      <ul className="flex flex-wrap gap-8" aria-label="Your shorts">
        {d.shorts.pieces.map((sp) => {
          const p = d.pieces.find((x) => x.id === sp.item_id);
          const name = nameOf(d.pieces, sp.item_id);
          return (
            <li
              key={sp.item_id}
              className="flex w-48 flex-col gap-2"
              data-testid={`shorts-${sp.item_id}`}
            >
              {p?.swatch ? (
                <img
                  src={p.swatch}
                  alt={`The fabric of ${name}`}
                  className="aspect-square w-full object-cover"
                />
              ) : (
                p?.cutout && (
                  <img
                    src={p.cutout}
                    alt={name}
                    className="aspect-square w-full bg-ivory-deep object-contain"
                  />
                )
              )}
              <span className="label text-espresso">{name}</span>
              <span className="font-serif text-caption text-taupe">
                {FAMILY_LABEL(sp.print_family ?? "not recorded")}
              </span>
              {sp.colours.length > 0 ? (
                <ul className="flex flex-col gap-1">
                  {sp.colours.map((c) => (
                    <li
                      key={c.hex}
                      className="flex items-center gap-2 font-mono text-label text-espresso"
                    >
                      <span className="h-4 w-4 border border-black" style={{ background: c.hex }} />
                      {pct(c.share)} <span className="text-taupe">{c.name}</span>
                    </li>
                  ))}
                </ul>
              ) : (
                <span className="label text-taupe">Not measured yet</span>
              )}
            </li>
          );
        })}
      </ul>
      {d.shorts.colours.length > 0 && (
        <div className="flex flex-col gap-3">
          <h3 className="label text-black">Their colours together</h3>
          <Band colours={d.shorts.colours} />
          <ColourGrid colours={d.shorts.colours} d={d} label="Colours of your shorts" />
        </div>
      )}
      <div className="flex flex-col gap-3">
        <h3 className="label text-black">Their prints</h3>
        <FamilyRows rows={d.shorts.families} total={d.shorts.n} d={d} unit="shorts" />
      </div>
    </>
  );
}

export function DiscoverStep() {
  const [tick, setTick] = useState(0);
  const [res] = useAsync((s) => api.discover(s), `guide-discover-${tick}`);
  const d = res.state === "ready" ? res.data : null;
  const shown = d ? KEYS.filter((k) => d[k].available) : [];
  const hidden = d ? KEYS.filter((k) => !d[k].available) : [];
  const sections = d ? d.pieces.filter((p) => p.section && p.measured) : [];
  const number = (k: FindingKey) => shown.indexOf(k) + 1;

  return (
    <div className="pb-16">
      <StepHeader
        n={3}
        title="Discover"
        lead="What your wardrobe looks like, in colour swatches and percentages. Colours are measured inside each confirmed cut-out, so backgrounds, skin and hair are left out."
      />
      {res.state === "loading" && (
        <p className="label mt-10 text-taupe">Reading the measurements…</p>
      )}
      {res.state === "error" && (
        <p role="alert" className="mt-10 font-mono text-label text-oxblood">
          Could not read the findings: {res.error}
        </p>
      )}
      {d && shown.length === 0 && (
        <div className="mt-10 flex max-w-measure flex-col gap-3 border-l-2 border-oxblood pl-5">
          <p className="font-display text-h3 text-black">Not enough measured pieces yet.</p>
          <p className="font-serif text-body text-espresso">
            The findings need at least {d.min_n} measured pieces; {d.measured} so far.{" "}
            <Link to="/analyse" className="text-oxblood underline">
              Go back to Analyse
            </Link>
            .
          </p>
        </div>
      )}
      {d && shown.length > 0 && (
        <p className="label mt-6 text-espresso">
          Based on {d.measured} measured piece{d.measured === 1 ? "" : "s"}
          {d.waiting.length > 0 && ` · ${d.waiting.length} not measured yet`}
          {d.needs_details.length > 0 && ` · ${d.needs_details.length} without a type or print`}
          {sections.length > 0 && ` · ${sections.length} measured from a section of the print`}
        </p>
      )}

      <div className="mt-6">
        {d?.palette.available && (
          <Finding k="palette" n={number("palette")} d={d} kind="measured">
            <Band colours={d.palette.colours} />
            <ColourGrid colours={d.palette.colours} d={d} label="Colours" />
            <p className="max-w-measure font-serif text-caption text-taupe">{COLOUR_NOTE}</p>
          </Finding>
        )}

        {d?.roles.available && (
          <Finding k="roles" n={number("roles")} d={d} kind="measured">
            <p className="max-w-measure border-l-2 border-oxblood pl-4 font-serif text-body text-espresso">
              {ROLE_RULE}
            </p>
            <div className="grid gap-10 lg:grid-cols-2">
              <RolePalette
                label="Base colours"
                share={d.roles.base_share}
                colours={d.roles.base}
                d={d}
                testid="base-palette"
              />
              <RolePalette
                label="Accent colours"
                share={d.roles.accent_share}
                colours={d.roles.accent}
                d={d}
                testid="accent-palette"
              />
            </div>
            <Corrections d={d} onChanged={() => setTick((t) => t + 1)} />
          </Finding>
        )}

        {d?.prints.available && (
          <Finding k="prints" n={number("prints")} d={d} kind="recorded">
            <FamilyRows rows={d.prints.families} total={d.prints.n} d={d} unit="printed pieces" />
          </Finding>
        )}

        {d?.shorts.available && (
          <Finding k="shorts" n={number("shorts")} d={d} kind="recorded">
            <Shorts d={d} />
          </Finding>
        )}
      </div>

      {d && (
        <details className="mt-12 border-t border-bone pt-6" data-testid="technical-details">
          <summary className="label cursor-pointer text-taupe hover:text-oxblood">
            Technical details
          </summary>
          <div className="mt-4 flex max-w-measure flex-col gap-3 font-mono text-caption text-espresso">
            <p>
              {d.pieces_total} pieces catalogued, {d.measured} measured. Colour findings use only
              measured pieces; print and shorts findings use what you recorded for every piece.
            </p>
            <p>
              Colour palette: every measured piece’s colours (k-means clusters in CIELAB from inside
              its confirmed cut-out), grouped again with weighted k-means in CIELAB (seed{" "}
              {d.technical.seed}, k from 2 to {d.technical.k_max} chosen by silhouette score; k ={" "}
              {d.technical.k} here). Each colour weighs its share of its piece ÷ the number of
              pieces, so every piece counts equally however large it is in the photograph. A swatch
              is the heaviest colour of its group as it was extracted, not an average. Its name is
              the nearest of the CSS named colours (CIEDE2000), so it is approximate; hover over a
              swatch to see its HEX code.
            </p>
            <p>
              Base and accent: a piece’s largest colour is its base; every other colour is an
              accent; your corrections replace the rule for that colour. The same groups as the
              palette, split by role, so base and accent add up to 100%.
              {d.roles.corrections > 0 && ` ${d.roles.corrections} of your corrections apply.`}
              {d.roles.stale_corrections > 0 &&
                ` ${d.roles.stale_corrections} no longer match a measured colour (the piece was measured again) and are not used.`}
            </p>
            <p>
              Animal prints: each piece with a recorded print family counts once. A print swatch is
              the largest square that fits inside the confirmed cut-out, centred where the piece is
              widest. Shorts: pieces whose category contains the word “shorts”; their colours
              together are grouped as in the palette, over the shorts alone.
            </p>
            {d.basis_note && <p>{d.basis_note}</p>}
            {sections.length > 0 && (
              <p>
                Measured from a rectangle of the print you chose, not the whole piece:{" "}
                {sections.map((p) => nameOf(d.pieces, p.id)).join(", ")}. Their colour shares and
                print describe that section.
              </p>
            )}
            {hidden.length > 0 && (
              <div>
                <p>Not shown yet:</p>
                <ul className="list-inside list-disc">
                  {hidden.map((k) => (
                    <li key={k}>
                      {FINDING_TITLE[k]}: {d[k].reason ?? "not available"}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {d.shorts.available && d.shorts.colours_reason && (
              <p>Colours of your shorts together: {d.shorts.colours_reason}.</p>
            )}
            {d.waiting.length > 0 && (
              <div>
                <p>Not measured yet:</p>
                <ul className="list-inside list-disc">
                  {d.waiting.map((w) => (
                    <li key={w.item_id}>
                      {nameOf(d.pieces, w.item_id)}: {w.reason}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <p className="flex flex-wrap gap-4">
              {!WEB && (
                <Link to="/findings" className="text-oxblood underline">
                  Experiment 001 findings, with formulas
                </Link>
              )}
              <Link to="/methods" className="text-oxblood underline">
                Methods and versions
              </Link>
            </p>
          </div>
        </details>
      )}

      <NextStep n={3} ready={shown.length > 0} />
    </div>
  );
}
