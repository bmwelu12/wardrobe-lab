import { Link } from "react-router-dom";
import { api, type Discover, type GuidePiece, type Highlight } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { StatementMarker } from "../../design";
import { HIGHLIGHT_TITLE, highlightCopy, nameOf } from "./copy";
import { NextStep, StepHeader } from "./steps";

function Cutout({ piece, className = "" }: { piece: GuidePiece | undefined; className?: string }) {
  if (!piece?.cutout) return <div className={`bg-ivory-deep ${className}`} />;
  return (
    <img
      src={piece.cutout}
      alt={`Cut-out of ${nameOf([piece], piece.id)}`}
      className={`bg-ivory-deep object-contain ${className}`}
    />
  );
}

function FamilyBars({ h }: { h: Highlight }) {
  const max = Math.max(...h.families.map((f) => f.count), 1);
  return (
    <ul className="flex flex-col gap-3" aria-label="Pieces by print family">
      {h.families.map((f, i) => (
        <li key={f.family} className="grid grid-cols-[7rem_1fr_3rem] items-center gap-3">
          <span className="font-serif text-body capitalize text-black">{f.family}</span>
          <span className="h-6 bg-ivory-deep">
            <span
              className={`block h-full ${i === 0 ? "bg-oxblood" : "bg-espresso"}`}
              style={{ width: `${(f.count / max) * 100}%` }}
            />
          </span>
          <span className="text-right font-mono text-caption text-espresso">{f.count}</span>
        </li>
      ))}
    </ul>
  );
}

function PaletteBand({ h }: { h: Highlight }) {
  return (
    <figure className="flex flex-col gap-3">
      <div className="flex h-40 w-full border border-black md:h-56" aria-hidden="true">
        {h.colours.map((c) => (
          <span key={c.hex} style={{ background: c.hex, flexGrow: c.share }} />
        ))}
      </div>
      <figcaption>
        <ul className="flex flex-wrap gap-x-6 gap-y-2">
          {h.colours.map((c) => (
            <li
              key={c.hex}
              className="flex items-center gap-2 font-mono text-caption text-espresso"
            >
              <span
                className="inline-block h-3 w-3 border border-black"
                style={{ background: c.hex }}
              />
              <span className="capitalize text-black">{c.name}</span> {Math.round(c.share * 100)}%
            </li>
          ))}
        </ul>
      </figcaption>
    </figure>
  );
}

function Visual({ h, d }: { h: Highlight; d: Discover }) {
  const piece = (id: number | undefined) => d.pieces.find((p) => p.id === id);
  switch (h.key) {
    case "common_print":
      return (
        <div className="flex flex-col gap-6">
          <FamilyBars h={h} />
          <div className="flex flex-wrap gap-3">
            {h.items.slice(0, 6).map((id) => (
              <Cutout key={id} piece={piece(id)} className="h-24 w-24" />
            ))}
          </div>
        </div>
      );
    case "palette":
      return <PaletteBand h={h} />;
    case "similar_pair":
      return (
        <div className="grid grid-cols-[1fr_auto_1fr] items-center gap-4">
          <Cutout piece={piece(h.items[0])} className="aspect-square w-full" />
          <span className="font-display text-h2 text-oxblood">{h.value?.toFixed(2)}</span>
          <Cutout piece={piece(h.items[1])} className="aspect-square w-full" />
        </div>
      );
    case "distinctive":
      return (
        <div className="grid grid-cols-[2fr_1fr] items-end gap-4">
          <Cutout piece={piece(h.items[0])} className="aspect-square w-full" />
          <div className="flex flex-col gap-2">
            <Cutout piece={piece(h.items[1])} className="aspect-square w-full opacity-70" />
            <span className="label text-taupe">Its nearest relative</span>
          </div>
        </div>
      );
    case "recurring_colour": {
      const top = h.colours[0];
      return (
        <div className="flex flex-col gap-4">
          {top && (
            <div
              className="h-24 w-full border border-black"
              style={{ background: top.hex }}
              aria-hidden="true"
            />
          )}
          <div className="flex flex-wrap gap-3">
            {(top?.items ?? []).slice(0, 6).map((id) => (
              <Cutout key={id} piece={piece(id)} className="h-24 w-24" />
            ))}
          </div>
        </div>
      );
    }
  }
}

export function HighlightCard({ h, d, index }: { h: Highlight; d: Discover; index: number }) {
  const copy = highlightCopy(h, d.pieces);
  if (!copy) return null;
  return (
    <article
      data-testid={`highlight-${h.key}`}
      className="grid gap-8 border-t border-black py-10 md:grid-cols-2 md:gap-16"
    >
      <div className="flex flex-col gap-4">
        <div className="flex items-baseline gap-4">
          <span className="label text-taupe">No. {String(index + 1).padStart(2, "0")}</span>
          <StatementMarker kind={h.kind} />
        </div>
        <p className="label text-oxblood">{HIGHLIGHT_TITLE[h.key]}</p>
        <h2 className="font-display text-h3 leading-tight text-black md:text-h2">
          {copy.headline}
        </h2>
        <p className="max-w-measure font-serif text-body text-espresso">{copy.body}</p>
        <Link
          to={`/style?finding=${h.key}`}
          className="label mt-2 self-start border border-black px-4 py-2 text-black transition-colors hover:bg-black hover:text-ivory"
        >
          Style around this →
        </Link>
      </div>
      <Visual h={h} d={d} />
    </article>
  );
}

export function DiscoverStep() {
  const [res] = useAsync((s) => api.discover(s), "guide-discover");
  const d = res.state === "ready" ? res.data : null;
  const shown = d ? d.highlights.filter((h) => highlightCopy(h, d.pieces)) : [];
  const hidden = d ? d.highlights.filter((h) => !highlightCopy(h, d.pieces)) : [];
  const sections = d ? d.pieces.filter((p) => p.section && p.measured) : [];

  return (
    <div className="pb-16">
      <StepHeader
        n={3}
        title="Discover"
        lead="What the measurements say about your animal-print habit. Every number here was measured from your photographs or recorded by you."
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
            The findings need at least {d.min_n} measured print pieces; {d.measured} so far.{" "}
            <Link to="/analyse" className="text-oxblood underline">
              Go back to Analyse
            </Link>
            .
          </p>
        </div>
      )}
      {d && shown.length > 0 && (
        <p className="label mt-6 text-espresso">
          Based on {d.measured} measured print piece{d.measured === 1 ? "" : "s"}
          {d.waiting.length > 0 && ` · ${d.waiting.length} not measured yet`}
          {d.needs_details.length > 0 && ` · ${d.needs_details.length} without a type or print`}
          {sections.length > 0 && ` · ${sections.length} measured from a section of the print`}
        </p>
      )}
      <div className="mt-6">
        {d && shown.map((h, i) => <HighlightCard key={h.key} h={h} d={d} index={i} />)}
      </div>

      {d && (
        <details className="mt-12 border-t border-bone pt-6" data-testid="technical-details">
          <summary className="label cursor-pointer text-taupe hover:text-oxblood">
            Technical details
          </summary>
          <div className="mt-4 flex max-w-measure flex-col gap-3 font-mono text-caption text-espresso">
            <p>
              Experiment 001 v{d.experiment_version} · snapshot {d.snapshot_id} · {d.pieces_total}{" "}
              pieces catalogued, {d.print_pieces} print, {d.partner_pieces} partner, {d.measured}{" "}
              measured.
            </p>
            <p>
              Similarity S = 1 − (0.6 × palette distance ÷ its largest in the collection + 0.4 ×
              texture distance ÷ its largest), where palette distance is the Earth Mover’s Distance
              in ΔE00. Distinctiveness = 1 − S to the nearest piece. Recurring colour: ground
              colours (each piece’s largest colour) linked within 5 ΔE00.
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
                  {hidden.map((h) => (
                    <li key={h.key}>
                      {HIGHLIGHT_TITLE[h.key]}: {h.reason ?? "not available"}
                    </li>
                  ))}
                </ul>
              </div>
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
              <Link to="/findings" className="text-oxblood underline">
                All ten findings, with formulas
              </Link>
              <Link to="/similarity" className="text-oxblood underline">
                Similarity matrix
              </Link>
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
