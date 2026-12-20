export function SectionHeading({
  number,
  title,
  id,
}: {
  number: number | string;
  title: string;
  id?: string;
}) {
  return (
    <h2 id={id} className="flex flex-col gap-1">
      <span className="label text-taupe">§ {number}</span>
      <span className="font-display text-h3 leading-tight text-black md:text-h2">{title}</span>
    </h2>
  );
}
