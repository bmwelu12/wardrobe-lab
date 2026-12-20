import type { ReactNode } from "react";

export interface SpecimenPlateProps {
  catalogueNumber: number;
  name: string;
  imageSrc?: string;
  imageAlt?: string;
  /** Owner-entered fields, shown as recorded data. */
  records: Array<[label: string, value: string]>;
  /** Palette strip or other measured summary beneath the image. */
  children?: ReactNode;
}

export function SpecimenPlate({
  catalogueNumber,
  name,
  imageSrc,
  imageAlt,
  records,
  children,
}: SpecimenPlateProps) {
  return (
    <article className="flex flex-col gap-3">
      <div className="flex aspect-[4/5] items-center justify-center bg-ivory-deep p-6">
        {imageSrc ? (
          <img
            src={imageSrc}
            alt={imageAlt ?? name}
            className="max-h-full max-w-full object-contain"
          />
        ) : (
          <span className="label text-taupe">No photograph</span>
        )}
      </div>
      <p className="label text-black">No. {String(catalogueNumber).padStart(3, "0")}</p>
      <p className="font-display text-lead italic leading-tight text-black">{name}</p>
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-0.5 font-mono text-label">
        {records.map(([label, value]) => (
          <div key={label} className="contents">
            <dt className="uppercase tracking-label text-taupe">{label}</dt>
            <dd className="text-espresso">{value}</dd>
          </div>
        ))}
      </dl>
      {children}
    </article>
  );
}
