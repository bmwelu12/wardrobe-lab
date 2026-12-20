import { Link } from "react-router-dom";
import type { UploadResult } from "../../api/client";
import { catalogueLabel } from "../labels";

export function UploadReport({
  result,
  onDismiss,
}: {
  result: UploadResult;
  onDismiss: () => void;
}) {
  const { created, duplicates, rejected } = result;
  return (
    <section
      role="status"
      aria-label="Upload report"
      className="flex flex-col gap-2 border-l-2 border-black py-1 pl-5"
    >
      <p className="label text-black">
        {created.length} added · {duplicates.length} already in the archive · {rejected.length}{" "}
        rejected
      </p>
      {duplicates.length > 0 && (
        <ul className="font-mono text-label text-espresso">
          {duplicates.map((d, i) => (
            <li key={i}>
              {d.filename} is the same file as{" "}
              <Link to={`/specimens/${d.existing_id}`} className="text-oxblood underline">
                {catalogueLabel(d.catalogue_number)}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {rejected.length > 0 && (
        <ul className="font-mono text-label text-oxblood">
          {rejected.map((r, i) => (
            <li key={i}>
              {r.filename}: {r.reason}
            </li>
          ))}
        </ul>
      )}
      <button type="button" onClick={onDismiss} className="label self-start text-taupe underline">
        Dismiss
      </button>
    </section>
  );
}
