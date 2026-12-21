import type { ReactNode } from "react";

export function FootnoteRef({ n }: { n: number }) {
  return (
    <sup>
      <a href={`#fn-${n}`} id={`fnref-${n}`} className="font-mono text-label text-oxblood">
        {n}
      </a>
    </sup>
  );
}

export function Footnotes({ notes }: { notes: ReactNode[] }) {
  return (
    <ol className="flex flex-col gap-1 border-t border-bone pt-3">
      {notes.map((note, i) => (
        <li key={i} id={`fn-${i + 1}`} className="font-mono text-label text-taupe">
          <a
            href={`#fnref-${i + 1}`}
            className="mr-2 text-oxblood underline"
            aria-label={`Back to note ${i + 1}`}
          >
            {i + 1}
          </a>
          {note}
        </li>
      ))}
    </ol>
  );
}
