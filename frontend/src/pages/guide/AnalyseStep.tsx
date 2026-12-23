import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { fresh, PieceActions } from "./PieceActions";
import { api, type Item } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { PrintSectionTool, type Rect } from "./PrintSectionTool";
import { NextStep, StepHeader } from "./steps";
import { analyseStage, busy, needsDetails, pieceName, STAGE_LABEL, type Stage } from "./stage";

const POLL_MS = 2500;

function Swatches({ item }: { item: Item }) {
  const pal = item.analysis.colour.palette ?? [];
  if (!pal.length) return null;
  return (
    <div className="flex h-3 w-full" aria-label="Measured palette">
      {pal.map((c, i) => (
        <span
          key={i}
          title={`${c.name} ${Math.round(c.share * 100)}%`}
          style={{ background: c.hex, flexGrow: c.share }}
        />
      ))}
    </div>
  );
}

export function AnalyseCard({ item, onChanged }: { item: Item; onChanged: () => void }) {
  const st = analyseStage(item);
  const [choosing, setChoosing] = useState(false);
  const [working, setWorking] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const name = pieceName({ catalogue_number: item.catalogue_number, name: item.record.name });
  const current = item.isolation.current;

  const act = async (fn: () => Promise<unknown>) => {
    setWorking(true);
    setError(null);
    try {
      await fn();
      setChoosing(false);
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setWorking(false);
    }
  };
  const confirmAuto = () => act(() => api.confirmMask(item.id, current!.version));
  const applySection = (r: Rect) =>
    act(async () => {
      const m = await api.saveMaskEdit(item.id, null, [{ op: "area", ...r }]);
      await api.confirmMask(item.id, m.version);
    });
  const remeasure = () => act(() => api.analysePending());

  const showTool = choosing || st === "select" || st === "problem";
  const why: Partial<Record<Stage, string>> = {
    select:
      "The lab couldn't separate this piece from its background on its own. Choose a section of the print instead; it takes a second.",
    problem: `A measurement didn't work on this selection${
      item.analysis.colour.failure_reason ? ` (${item.analysis.colour.failure_reason})` : ""
    }. Choose a clearer section of the print.`,
    check:
      "Does the cut-out on the right show only this piece, with no background, skin or other clothes?",
    remeasure: "The measuring method has improved since this piece was measured.",
    isolating: "Finding the piece in the photograph…",
    measuring: "Measuring colour, print and texture…",
  };

  return (
    <article
      data-testid={`analyse-${item.id}`}
      className="flex flex-col gap-5 border-t border-bone py-8"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-3">
        <h3 className="font-display text-h3 leading-tight text-black">{name}</h3>
        <p className={`label ${st === "done" ? "text-taupe" : "text-oxblood"}`} role="status">
          {STAGE_LABEL[st]}
        </p>
      </div>
      {why[st] && !choosing && (
        <p className="max-w-measure font-serif text-body text-espresso">{why[st]}</p>
      )}

      {showTool ? (
        <PrintSectionTool
          src={fresh(item.files.working, item)}
          width={item.provenance.working_width}
          height={item.provenance.working_height}
          busy={working}
          onConfirm={(r) => void applySection(r)}
          onCancel={choosing ? () => setChoosing(false) : undefined}
        />
      ) : (
        <div className="grid max-w-3xl grid-cols-2 gap-4">
          <figure className="flex flex-col gap-2">
            <img
              src={fresh(item.files.thumb, item)}
              alt={`Photograph of ${name}`}
              className="aspect-square w-full bg-ivory-deep object-contain"
            />
            <figcaption className="label text-taupe">Your photograph</figcaption>
          </figure>
          <figure className="flex flex-col gap-2">
            {current?.files ? (
              <img
                src={current.files.cutout_thumb}
                alt={`Cut-out of ${name}`}
                className="aspect-square w-full bg-ivory-deep object-contain"
              />
            ) : (
              <div className="aspect-square w-full bg-ivory-deep" />
            )}
            <figcaption className="label text-taupe">What will be measured</figcaption>
          </figure>
        </div>
      )}

      {st === "done" && !choosing && (
        <div className="max-w-3xl">
          <Swatches item={item} />
        </div>
      )}

      {!showTool && (
        <div className="flex flex-wrap items-center gap-5">
          {st === "check" && (
            <>
              <button
                type="button"
                disabled={working}
                onClick={() => void confirmAuto()}
                className="label bg-black px-5 py-3 text-ivory transition-colors hover:bg-oxblood disabled:bg-taupe"
              >
                {working ? "Measuring…" : "Yes, confirm and measure"}
              </button>
              <button
                type="button"
                onClick={() => setChoosing(true)}
                className="label text-oxblood underline"
              >
                No, choose a print section
              </button>
            </>
          )}
          {st === "remeasure" && (
            <button
              type="button"
              disabled={working}
              onClick={() => void remeasure()}
              className="label bg-black px-5 py-3 text-ivory transition-colors hover:bg-oxblood disabled:bg-taupe"
            >
              Measure again
            </button>
          )}
          {(st === "done" || st === "remeasure") && (
            <button
              type="button"
              onClick={() => setChoosing(true)}
              className="label text-oxblood underline"
            >
              Change the selection
            </button>
          )}
          <Link
            to={`/specimens/${item.id}`}
            className="label text-taupe underline hover:text-oxblood"
          >
            Fine-tune the outline (advanced)
          </Link>
        </div>
      )}
      {error && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {error}
        </p>
      )}
      <PieceActions item={item} onChanged={onChanged} />
    </article>
  );
}

export function AnalyseStep() {
  const [tick, setTick] = useState(0);
  const [items, reload] = useAsync((s) => api.listItems({}, s), `guide-analyse-${tick}`);
  const list = items.state === "ready" ? items.data : [];
  const ready = list.filter((i) => !needsDetails(i));
  const undescribed = list.length - ready.length;
  const anyBusy = ready.some(busy);

  useEffect(() => {
    if (!anyBusy) return;
    const t = setTimeout(() => setTick((n) => n + 1), POLL_MS);
    return () => clearTimeout(t);
  }, [anyBusy, tick]);

  const order: Stage[] = ["select", "problem", "check", "remeasure", "isolating", "measuring"];
  const todo = ready
    .filter((i) => analyseStage(i) !== "done")
    .sort((a, b) => order.indexOf(analyseStage(a)) - order.indexOf(analyseStage(b)) || a.id - b.id);
  const done = ready.filter((i) => analyseStage(i) === "done");
  const donePrints = done.filter((i) => i.record.print_family !== "none").length;
  const needYou = todo.filter((i) => !busy(i)).length;

  return (
    <div className="pb-16">
      <StepHeader
        n={2}
        title="Analyse"
        lead="The lab cuts each piece out of its photograph. Check each cut-out and confirm it. If it went wrong, draw a rectangle over a typical patch of the print instead. Confirming measures colour, print and texture in one go."
      />
      <p className="label mt-6 text-espresso" role="status" data-testid="analyse-progress">
        {list.length === 0
          ? "No pieces yet"
          : `${done.length} of ${ready.length} measured${needYou ? ` · ${needYou} need${needYou === 1 ? "s" : ""} you` : ""}${anyBusy ? " · working…" : ""}`}
      </p>
      {items.state === "error" && (
        <p role="alert" className="mt-6 font-mono text-label text-oxblood">
          Could not load your pieces: {items.error}
        </p>
      )}
      {undescribed > 0 && (
        <p className="mt-4 font-serif text-body text-espresso">
          {undescribed} piece{undescribed === 1 ? " is" : "s are"} waiting for a type and print.{" "}
          <Link to="/upload" className="text-oxblood underline">
            Describe {undescribed === 1 ? "it" : "them"} in Upload
          </Link>
          .
        </p>
      )}

      {todo.length > 0 && (
        <section aria-label="Pieces to analyse" className="mt-8">
          {todo.map((it) => (
            <AnalyseCard key={it.id} item={it} onChanged={reload} />
          ))}
        </section>
      )}

      {done.length > 0 && (
        <section aria-labelledby="measured-h" className="mt-12">
          <h2 id="measured-h" className="font-display text-h3 text-black">
            Measured
          </h2>
          <ul className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4 md:grid-cols-6">
            {done.map((it) => (
              <MeasuredTile key={it.id} item={it} onChanged={reload} />
            ))}
          </ul>
        </section>
      )}

      <NextStep
        n={2}
        ready={donePrints >= 3 && needYou === 0}
        note={
          donePrints < 3
            ? `Discover needs at least three measured print pieces; ${donePrints} so far.`
            : needYou
              ? "You can discover now and come back to the rest."
              : "Everything is measured."
        }
      />
    </div>
  );
}

function MeasuredTile({ item, onChanged }: { item: Item; onChanged: () => void }) {
  const [open, setOpen] = useState(false);
  const name = pieceName({ catalogue_number: item.catalogue_number, name: item.record.name });
  if (open)
    return (
      <li className="col-span-full">
        <AnalyseCard
          item={item}
          onChanged={() => {
            setOpen(false);
            onChanged();
          }}
        />
      </li>
    );
  return (
    <li className="flex flex-col gap-2" data-testid={`measured-${item.id}`}>
      <img
        src={item.isolation.current?.files?.cutout_thumb ?? item.files.thumb}
        alt={`Cut-out of ${name}`}
        className="aspect-square w-full bg-ivory-deep object-contain"
      />
      <Swatches item={item} />
      <span className="label text-espresso">{name}</span>
      <button
        type="button"
        onClick={() => setOpen(true)}
        className="label self-start text-taupe underline hover:text-oxblood"
      >
        Change
      </button>
    </li>
  );
}
