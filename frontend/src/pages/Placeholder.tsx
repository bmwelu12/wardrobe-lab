import { SectionHeading } from "../design";

export function Placeholder({
  title,
  milestone,
  summary,
}: {
  title: string;
  milestone: string;
  summary: string;
}) {
  return (
    <section className="flex flex-col gap-6 py-16">
      <SectionHeading number={milestone} title={title} />
      <p className="max-w-measure text-lead text-espresso">{summary}</p>
      <p className="label text-taupe">
        Not built yet · arrives in milestone {milestone} (see ROADMAP.md)
      </p>
    </section>
  );
}
