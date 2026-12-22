import { useEffect, useState } from "react";
import { api, type Item, type MaskDetail, type ReviewState } from "../../../api/client";
import { useAsync } from "../../../api/useAsync";
import { Button, StatementMarker } from "../../../design";
import { palette } from "../../../design/tokens";
import { GarmentEditor } from "./GarmentEditor";
import { outlinePath, outsidePath } from "./geometry";

type View = "outline" | "cutout" | "mask";
const pct = (v: number) => `${(v * 100).toFixed(1)} %`;

/** The six review states, in the order a specimen moves through them. */
export const REVIEW_LABEL: Record<ReviewState, string> = {
  awaiting_isolation: "Awaiting isolation",
  needs_review: "Needs review",
  manually_corrected: "Manually corrected",
  confirmed: "Confirmed",
  reanalysis_required: "Reanalysis required",
  analysis_complete: "Analysis complete",
};

function opsLabel(corrections: unknown): string {
  const n = (corrections as { ops?: unknown[] } | null)?.ops?.length ?? 0;
  return `${n} operation${n === 1 ? "" : "s"}`;
}

function ReviewStatus({ item }: { item: Item }) {
  const r = item.isolation.review;
  const settled = r === "analysis_complete";
  return (
    <div
      data-testid="review-status"
      className={`flex flex-col gap-1 border-l-2 pl-4 ${settled ? "border-espresso" : "border-oxblood"}`}
    >
      <p className="label">
        <span className="text-taupe">Garment isolation · </span>
        <span className={settled ? "text-black" : "text-oxblood"}>{REVIEW_LABEL[r]}</span>
      </p>
      <p className="max-w-prose text-caption text-espresso">{item.isolation.review_note}</p>
    </div>
  );
}

export function IsolationSection({
  item,
  onChanged,
  photoId,
}: {
  item: Item;
  onChanged: () => void;
  /** A photograph other than the primary one (M14); undefined: the primary. */
  photoId?: number;
}) {
  const [masks, reloadMasks] = useAsync(
    (s) => api.listMasks(item.id, s, photoId),
    `masks-${item.id}-${photoId ?? "p"}-${item.isolation.current?.version ?? "none"}-${item.isolation.state}`,
  );
  const [view, setView] = useState<View>("outline");
  const [editing, setEditing] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const pending = item.isolation.state === "pending";

  // Isolation runs in the background after upload; check back until it lands.
  useEffect(() => {
    if (!pending) return;
    const t = setInterval(onChanged, 1500);
    return () => clearInterval(t);
  }, [pending, onChanged]);

  const list: MaskDetail[] = masks.state === "ready" ? masks.data : [];
  const current = list.find((m) => m.is_current) ?? null;
  const { working_width: W, working_height: H } = item.provenance;

  const act = async (fn: () => Promise<unknown>) => {
    setBusy(true);
    setError(null);
    try {
      await fn();
      setEditing(false);
      reloadMasks();
      onChanged();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section
      aria-labelledby="isolation-title"
      className="flex flex-col gap-6 border-t border-bone pt-6"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <h2 id="isolation-title" className="flex items-baseline gap-4">
          <span className="label text-taupe">§ 2</span>
          <span className="font-display text-h3 leading-none text-black">Isolation</span>
        </h2>
        <StatementMarker kind="measured" />
      </div>

      {pending && <p className="label text-taupe">Running automatic isolation…</p>}
      {error && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {error}
        </p>
      )}

      {!pending && !editing && <ReviewStatus item={item} />}

      {!pending && editing && (
        <GarmentEditor
          itemId={item.id}
          photoId={photoId}
          catalogueNumber={item.catalogue_number}
          imageSrc={item.files.working}
          width={W}
          height={H}
          base={current}
          onCancel={() => setEditing(false)}
          onDone={() => {
            setEditing(false);
            reloadMasks();
            onChanged();
          }}
        />
      )}

      {!pending && !editing && !current && masks.state === "ready" && (
        <div className="flex flex-wrap gap-6">
          <Button onClick={() => setEditing(true)}>Select the garment</Button>
        </div>
      )}

      {!pending && !editing && current && (
        <div className="grid gap-10 lg:grid-cols-[3fr_2fr]">
          <figure className="flex flex-col gap-3">
            <div className="flex gap-6" role="group" aria-label="Isolation view">
              {(["outline", "cutout", "mask"] as const).map((v) => (
                <button
                  key={v}
                  type="button"
                  aria-pressed={view === v}
                  disabled={current.status !== "ok"}
                  onClick={() => setView(v)}
                  className={`label ${view === v ? "text-black underline decoration-oxblood decoration-2 underline-offset-[6px]" : "text-taupe"}`}
                >
                  {v === "outline" ? "Outline" : v === "cutout" ? "Cutout" : "Mask"}
                </button>
              ))}
            </div>
            <div className="bg-ivory-deep p-6">
              <div
                className="relative mx-auto"
                style={{ maxWidth: `min(100%, calc(70vh * ${W / H}))` }}
              >
                {current.status !== "ok" || view === "outline" ? (
                  <>
                    <img
                      src={item.files.working}
                      alt={`Working image of specimen ${item.catalogue_number}`}
                      className="block w-full"
                    />
                    {current.status === "ok" && (
                      <svg
                        viewBox={`0 0 ${W} ${H}`}
                        className="pointer-events-none absolute inset-0 h-full w-full"
                        aria-label="Isolation outline"
                        role="img"
                      >
                        <path
                          d={outsidePath(W, H, current.outline as Array<Array<[number, number]>>)}
                          fill={palette.ivory}
                          fillOpacity={0.72}
                          fillRule="evenodd"
                        />
                        <path
                          d={outlinePath(current.outline as Array<Array<[number, number]>>)}
                          fill="none"
                          stroke={palette.oxblood}
                          strokeWidth={1.5}
                          vectorEffect="non-scaling-stroke"
                        />
                      </svg>
                    )}
                  </>
                ) : (
                  <img
                    src={view === "cutout" ? current.files!.cutout : current.files!.mask}
                    alt={view === "cutout" ? "Isolated item" : "Binary mask: white is item"}
                    className="block w-full"
                  />
                )}
              </div>
            </div>
            <figcaption className="font-mono text-label text-taupe">
              {current.method} v{current.method_version} ·{" "}
              {current.method === "segmentation.interactive"
                ? `${opsLabel(current.corrections)}, GrabCut assist ${String(current.params.iterations)} iterations at ${String(current.params.work_long_side)} px`
                : `GrabCut, ${String(current.params.iterations)} iterations at ${String(current.params.work_long_side)} px, edges refined at full size`}{" "}
              · seed {String(current.params.seed)} · {(current.duration_ms / 1000).toFixed(1)} s ·
              version {current.version} (
              {current.created_by === "auto" ? "automatic" : "drawn by you"}
              {current.confirmed_at ? ", confirmed" : ", not confirmed"})
            </figcaption>
          </figure>

          <div className="flex flex-col gap-6">
            {current.status === "failed" ? (
              <p role="alert" className="font-display text-lead italic text-oxblood">
                Isolation failed: {current.failure_reason}.
              </p>
            ) : (
              current.quality && (
                <>
                  <div>
                    <p className="label text-taupe">Garment share of photo</p>
                    <p className="font-mono text-h3 leading-none text-black">
                      {pct(current.quality.coverage)}
                    </p>
                  </div>
                  <dl className="grid grid-cols-[11rem_1fr] gap-x-4 gap-y-1 font-mono text-label">
                    <dt className="uppercase tracking-label text-taupe">Backdrop</dt>
                    <dd className="text-espresso">
                      {current.quality.backdrop_spread_de == null
                        ? "not checked (drawn by you)"
                        : `${current.quality.backdrop_plain ? "plain" : "busy"} · spread ΔE ${current.quality.backdrop_spread_de.toFixed(1)}`}
                    </dd>
                    <dt className="uppercase tracking-label text-taupe">Item vs backdrop</dt>
                    <dd className="text-espresso">
                      {current.quality.item_backdrop_de == null
                        ? "—"
                        : `ΔE ${current.quality.item_backdrop_de.toFixed(1)} (CIE76)`}
                    </dd>
                    <dt className="uppercase tracking-label text-taupe">Touches edge</dt>
                    <dd className="text-espresso">
                      {current.quality.touches_edge == null
                        ? "—"
                        : current.quality.touches_edge
                          ? `yes · ${pct(current.quality.edge_contact ?? 0)} of edge`
                          : "no"}
                    </dd>
                    <dt className="uppercase tracking-label text-taupe">Frame</dt>
                    <dd className="text-espresso">{current.quality.rect_source ?? "—"}</dd>
                  </dl>
                </>
              )
            )}
            {current.quality && current.quality.warnings.length > 0 && (
              <ul
                aria-label="Isolation warnings"
                className="flex flex-col gap-1 border-l-2 border-oxblood pl-4"
              >
                {current.quality.warnings.map((w) => (
                  <li key={w} className="text-caption text-oxblood">
                    {w}
                  </li>
                ))}
              </ul>
            )}
            <div className="flex flex-wrap items-center gap-6">
              <Button onClick={() => setEditing(true)}>
                {current.status === "ok" ? "Edit the selection" : "Select the garment"}
              </Button>
              {current.status === "ok" && !current.confirmed_at && (
                <Button
                  variant="text"
                  disabled={busy}
                  onClick={() => act(() => api.confirmMask(item.id, current.version, photoId))}
                >
                  Confirm this mask
                </Button>
              )}
              {current.confirmed_at && (
                <Button
                  variant="text"
                  disabled={busy}
                  onClick={() =>
                    act(() => api.withdrawConfirmation(item.id, current.version, photoId))
                  }
                >
                  Withdraw confirmation
                </Button>
              )}
              <Button
                variant="text"
                disabled={busy}
                onClick={() => act(() => api.rerunIsolation(item.id, photoId))}
              >
                Re-run automatic
              </Button>
            </div>
            {list.length > 1 && (
              <table className="w-full border-y border-black text-left" aria-label="Mask versions">
                <thead>
                  <tr className="border-b border-bone">
                    {["Ver.", "By", "Result", "Share", "Review", ""].map((h) => (
                      <th key={h} scope="col" className="label px-2 py-1.5 font-medium text-black">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {[...list].reverse().map((m) => (
                    <tr key={m.version} className="even:bg-ivory-deep">
                      <td className="px-2 py-1 font-mono text-caption">v{m.version}</td>
                      <td className="px-2 py-1 text-caption">
                        {m.created_by === "auto"
                          ? "automatic"
                          : m.method === "segmentation.interactive"
                            ? "you (editor)"
                            : "you"}
                      </td>
                      <td className="px-2 py-1 text-caption">
                        {m.status === "ok" ? "ok" : `failed: ${m.failure_reason}`}
                      </td>
                      <td className="px-2 py-1 font-mono text-caption">
                        {m.quality ? pct(m.quality.coverage) : "—"}
                      </td>
                      <td className="px-2 py-1 text-caption">
                        {m.confirmed_at ? "confirmed" : "—"}
                      </td>
                      <td className="px-2 py-1 text-right">
                        {m.is_current ? (
                          <span className="label text-black">current</span>
                        ) : m.status === "ok" ? (
                          <button
                            type="button"
                            className="label text-oxblood underline"
                            disabled={busy}
                            onClick={() =>
                              act(() => api.useMaskVersion(item.id, m.version, photoId))
                            }
                          >
                            Use
                          </button>
                        ) : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </div>
      )}
    </section>
  );
}
