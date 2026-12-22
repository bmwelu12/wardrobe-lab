import { useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { api, type Item, type ReviewState, type UploadResult } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { SectionHeading, SpecimenPlate, StatementMarker } from "../../design";
import { PaletteStrip } from "../../figures/PaletteStrip";
import { displayName, plateRecords } from "../labels";
import { Filters } from "./Filters";
import { ItemIndex } from "./ItemIndex";
import { PrintIndexSection } from "./PrintIndexSection";
import { UploadReport } from "./UploadReport";
import { UploadZone } from "./UploadZone";
import { useFilters } from "./useFilters";
import { REVIEW_LABEL } from "../specimen/isolation/IsolationSection";

type View = "plates" | "index";

export function ArchivePage({ initialView = "plates" }: { initialView?: View }) {
  const { filters, setFilter, clear, active, key } = useFilters();
  const [items, reloadItems] = useAsync((s) => api.listItems(filters, s), `items?${key}`);
  const [all, reloadAll] = useAsync((s) => api.listItems({}, s), "items-all");
  const [vocab] = useAsync((s) => api.vocabulary(s), "vocabulary");
  const [view, setView] = useState<View>(initialView);
  const [busy, setBusy] = useState(false);
  const [report, setReport] = useState<UploadResult | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);

  const total = all.state === "ready" ? all.data.length : undefined;
  const anyPending =
    items.state === "ready" &&
    items.data.some(
      (i) =>
        i.isolation.state === "pending" ||
        i.analysis.colour.state === "pending" ||
        i.isolation.review === "confirmed" ||
        i.isolation.review === "reanalysis_required" ||
        otherPhotos(i).some(
          (p) =>
            p.isolation.state === "pending" ||
            p.isolation.review === "confirmed" ||
            p.analysis.colour.state === "pending",
        ),
    );

  // New uploads are isolated and measured in the background; refresh until they are done.
  useEffect(() => {
    if (!anyPending) return;
    const t = setInterval(reloadItems, 2000);
    return () => clearInterval(t);
  }, [anyPending, reloadItems]);
  const categories = useMemo(() => {
    if (all.state !== "ready") return [];
    const set = new Set(all.data.map((i) => i.record.category).filter((c): c is string => !!c));
    return [...set].sort();
  }, [all]);

  const upload = async (files: File[]) => {
    setBusy(true);
    setUploadError(null);
    try {
      setReport(await api.uploadItems(files));
      reloadItems();
      reloadAll();
    } catch (e) {
      setUploadError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-10 py-12">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <SectionHeading number={1} title="The archive" />
        <p className="label text-espresso">
          {total === undefined ? "Counting…" : `n = ${total} specimen${total === 1 ? "" : "s"}`}
          {active && items.state === "ready" && ` · ${items.data.length} shown`}
        </p>
      </div>

      <UploadZone onFiles={upload} busy={busy} />
      {uploadError && (
        <p role="alert" className="font-mono text-label text-oxblood">
          Upload failed: {uploadError}
        </p>
      )}
      {report && <UploadReport result={report} onDismiss={() => setReport(null)} />}
      {all.state === "ready" && reviewBacklog(all.data) > 0 && (
        <p
          data-testid="review-backlog"
          className="border-l-2 border-oxblood pl-4 text-caption text-espresso"
        >
          <span className="label text-oxblood">Isolation review · </span>
          {reviewBacklog(all.data)} of {all.data.length} specimen
          {all.data.length === 1 ? "" : "s"} not yet confirmed. Open each one, select the garment
          and confirm it: unconfirmed specimens are left out of measurements and findings.
        </p>
      )}

      <Filters
        vocabulary={vocab.state === "ready" ? vocab.data : undefined}
        categories={categories}
        filters={filters}
        setFilter={setFilter}
        clear={clear}
        active={active}
      />

      <div className="flex items-baseline justify-between border-b border-bone pb-2">
        <StatementMarker kind="recorded" />
        <div className="flex gap-6" role="group" aria-label="View">
          {(["plates", "index"] as const).map((v) => (
            <button
              key={v}
              type="button"
              aria-pressed={view === v}
              onClick={() => setView(v)}
              className={`label ${view === v ? "text-black underline decoration-oxblood decoration-2 underline-offset-[6px]" : "text-taupe"}`}
            >
              {v === "plates" ? "Plates" : "Index"}
            </button>
          ))}
        </div>
      </div>

      {items.state === "loading" && <p className="label text-taupe">Loading the archive…</p>}
      {items.state === "error" && (
        <p role="alert" className="font-mono text-label text-oxblood">
          Could not load the archive: {items.error}. Is the API running (make dev)?
        </p>
      )}
      {items.state === "ready" && items.data.length === 0 && (
        <p className="max-w-measure text-lead text-espresso">
          {active
            ? "No specimen matches these filters."
            : "The archive is empty. Drop photographs above: a piece on a plain backdrop, or an outfit you are wearing. On each specimen page you select the one garment to measure."}
        </p>
      )}
      {items.state === "ready" &&
        items.data.length > 0 &&
        (view === "plates" ? (
          <ul className="grid grid-cols-2 gap-x-8 gap-y-14 md:grid-cols-3 xl:grid-cols-4">
            {items.data.map((item) => (
              <li key={item.id}>
                <Link
                  to={`/specimens/${item.id}`}
                  className="block transition-opacity hover:opacity-80"
                >
                  <SpecimenPlate
                    catalogueNumber={item.catalogue_number}
                    name={displayName(item)}
                    imageSrc={
                      item.isolation.state === "ok" && item.isolation.current?.files
                        ? item.isolation.current.files.cutout_thumb
                        : item.files.thumb
                    }
                    imageAlt={displayName(item)}
                    records={plateRecords(item)}
                  >
                    {item.analysis.colour.state === "ok" && item.analysis.colour.palette && (
                      <PaletteStrip
                        compact
                        height={10}
                        title={`Measured palette: ${item.analysis.colour.palette.map((p) => p.hex).join(", ")}`}
                        clusters={item.analysis.colour.palette}
                      />
                    )}
                    <IsolationNote item={item} />
                  </SpecimenPlate>
                </Link>
              </li>
            ))}
          </ul>
        ) : (
          <>
            <ItemIndex items={items.data} />
            <PrintIndexSection
              refreshKey={items.data
                .map(
                  (i) => `${i.id}:${i.analysis.print.structure_id}:${i.analysis.print.texture_id}`,
                )
                .join(",")}
            />
          </>
        ))}
    </div>
  );
}

function IsolationNote({ item }: { item: Item }) {
  const iso = item.isolation;
  const others = otherPhotos(item).filter((p) => TO_REVIEW.has(p.isolation.review));
  if (iso.state === "pending") return <p className="label text-taupe">Isolating…</p>;
  if (others.length > 0 && !TO_REVIEW.has(iso.review))
    return (
      <p className="label text-oxblood">
        {others.length} other photograph{others.length > 1 ? "s" : ""} to review
      </p>
    );
  if (iso.state === "failed") return <p className="label text-oxblood">Isolation failed</p>;
  if (iso.review !== "analysis_complete")
    return (
      <p
        className={`label ${iso.review === "confirmed" || iso.review === "reanalysis_required" ? "text-taupe" : "text-oxblood"}`}
      >
        {REVIEW_LABEL[iso.review]}
      </p>
    );
  const warnings = iso.current?.quality?.warnings.length ?? 0;
  return warnings > 0 ? (
    <p className="label text-oxblood">
      Check isolation · {warnings} warning{warnings > 1 ? "s" : ""}
    </p>
  ) : null;
}

const TO_REVIEW = new Set<ReviewState>([
  "awaiting_isolation",
  "needs_review",
  "manually_corrected",
]);

/** A specimen's photographs other than the primary one (whose state is `item.isolation`). */
function otherPhotos(item: Item) {
  return (item.photos ?? []).filter((p) => !p.is_primary);
}

/** How many specimens still need the owner's garment review, on any of their photographs:
 * shown above the archive. */
export function reviewBacklog(items: Item[]): number {
  return items.filter(
    (i) =>
      TO_REVIEW.has(i.isolation.review) ||
      otherPhotos(i).some((p) => TO_REVIEW.has(p.isolation.review)),
  ).length;
}
