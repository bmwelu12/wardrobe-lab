export interface Column<Row> {
  key: keyof Row & string;
  label: string;
  numeric?: boolean;
  unit?: string;
  format?: (value: Row[keyof Row]) => string;
}

export function DataTable<Row extends Record<string, unknown>>({
  columns,
  rows,
  caption,
}: {
  columns: Column<Row>[];
  rows: Row[];
  caption?: string;
}) {
  return (
    <table className="w-full border-y border-black text-left">
      {caption && <caption className="label mb-2 text-left text-taupe">{caption}</caption>}
      <thead>
        <tr className="border-b border-bone">
          {columns.map((c) => (
            <th
              key={c.key}
              scope="col"
              className={`label px-2 py-2 font-medium text-black ${c.numeric ? "text-right" : ""}`}
            >
              {c.label}
              {c.unit && <span className="ml-1 normal-case text-taupe">({c.unit})</span>}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {rows.map((row, i) => (
          <tr key={i} className="even:bg-ivory-deep">
            {columns.map((c) => {
              const v = row[c.key];
              const text = c.format ? c.format(v) : String(v);
              return (
                <td
                  key={c.key}
                  className={`px-2 py-1.5 ${c.numeric ? "text-right font-mono text-caption tabular-nums" : "text-caption"}`}
                >
                  {text}
                </td>
              );
            })}
          </tr>
        ))}
      </tbody>
    </table>
  );
}
