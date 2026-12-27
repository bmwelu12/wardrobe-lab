import { WEB } from "../../web/mode";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, type Item } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { Rule } from "../../design";
import { catalogueLabel, displayName } from "../labels";
import { DeleteSpecimen } from "./DeleteSpecimen";
import { ColourSection } from "./colour/ColourSection";
import { IsolationSection } from "./isolation/IsolationSection";
import { NeighboursSection } from "./neighbours/NeighboursSection";
import { AggregateSection } from "./photos/AggregateSection";
import { PhotoStrip } from "./photos/PhotoStrip";
import { photoLabel, photoView, selectedPhoto } from "./photos/photos";
import { PrintSection } from "./print/PrintSection";
import { Provenance } from "./Provenance";
import { RecordForm } from "./RecordForm";

export function SpecimenPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const [item, reload, replaceItem] = useAsync((s) => api.getItem(id, s), `item-${id}`);
  const [vocab] = useAsync((s) => api.vocabulary(s), "vocabulary");
  const [params, setParams] = useSearchParams();
  const wanted = Number(params.get("photo")) || null;

  if (!Number.isInteger(id) || id <= 0) return <NotFound />;
  if (item.state === "loading" || item.state === "idle")
    return <p className="label py-12 text-taupe">Loading…</p>;
  if (item.state === "error")
    return item.error.startsWith("no specimen") ? (
      <NotFound />
    ) : (
      <p role="alert" className="py-12 font-mono text-label text-oxblood">
        {item.error}
      </p>
    );

  const data: Item = item.data;
  const photo = selectedPhoto(data, wanted);
  // The sections below show the selected photograph; `photoId` is undefined for the primary.
  const view = photoView(data, photo);
  const photoId = photo.is_primary ? undefined : photo.id;
  const several = data.photos.length > 1;
  // `from`: the specimen as just returned by a change (add, remove), else as shown.
  const select = (pid: number, from: Item = data) => {
    const next = new URLSearchParams(params);
    const p = from.photos.find((x) => x.id === pid);
    if (!p || p.is_primary) next.delete("photo");
    else next.set("photo", String(pid));
    setParams(next, { replace: true });
  };
  return (
    <article className="flex flex-col gap-12 py-12">
      <header className="flex flex-col gap-2">
        <Link to={HOME} className="label text-taupe hover:text-oxblood">
          {WEB ? "← Analyse" : "← The archive"}
        </Link>
        <p className="label text-black">{catalogueLabel(data.catalogue_number)}</p>
        <h1 className="font-display text-h2 italic leading-none text-black md:text-h1">
          {displayName(data)}
        </h1>
      </header>

      <div className="grid gap-12 lg:grid-cols-[3fr_2fr]">
        <figure className="flex flex-col gap-3">
          <div className="flex items-center justify-center bg-ivory-deep p-8">
            <img
              src={view.files.working}
              alt={`${displayName(data)}, ${several ? `${photoLabel(photo)}, ` : ""}working image`}
              className="max-h-[78vh] max-w-full object-contain"
              width={view.provenance.working_width}
              height={view.provenance.working_height}
            />
          </div>
          <figcaption className="font-mono text-label text-taupe">
            {several && `${photoLabel(photo)} · `}Working image · {view.provenance.working_width} ×{" "}
            {view.provenance.working_height} px · normalisation v{view.provenance.normalise_version}
          </figcaption>
        </figure>
        <div className="flex flex-col gap-12">
          <RecordForm
            key={data.id}
            item={data}
            vocabulary={vocab.state === "ready" ? vocab.data : undefined}
            onSave={async (update) => {
              const saved = await api.updateRecord(data.id, update);
              replaceItem(saved);
              return saved;
            }}
          />
          <Provenance item={view} />
        </div>
      </div>

      <PhotoStrip item={data} selected={photo} onSelect={select} onChanged={replaceItem} />
      {several && <AggregateSection item={data} />}

      {several && (
        <p className="label border-l-2 border-oxblood pl-4 text-black" data-testid="sections-photo">
          § 2–4 show {photoLabel(photo)}
          {photo.is_primary ? " (primary)" : ""}: isolated and measured on its own.
        </p>
      )}
      <div key={photo.id} className="flex flex-col gap-12">
        <IsolationSection item={view} onChanged={reload} photoId={photoId} />
        <ColourSection item={view} onChanged={reload} photoId={photoId} />
        <PrintSection
          item={view}
          onChanged={reload}
          photoId={photoId}
          inCollection={photo.id === data.aggregate.print_photo_id}
        />
      </div>
      {!WEB && <NeighboursSection item={data} />}

      <Rule />
      <div className="self-start">
        <DeleteSpecimen
          onDelete={async () => {
            await api.deleteItem(data.id);
            navigate(HOME, { replace: true });
          }}
        />
      </div>
    </article>
  );
}

/** Where a piece's page leads back to: the archive, or Analyse in the web app. */
const HOME = WEB ? "/analyse" : "/archive";

function NotFound() {
  return (
    <section className="flex flex-col gap-4 py-16">
      <p className="font-display text-h3 italic text-black">No such specimen.</p>
      <Link to={HOME} className="label text-oxblood underline">
        {WEB ? "Return to Analyse" : "Return to the archive"}
      </Link>
    </section>
  );
}
