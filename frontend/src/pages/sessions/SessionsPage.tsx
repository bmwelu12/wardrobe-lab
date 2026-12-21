import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  api,
  ApiError,
  type CardRect,
  type Item,
  type PhotoSession,
  type SessionCard,
  type SessionSuggestions,
} from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { Button, SectionHeading, Select, StatementMarker, TextInput } from "../../design";
import { CardPicker } from "./CardPicker";

const WORKING_LONG_SIDE = 1024;

export const no = (id: number) => `No. ${String(id).padStart(3, "0")}`;

function message(e: unknown): string {
  return e instanceof ApiError || e instanceof Error ? e.message : String(e);
}

/** One line of what the card check measured, or why it was refused. */
export function cardLine(card: SessionCard): string {
  if (card.status === "refused") return `Refused: ${card.refusal_reason ?? "no reason given"}`;
  const v = card.values!;
  const [r, g, b] = v.gains.map((x) => x.toFixed(3));
  return [
    `card L* ${v.mean_lab[0]!.toFixed(1)} → ${v.target_l_star.toFixed(0)}`,
    `gains R ${r} G ${g} B ${b}`,
    `exposure × ${v.exposure.toFixed(3)}`,
    `patch SD ${v.l_sd.toFixed(2)} L*`,
    `evenness ${(v.block_spread * 100).toFixed(1)} %`,
    `clipped ${(v.clipped_share * 100).toFixed(2)} %`,
  ].join(" · ");
}

/** Photo sessions and grey cards (REQUIREMENTS §10). Which photographs share a light is the
 * owner's record; what the card check finds is measured. */
export function SessionsPage() {
  const [tick, setTick] = useState(0);
  const reload = () => setTick((t) => t + 1);
  const [sessions] = useAsync((s) => api.listSessions(s), `sessions-${tick}`);
  const [suggestions] = useAsync((s) => api.sessionSuggestions(s), `suggest-${tick}`);
  const [items] = useAsync((s) => api.listItems({}, s), `session-items-${tick}`);
  const [error, setError] = useState<string | null>(null);

  const run = async (fn: () => Promise<unknown>) => {
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(message(e));
    }
    reload();
  };

  return (
    <article className="flex flex-col gap-10">
      <header className="flex flex-col gap-4 border-b border-black pb-8">
        <div className="flex flex-wrap items-end justify-between gap-4">
          <SectionHeading id="sessions-title" number="10" title="Photo sessions" />
          <StatementMarker kind="recorded" />
        </div>
        <p className="max-w-measure text-body text-espresso">
          A session is a set of photographs taken in the same light. Photograph an 18&thinsp;% grey
          card in that light once, mark it here, and every photograph in the session is corrected
          before colour, print and texture are measured: the card is made neutral and brought to
          L*&nbsp;50. Which photographs belong together is your record; the card&rsquo;s values are
          measured, and a card that is clipped, too dark or uneven is refused with the reason.
          Photographs in no session, or in a session without an accepted card, are measured as
          photographed, and every result says which.
        </p>
      </header>
      {error && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {error}
        </p>
      )}
      {suggestions.state === "ready" && items.state === "ready" && (
        <Suggestions
          data={suggestions.data}
          onCreate={(name, ids) => run(() => api.createSession(name, ids))}
        />
      )}
      {sessions.state === "loading" && <p className="label text-taupe">Reading sessions…</p>}
      {sessions.state === "error" && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {sessions.error}
        </p>
      )}
      {sessions.state === "ready" && items.state === "ready" && (
        <>
          <NewSession onCreate={(name) => run(() => api.createSession(name, []))} />
          {sessions.data.length === 0 ? (
            <p className="text-body text-espresso" data-testid="no-sessions">
              No sessions yet.
            </p>
          ) : (
            <ol className="flex flex-col gap-12">
              {sessions.data.map((s) => (
                <SessionEntry key={s.id} session={s} items={items.data} run={run} />
              ))}
            </ol>
          )}
        </>
      )}
    </article>
  );
}

function Suggestions({
  data,
  onCreate,
}: {
  data: SessionSuggestions;
  onCreate: (name: string, ids: number[]) => void;
}) {
  if (data.groups.length === 0 && data.undated.length === 0) return null;
  return (
    <section aria-labelledby="suggested" className="flex flex-col gap-3">
      <h2 id="suggested" className="font-display text-h3 italic text-black">
        Photographs in no session
      </h2>
      <p className="max-w-measure font-mono text-label text-taupe">
        Grouped by the day each was taken, read from the original file. Same day is not the same
        light: check before you group them.
      </p>
      <ul className="flex flex-col gap-2" data-testid="suggestions">
        {data.groups.map((g) => (
          <li key={g.captured_on} className="flex flex-wrap items-baseline gap-4">
            <span className="font-mono text-body text-black">{g.captured_on}</span>
            <span className="font-mono text-label text-espresso">
              {g.item_ids.map(no).join(", ")}
            </span>
            <Button variant="text" onClick={() => onCreate(g.captured_on, g.item_ids)}>
              Make a session of these
            </Button>
          </li>
        ))}
        {data.undated.length > 0 && (
          <li className="font-mono text-label text-taupe">
            No date in the file: {data.undated.map(no).join(", ")}
          </li>
        )}
      </ul>
    </section>
  );
}

function NewSession({ onCreate }: { onCreate: (name: string) => void }) {
  const [name, setName] = useState("");
  return (
    <form
      className="flex flex-wrap items-end gap-4"
      onSubmit={(e) => {
        e.preventDefault();
        if (name.trim()) onCreate(name.trim());
        setName("");
      }}
    >
      <TextInput
        label="New session"
        placeholder="e.g. Hall, evening"
        value={name}
        maxLength={120}
        onChange={(e) => setName(e.target.value)}
      />
      <Button type="submit" disabled={!name.trim()}>
        Add session
      </Button>
    </form>
  );
}

type Picking = { kind: "item"; item: Item } | { kind: "upload"; file: File; url: string };

function SessionEntry({
  session,
  items,
  run,
}: {
  session: PhotoSession;
  items: Item[];
  run: (fn: () => Promise<unknown>) => Promise<void>;
}) {
  const byId = new Map(items.map((i) => [i.id, i]));
  const members = session.item_ids.map((id) => byId.get(id)).filter((i): i is Item => !!i);
  const free = items.filter((i) => !i.session);
  const [adding, setAdding] = useState("");
  const [picking, setPicking] = useState<Picking | null>(null);
  const [busy, setBusy] = useState(false);
  const [natural, setNatural] = useState<[number, number] | null>(null);
  const card = session.current_card;
  const last = session.cards[session.cards.length - 1];

  useEffect(() => {
    if (picking?.kind !== "upload") return;
    const img = new Image();
    img.onload = () => setNatural([img.naturalWidth, img.naturalHeight]);
    img.src = picking.url;
    return () => URL.revokeObjectURL(picking.url);
  }, [picking]);

  const check = async (rect: CardRect) => {
    if (!picking) return;
    setBusy(true);
    await run(() => {
      if (picking.kind === "item") return api.cardFromItem(session.id, picking.item.id, rect);
      // The rectangle was drawn on the photo as the browser shows it; the server measures
      // the working copy, scaled the same way as any upload.
      const [w, h] = natural!;
      const s = Math.min(1, WORKING_LONG_SIDE / Math.max(w, h));
      const scaled = {
        x: Math.round(rect.x * s),
        y: Math.round(rect.y * s),
        w: Math.max(1, Math.round(rect.w * s)),
        h: Math.max(1, Math.round(rect.h * s)),
      };
      return api.cardFromUpload(session.id, picking.file, scaled);
    });
    setBusy(false);
    setPicking(null);
    setNatural(null);
  };

  return (
    <li
      className="flex flex-col gap-5 border-t border-black pt-6"
      data-testid={`session-${session.id}`}
    >
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h2 className="font-display text-h3 text-black">{session.name}</h2>
        <p className="font-mono text-label text-taupe">
          {members.length} photograph{members.length === 1 ? "" : "s"} ·{" "}
          {card
            ? `grey card v${card.version} accepted`
            : "no accepted grey card: measured as photographed"}
        </p>
      </div>

      <section aria-label={`Grey card for ${session.name}`} className="flex flex-col gap-3">
        <div className="flex items-center gap-3">
          <p className="label text-black">Grey card</p>
          {card && <StatementMarker kind="measured" />}
        </div>
        {card && (
          <p className="font-mono text-label text-espresso" data-testid="card-current">
            v{card.version} ·{" "}
            {card.source === "item" && card.source_item_id
              ? `in ${no(card.source_item_id)}`
              : "separate card photo"}{" "}
            · {cardLine(card)}
          </p>
        )}
        {last && last.status === "refused" && (
          <p className="font-mono text-label text-oxblood" data-testid="card-refused">
            v{last.version} {cardLine(last)}
            {card ? ` · v${card.version} is still in use.` : ""}
          </p>
        )}
        {picking ? (
          picking.kind === "item" ? (
            <CardPicker
              imageSrc={picking.item.files.working}
              width={picking.item.provenance.working_width}
              height={picking.item.provenance.working_height}
              busy={busy}
              onCheck={(r) => void check(r)}
              onCancel={() => setPicking(null)}
            />
          ) : natural ? (
            <CardPicker
              imageSrc={picking.url}
              width={natural[0]}
              height={natural[1]}
              busy={busy}
              onCheck={(r) => void check(r)}
              onCancel={() => setPicking(null)}
            />
          ) : (
            <p className="label text-taupe">Opening the photo…</p>
          )
        ) : (
          <div className="flex flex-wrap items-end gap-6">
            <Select
              label="Mark the card in"
              placeholder="choose a photograph"
              value=""
              options={members.map((m) => ({ value: String(m.id), label: no(m.id) }))}
              onChange={(e) => {
                const it = byId.get(Number(e.target.value));
                if (it) setPicking({ kind: "item", item: it });
              }}
              disabled={members.length === 0}
            />
            <label className="label cursor-pointer text-oxblood underline underline-offset-4">
              or a separate photo of the card
              <input
                type="file"
                accept="image/jpeg,image/png,image/webp,image/heic,image/heif"
                className="sr-only"
                onChange={(e) => {
                  const f = e.target.files?.[0];
                  if (f) setPicking({ kind: "upload", file: f, url: URL.createObjectURL(f) });
                  e.target.value = "";
                }}
              />
            </label>
          </div>
        )}
      </section>

      <section aria-label={`Photographs in ${session.name}`} className="flex flex-col gap-3">
        <p className="label text-black">Photographs</p>
        {members.length === 0 && (
          <p className="font-mono text-label text-taupe">None yet. Add photographs below.</p>
        )}
        <ul className="grid grid-cols-1 gap-6 md:grid-cols-2">
          {members.map((m) => (
            <li key={m.id} className="flex flex-col gap-2">
              <div className="grid grid-cols-2 gap-2">
                <figure className="flex flex-col gap-1">
                  <img src={m.files.thumb} alt={`${no(m.id)} as photographed`} className="w-full" />
                  <figcaption className="label text-taupe">As photographed</figcaption>
                </figure>
                {card && (
                  <figure className="flex flex-col gap-1">
                    <img
                      src={`/api/items/${m.id}/corrected?card=${card.id}`}
                      alt={`${no(m.id)} colour-corrected`}
                      className="w-full"
                    />
                    <figcaption className="label text-taupe">
                      Corrected · card v{card.version}
                    </figcaption>
                  </figure>
                )}
              </div>
              <div className="flex items-baseline gap-4">
                <Link
                  to={`/specimens/${m.id}`}
                  className="font-mono text-label text-oxblood underline"
                >
                  {no(m.id)}
                </Link>
                <span className="font-mono text-label text-taupe">
                  {m.captured_on ? `taken ${m.captured_on}` : "no date in file"}
                </span>
                <Button
                  variant="text"
                  onClick={() => void run(() => api.updateSession(session.id, { remove: [m.id] }))}
                >
                  Remove
                </Button>
              </div>
            </li>
          ))}
        </ul>
        <div className="flex flex-wrap items-end gap-4">
          <Select
            label="Add a photograph"
            placeholder={free.length ? "choose" : "every photograph is in a session"}
            value={adding}
            options={free.map((f) => ({
              value: String(f.id),
              label: `${no(f.id)}${f.captured_on ? ` · ${f.captured_on}` : ""}`,
            }))}
            onChange={(e) => setAdding(e.target.value)}
            disabled={free.length === 0}
          />
          <Button
            disabled={!adding}
            onClick={() => {
              const id = Number(adding);
              setAdding("");
              void run(() => api.updateSession(session.id, { add: [id] }));
            }}
          >
            Add
          </Button>
        </div>
      </section>

      {session.cards.length === 0 && (
        <p>
          <Button variant="text" onClick={() => void run(() => api.deleteSession(session.id))}>
            Delete this session
          </Button>
        </p>
      )}
    </li>
  );
}
