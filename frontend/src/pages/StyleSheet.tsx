import {
  Button,
  DataTable,
  Figure,
  Finding,
  FootnoteRef,
  Footnotes,
  Rule,
  SectionHeading,
  SpecimenPlate,
  StatementMarker,
  TextInput,
  markerSpec,
  type MarkerKind,
} from "../design";
import { contrastRatio, palette, textPairings, typeScale } from "../design/tokens";
import { Annotation } from "../figures/Annotation";
import { PaletteStrip, type PaletteCluster } from "../figures/PaletteStrip";
import { StripPlot, type StripPoint } from "../figures/StripPlot";

/*
 * Everything on this page is EXAMPLE DATA for reviewing the layout. None of it
 * is a measurement, and every figure and finding is marked "example".
 */
const examplePalette: PaletteCluster[] = [
  { hex: "#C49A6C", share: 0.46 },
  { hex: "#3B2A20", share: 0.31 },
  { hex: "#0F0D0C", share: 0.15 },
  { hex: "#E8D9BF", share: 0.08 },
];

const examplePoints: StripPoint[] = [
  { id: "a", label: "Example A", value: 0.08 },
  { id: "b", label: "Example B", value: 0.12 },
  { id: "c", label: "Example C", value: 0.14 },
  { id: "d", label: "Example D", value: 0.19 },
  { id: "e", label: "Example E", value: 0.21 },
  { id: "f", label: "Example F", value: 0.27 },
  { id: "g", label: "Example G", value: 0.33 },
];

const paletteRows = examplePalette.map((c) => ({ hex: c.hex, share: c.share }));
const pointRows = examplePoints.map(({ label, value }) => ({ label, value }));

export function StyleSheet() {
  return (
    <div className="flex flex-col gap-20 py-12">
      <aside role="note" className="flex flex-col gap-2 border-l-2 border-taupe pl-5">
        <StatementMarker kind="example" />
        <p className="max-w-measure text-body text-espresso">
          This is the design system for review. Every number, colour and name on this page is
          example data for layout only. No photograph has been analysed yet.
        </p>
      </aside>

      <section className="flex flex-col gap-8">
        <SectionHeading number={1} title="Palette" />
        <div className="grid grid-cols-2 gap-6 md:grid-cols-4">
          {Object.entries(palette).map(([name, hex]) => (
            <div key={name} className="flex flex-col gap-2">
              <div className="h-24 border border-bone" style={{ backgroundColor: hex }} />
              <p className="font-serif text-body text-black">{name}</p>
              <p className="font-mono text-label text-taupe">{hex}</p>
            </div>
          ))}
        </div>
        <DataTable
          caption="Text contrast, WCAG 2 (target ≥ 4.5 : 1). Computed from the tokens."
          columns={[
            { key: "pair", label: "Text on ground" },
            { key: "ratio", label: "Contrast", numeric: true, unit: ": 1" },
          ]}
          rows={textPairings.map(([fg, bg]) => ({
            pair: `${fg} on ${bg}`,
            ratio: contrastRatio(palette[fg], palette[bg]).toFixed(2),
          }))}
        />
      </section>

      <section className="flex flex-col gap-8">
        <SectionHeading number={2} title="Typography" />
        <div className="flex flex-col gap-4">
          <p className="font-display text-h1 leading-none text-black">
            Can you quantify an obsession?
          </p>
          <p className="font-display text-h3 italic text-black">Cormorant Garamond — display</p>
          <p className="max-w-measure text-body text-espresso">
            Newsreader carries the text. A collection is measured the way a journal reports an
            experiment: each figure numbered, each value sourced, each method written down so that
            anyone can repeat it.
            <FootnoteRef n={1} />
          </p>
          <p className="font-mono text-caption text-black">
            IBM Plex Mono · #3B2A20 · ΔE₀₀ = 4.21 · k = 5 · seed 42
          </p>
        </div>
        <DataTable
          columns={[
            { key: "token", label: "Token" },
            { key: "size", label: "Size", numeric: true },
          ]}
          rows={Object.entries(typeScale).map(([token, size]) => ({ token, size }))}
        />
      </section>

      <section className="flex flex-col gap-8">
        <SectionHeading number={3} title="Statement kinds" />
        <div className="flex flex-col gap-3">
          {(Object.keys(markerSpec) as MarkerKind[]).map((k) => (
            <div key={k} className="grid grid-cols-[14rem_1fr] items-baseline gap-4">
              <StatementMarker kind={k} />
              <span className="text-caption text-espresso">{markerSpec[k].description}</span>
            </div>
          ))}
        </div>
      </section>

      <section className="flex flex-col gap-10">
        <SectionHeading number={4} title="Figures" />
        <Figure
          number={1}
          title="Palette of an example specimen"
          kind="example"
          caption="Share of item pixels in each colour cluster, largest first. Example values for layout review."
          method="colour.kmeans_lab · CIELAB · k chosen by silhouette · seed 42 (method arrives in M4)"
          data={
            <DataTable
              columns={[
                { key: "hex", label: "HEX" },
                {
                  key: "share",
                  label: "Share",
                  numeric: true,
                  format: (v) => `${(Number(v) * 100).toFixed(1)} %`,
                },
              ]}
              rows={paletteRows}
            />
          }
        >
          <PaletteStrip clusters={examplePalette} title="Example palette strip" />
        </Figure>
        <Figure
          number={2}
          title="Edge density across a collection"
          kind="example"
          caption="Each dot is one specimen. The highlighted dot is the specimen on this page."
          method="print.structure · Canny edges ÷ mask pixels (method arrives in M6)"
          data={
            <DataTable
              columns={[
                { key: "label", label: "Specimen" },
                { key: "value", label: "Edge density", numeric: true },
              ]}
              rows={pointRows}
            />
          }
        >
          <StripPlot
            points={examplePoints}
            domain={[0, 0.4]}
            unit="edge px ÷ item px"
            highlightId="f"
            title="Example strip plot"
          />
        </Figure>
        <Figure
          number={3}
          title="Annotation"
          kind="example"
          caption="Leader lines point at a feature with a monospace label."
          method="Annotation primitive"
          data={<p className="text-caption">Two annotations on an empty field.</p>}
        >
          <svg viewBox="0 0 640 160" width="100%" role="img" aria-label="Annotation example">
            <rect x={0} y={0} width={640} height={160} fill={palette["ivory-deep"]} />
            <Annotation x={180} y={100} dx={40} dy={-50} label="Rosette, 14 px" />
            <Annotation x={460} y={70} dx={-40} dy={50} label="Ground colour" />
          </svg>
        </Figure>
      </section>

      <section className="flex flex-col gap-4">
        <SectionHeading number={5} title="Findings" />
        <Finding
          kind="example"
          statement="Most of this example collection's pixels fall in three colour families."
          value="2.8"
          unit="effective colours"
          formula="1 / Σ sᵢ²  (Herfindahl, collection palette)"
          n={7}
        />
        <Finding
          kind="opinion"
          statement="Pair the example coat with a neutral that echoes its ground colour."
          value="0.82"
          unit="rule score"
          formula="rules: echo-the-ground (1.0) · one-statement-print (pass)"
        />
      </section>

      <section className="flex flex-col gap-8">
        <SectionHeading number={6} title="Specimen plates" />
        <div className="grid gap-10 md:grid-cols-3">
          <SpecimenPlate
            catalogueNumber={14}
            name="Example coat"
            records={[
              ["Type", "Garment"],
              ["Print", "Leopard"],
              ["Acquired", "—"],
            ]}
          >
            <PaletteStrip clusters={examplePalette} height={14} compact title="Example palette" />
          </SpecimenPlate>
        </div>
      </section>

      <section className="flex flex-col gap-8">
        <SectionHeading number={7} title="Controls" />
        <div className="flex flex-wrap items-end gap-8">
          <Button>Analyse specimen</Button>
          <Button variant="text">View method</Button>
          <Button disabled>Disabled</Button>
          <TextInput label="Name" placeholder="Leopard coat" />
        </div>
      </section>

      <Rule />
      <Footnotes
        notes={[
          "Methods and parameters for every analyzer will be listed on the Methods page (M4).",
        ]}
      />
    </div>
  );
}
