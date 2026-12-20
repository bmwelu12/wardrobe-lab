import { Link, useNavigate, useParams } from "react-router-dom";
import { api, type Item } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { Rule } from "../../design";
import { catalogueLabel, displayName } from "../labels";
import { DeleteSpecimen } from "./DeleteSpecimen";
import { ColourSection } from "./colour/ColourSection";
import { IsolationSection } from "./isolation/IsolationSection";
import { NeighboursSection } from "./neighbours/NeighboursSection";
import { PrintSection } from "./print/PrintSection";
import { Provenance } from "./Provenance";
import { RecordForm } from "./RecordForm";

const UPCOMING: Array<[string, string, string]> = [
  ["§ 4", "Print structure", "M6: density, contrast and complexity"],
];

export function SpecimenPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const [item, reload, replaceItem] = useAsync((s) => api.getItem(id, s), `item-${id}`);
  const [vocab] = useAsync((s) => api.vocabulary(s), "vocabulary");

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
  return (
    <article className="flex flex-col gap-12 py-12">
      <header className="flex flex-col gap-2">
        <Link to="/" className="label text-taupe hover:text-oxblood">
          ← The archive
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
              src={data.files.working}
              alt={`${displayName(data)}, working image`}
              className="max-h-[78vh] max-w-full object-contain"
              width={data.provenance.working_width}
              height={data.provenance.working_height}
            />
          </div>
          <figcaption className="font-mono text-label text-taupe">
            Working image · {data.provenance.working_width} × {data.provenance.working_height} px ·
            normalisation v{data.provenance.normalise_version}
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
          <Provenance item={data} />
        </div>
      </div>

      <IsolationSection item={data} onChanged={reload} />
      <ColourSection item={data} onChanged={reload} />
      <PrintSection item={data} onChanged={reload} />
      <NeighboursSection item={data} />

      <section aria-label="Analysis" className="flex flex-col">
        {UPCOMING.map(([n, title, note]) => (
          <div
            key={n}
            className="grid grid-cols-[4rem_12rem_1fr] items-baseline gap-4 border-t border-bone py-4"
          >
            <span className="label text-taupe">{n}</span>
            <span className="font-display text-lead text-black">{title}</span>
            <span className="font-mono text-label text-taupe">Not measured yet · {note}</span>
          </div>
        ))}
      </section>

      <Rule />
      <div className="self-start">
        <DeleteSpecimen
          onDelete={async () => {
            await api.deleteItem(data.id);
            navigate("/", { replace: true });
          }}
        />
      </div>
    </article>
  );
}

function NotFound() {
  return (
    <section className="flex flex-col gap-4 py-16">
      <p className="font-display text-h3 italic text-black">No such specimen.</p>
      <Link to="/" className="label text-oxblood underline">
        Return to the archive
      </Link>
    </section>
  );
}
