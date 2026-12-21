import { Link } from "react-router-dom";
import type { BasisMix } from "../../api/client";

/** Shown where a collection result mixes colour-corrected and as-photographed specimens. */
export function BasisNote({ basis }: { basis: BasisMix | null | undefined }) {
  if (!basis?.mixed || !basis.note) return null;
  return (
    <p className="max-w-measure font-mono text-label text-oxblood" data-testid="basis-note">
      {basis.note}{" "}
      <Link to="/sessions" className="underline underline-offset-4">
        Photo sessions
      </Link>
    </p>
  );
}
