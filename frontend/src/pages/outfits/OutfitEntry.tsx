import { Link } from "react-router-dom";
import type { Outfit, OutfitPiece, TraceRule } from "../../api/client";
import { Button, StatementMarker } from "../../design";

export const no = (id: number) => `No. ${String(id).padStart(3, "0")}`;

const OUTCOME: Record<TraceRule["outcome"], string> = {
  passed: "passed",
  failed: "failed",
  excused: "excused",
  rejected: "rejected",
  "does not apply": "does not apply",
  unknown: "unknown",
};

const fmt = (v: number | null | undefined, unit: string) => {
  if (v === null || v === undefined) return "not measured";
  const u = v === 1 && unit === "pieces" ? "piece" : v === 1 && unit === "pairs" ? "pair" : unit;
  return `${Number.isInteger(v) ? v : v.toFixed(unit === "ΔE00" ? 1 : 2)}${u ? ` ${u}` : ""}`;
};

/** The opinion in words: the descriptions of the preferences an outfit passed. */
export function reasons(outfit: Pick<Outfit, "passed" | "trace">): string {
  const by = new Map(outfit.trace.map((t) => [t.rule, t.description]));
  const text = outfit.passed.map((p) => by.get(p) ?? p).join(" ");
  return text || "It breaks no constraint, but meets none of the preferences.";
}

function Piece({ piece }: { piece: OutfitPiece }) {
  return (
    <figure className="flex w-32 flex-col gap-1.5">
      <div className="flex aspect-[4/5] items-center justify-center bg-ivory-deep">
        {piece.cutout ? (
          <img
            src={piece.cutout}
            alt={piece.name ?? no(piece.catalogue_number)}
            className="max-h-full max-w-full object-contain"
          />
        ) : (
          <span className="label text-taupe">No cutout</span>
        )}
      </div>
      <div className="flex h-2" aria-hidden="true">
        {piece.hexes.map((h, i) => (
          <span key={i} className="flex-1" style={{ background: h }} />
        ))}
      </div>
      <figcaption className="flex flex-col">
        <Link to={`/specimens/${piece.id}`} className="font-mono text-label text-oxblood">
          {no(piece.catalogue_number)}
        </Link>
        <span className="text-caption leading-snug text-espresso">
          {piece.name ?? [piece.category, piece.type].filter(Boolean).join(", ")}
        </span>
      </figcaption>
    </figure>
  );
}

/** Every rule the outfit met or broke, with the values it used and their kind. */
export function Trace({ trace }: { trace: TraceRule[] }) {
  return (
    <table className="w-full border-y border-black text-left">
      <caption className="sr-only">Rules applied to this outfit</caption>
      <thead>
        <tr className="border-b border-bone">
          {["Rule", "Outcome", "Score", "Values used"].map((h) => (
            <th key={h} scope="col" className="label py-2 pr-4 font-normal text-taupe">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {trace.map((t) => (
          <tr
            key={t.rule}
            className="border-b border-bone align-top last:border-0"
            data-testid={`trace-${t.rule}`}
          >
            <th scope="row" className="py-2 pr-4 font-normal">
              <span className="block font-mono text-label text-black">{t.rule}</span>
              <span className="block text-caption italic text-espresso">{t.description}</span>
              <span className="label text-taupe">
                {t.kind}
                {t.weight !== null ? ` · weight ${t.weight}` : ""}
              </span>
            </th>
            <td
              className={`py-2 pr-4 font-mono text-label ${
                t.outcome === "passed" || t.outcome === "excused" ? "text-black" : "text-taupe"
              }`}
            >
              {OUTCOME[t.outcome]}
              {t.excused_by ? ` by ${t.excused_by}` : ""}
            </td>
            <td className="py-2 pr-4 text-right font-mono text-label text-black">
              {t.kind === "preference" ? `+${t.contribution.toFixed(2)}` : "—"}
            </td>
            <td className="py-2">
              {t.checks.map((c, i) => (
                <div key={i} className="mb-1.5 flex flex-col gap-0.5">
                  <span className="text-caption text-espresso">
                    {c.summary} · <span className="font-mono">{c.status}</span>
                  </span>
                  {c.values.map((v, j) => (
                    <span
                      key={j}
                      className={`font-mono text-label ${v.meets === false ? "text-taupe" : "text-black"}`}
                    >
                      <span
                        title={v.kind}
                        aria-label={v.kind}
                        className={v.kind === "measured" ? "text-black" : "text-espresso"}
                      >
                        {v.kind === "measured" ? "■" : "□"}
                      </span>{" "}
                      {v.label}: {fmt(v.value, v.unit)}
                      {v.operands ? ` (${v.operands.map((o) => fmt(o, "")).join(" vs ")})` : ""}
                      {v.meets === true ? " ✓" : v.meets === false ? " ✗" : ""}
                    </span>
                  ))}
                </div>
              ))}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export function OutfitEntry({
  outfit,
  pieces,
  onFeedback,
}: {
  outfit: Outfit;
  pieces: Map<number, OutfitPiece>;
  onFeedback?: (verdict: "worn" | "rejected" | "cleared") => void;
}) {
  const fb = outfit.feedback;
  return (
    <li
      className="grid gap-x-8 gap-y-4 border-t border-bone py-6 md:grid-cols-[10rem_1fr]"
      data-testid={`outfit-${outfit.rank}`}
    >
      <div className="flex flex-col gap-2">
        <StatementMarker kind="opinion" />
        <p className="font-mono text-label text-taupe">
          Outfit {String(outfit.rank).padStart(2, "0")}
        </p>
        <p className="font-mono text-h3 leading-none text-black" data-testid="outfit-score">
          {outfit.score.toFixed(2)}
        </p>
        <p className="label text-taupe">score · share of preference weight</p>
      </div>
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap gap-5">
          {outfit.item_ids.map((id) => {
            const p = pieces.get(id);
            return p ? <Piece key={id} piece={p} /> : null;
          })}
        </div>
        <p
          className="max-w-measure border-l-2 border-oxblood pl-4 font-serif text-lead italic leading-snug text-black"
          data-testid="outfit-reasons"
        >
          {reasons(outfit)}
        </p>
        <details className="group">
          <summary className="label cursor-pointer text-oxblood">
            Why: {outfit.trace.length} rules
          </summary>
          <div className="mt-3 overflow-x-auto">
            <Trace trace={outfit.trace} />
          </div>
        </details>
        {onFeedback && (
          <div className="flex flex-wrap items-baseline gap-5" data-testid="feedback">
            {fb ? (
              <>
                <StatementMarker kind="recorded" />
                <span className="text-caption text-espresso">
                  You marked this {fb.verdict} on{" "}
                  {new Date(fb.created_at).toLocaleDateString("en-GB")}.
                </span>
                <Button variant="text" onClick={() => onFeedback("cleared")}>
                  Clear
                </Button>
              </>
            ) : (
              <>
                <Button variant="text" onClick={() => onFeedback("worn")}>
                  Worn
                </Button>
                <Button variant="text" onClick={() => onFeedback("rejected")}>
                  Rejected
                </Button>
                <span className="text-caption text-taupe">
                  Recorded for you; it never changes a score.
                </span>
              </>
            )}
          </div>
        )}
      </div>
    </li>
  );
}
