import { Link } from "react-router-dom";
import type { Item } from "../../api/client";
import { capitalise, catalogueLabel, displayName, printLabel, typeLabel } from "../labels";

/** Journal-style index table of specimens. */
export function ItemIndex({ items }: { items: Item[] }) {
  return (
    <table className="w-full border-y border-black text-left">
      <thead>
        <tr className="border-b border-bone">
          {["No.", "Name", "Type", "Category", "Print", "Acquired", "Working px"].map((h) => (
            <th key={h} scope="col" className="label px-2 py-2 font-medium text-black">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {items.map((item) => {
          const r = item.record;
          return (
            <tr key={item.id} className="even:bg-ivory-deep">
              <td className="px-2 py-1.5 font-mono text-caption">
                <Link to={`/specimens/${item.id}`} className="text-oxblood underline">
                  {catalogueLabel(item.catalogue_number)}
                </Link>
              </td>
              <td className="px-2 py-1.5 font-display text-body italic text-black">
                {displayName(item)}
              </td>
              <td className="px-2 py-1.5 text-caption">{r.type ? typeLabel[r.type] : "—"}</td>
              <td className="px-2 py-1.5 text-caption">
                {r.category ? capitalise(r.category) : "—"}
              </td>
              <td className="px-2 py-1.5 text-caption">
                {r.print_family ? printLabel[r.print_family] : "—"}
              </td>
              <td className="px-2 py-1.5 font-mono text-caption">{r.acquired_on ?? "—"}</td>
              <td className="px-2 py-1.5 font-mono text-caption tabular-nums">
                {item.provenance.working_width} × {item.provenance.working_height}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
