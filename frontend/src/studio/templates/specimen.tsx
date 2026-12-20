import {
  box,
  Enter,
  fit,
  Label,
  layoutText,
  sampleCrop,
  TextNode,
  type Box,
  type Composed,
  type Ctx,
} from "../compose";
import { layoutRows, RowNode, Strip } from "./swatches";

export function specimenCard(ctx: Ctx): Composed {
  const c = ctx.content;
  const { ink, soft, accent } = ctx.inks;
  const { item, mask, colour } = ctx.scene.data;
  const boxes: Box[] = [];
  const no = item ? `No. ${String(item.catalogue_number).padStart(3, "0")}` : "No. —";
  const head = layoutText({
    label: "catalogue number",
    text: no,
    x: c.x,
    y: c.y,
    width: c.width / 2,
    family: "mono",
    size: 26,
    weight: 500,
    letterSpacing: 2,
    fill: accent,
    upper: true,
  });
  const meta = [item?.category, item?.print_family].filter(Boolean).join(" · ") || "Uncategorised";
  const metaL = layoutText({
    label: "category",
    text: meta,
    x: c.x + c.width,
    y: c.y,
    width: c.width / 2,
    family: "mono",
    size: 22,
    letterSpacing: 2,
    fill: soft,
    anchor: "end",
    upper: true,
  });
  boxes.push(box(head), box(metaL));

  // Bottom-up: note, measurements, rows, strip, name. The photograph takes what is left.
  let y = c.y + c.height;
  const note = ctx.text("annotation").trim();
  const noteText = note
    ? layoutText({
        label: "owner note",
        text: note,
        x: c.x,
        y: 0,
        width: c.width,
        family: "body",
        size: 32,
        minSize: 24,
        italic: true,
        lineHeight: 1.3,
        fill: ink,
        maxLines: 3,
      })
    : null;
  const noteLabel = note
    ? layoutText({
        label: "owner note label",
        text: "Owner's note · opinion",
        x: c.x,
        y: 0,
        width: c.width,
        family: "mono",
        size: 18,
        letterSpacing: 2,
        fill: soft,
        upper: true,
      })
    : null;
  let noteY = 0;
  if (noteText && noteLabel) {
    y -= noteText.rect.height + noteLabel.rect.height + 10;
    noteY = y;
    y -= 30;
  }
  const measures = [
    mask ? `coverage ${(mask.coverage * 100).toFixed(1)}%` : null,
    colour ? `k = ${colour.k}` : null,
    colour ? `${colour.n_pixels.toLocaleString("en-GB")} px measured` : null,
  ]
    .filter(Boolean)
    .join(" · ");
  const pr = ctx.scene.data.print;
  const tx = ctx.scene.data.texture;
  const printLine =
    pr && tx ? specimenPrintLine(pr.motif_count, pr.edge_density, tx.entropy_bits) : "";
  const printL = printLine
    ? layoutText({
        label: "print measurements",
        text: printLine,
        x: c.x,
        y: 0,
        width: c.width,
        family: "mono",
        size: 22,
        letterSpacing: 1,
        fill: soft,
      })
    : null;
  let printY = 0;
  if (printL) {
    y -= printL.rect.height;
    printY = y;
    y -= 8;
  }
  const measureL = measures
    ? layoutText({
        label: "measurements",
        text: measures,
        x: c.x,
        y: 0,
        width: c.width,
        family: "mono",
        size: 22,
        letterSpacing: 1,
        fill: soft,
      })
    : null;
  let measureY = 0;
  if (measureL) {
    y -= measureL.rect.height;
    measureY = y;
    y -= 22;
  }
  const maxRows = ctx.format === "9:16" ? 5 : 3;
  const rowsProbe = colour ? layoutRows(ctx, colour.clusters, c.x, 0, c.width, maxRows) : null;
  let rowsY = 0;
  if (rowsProbe) {
    y -= rowsProbe.height;
    rowsY = y;
    y -= 18;
  }
  const strip = colour ? { x: c.x, y: y - 40, width: c.width, height: 40 } : null;
  if (strip) y -= 40 + 28;
  const nameProbe = layoutText({
    label: "name",
    text: ctx.text("name") || item?.name || no,
    x: c.x,
    y: 0,
    width: c.width,
    family: "display",
    size: 76,
    minSize: 48,
    weight: 500,
    italic: true,
    lineHeight: 1.05,
    fill: ink,
    maxLines: 2,
  });
  y -= nameProbe.rect.height;
  const nameY = y;
  y -= 28;
  const imgArea = {
    x: c.x,
    y: head.rect.y + head.rect.height + 28,
    width: c.width,
    height: Math.max(0, y - (head.rect.y + head.rect.height + 28)),
  };

  const at = <T extends { rect: { y: number }; spec: { y: number } }>(l: T, ny: number): T => ({
    ...l,
    rect: { ...l.rect, y: ny },
    spec: { ...l.spec, y: ny },
  });
  const name = at(nameProbe, nameY);
  const rows = colour ? layoutRows(ctx, colour.clusters, c.x, rowsY, c.width, maxRows) : null;
  const measurePlaced = measureL ? at(measureL, measureY) : null;
  const printPlaced = printL ? at(printL, printY) : null;
  const labelPlaced = noteLabel ? at(noteLabel, noteY) : null;
  const notePlaced =
    noteText && noteLabel ? at(noteText, noteY + noteLabel.rect.height + 10) : null;

  let image = null;
  if (mask && imgArea.height > 40) {
    const crop = sampleCrop(colour?.samples ?? [], mask.width, mask.height);
    const place = fit(crop, imgArea);
    image = (
      <svg
        x={place.x}
        y={place.y}
        width={place.width}
        height={place.height}
        viewBox={`${crop.x} ${crop.y} ${crop.width} ${crop.height}`}
        preserveAspectRatio="xMidYMid meet"
      >
        <image href={ctx.href(mask.cutout)} x={0} y={0} width={mask.width} height={mask.height} />
      </svg>
    );
    boxes.push({
      label: "photograph",
      rect: { x: place.x, y: place.y, width: place.width, height: place.height },
    });
  } else if (imgArea.height > 40) {
    image = (
      <g>
        <rect {...imgArea} fill="none" stroke={soft} strokeDasharray="6 6" />
        <text
          x={imgArea.x + imgArea.width / 2}
          y={imgArea.y + imgArea.height / 2}
          textAnchor="middle"
          fontFamily='"IBM Plex Mono", monospace'
          fontSize={22}
          fill={soft}
        >
          NOT ISOLATED
        </text>
      </g>
    );
  }
  boxes.push(box(name));
  if (strip) boxes.push({ label: "palette strip", rect: strip });
  if (rows) boxes.push(...rows.boxes);
  for (const l of [measurePlaced, printPlaced, labelPlaced, notePlaced]) if (l) boxes.push(box(l));

  return {
    node: (
      <g data-template="specimen">
        <Label ctx={ctx} layout={head} start={0.1} />
        <Label ctx={ctx} layout={metaL} start={0.2} />
        <Enter ctx={ctx} start={0.3} kind="fade" dur={0.8}>
          {image}
        </Enter>
        <Enter ctx={ctx} start={0.7}>
          <TextNode layout={name} />
        </Enter>
        {strip && colour && (
          <Enter ctx={ctx} start={0.95} kind="fade">
            <Strip ctx={ctx} clusters={colour.clusters} rect={strip} />
          </Enter>
        )}
        {rows?.rows.map((r, i) => (
          <Enter key={i} ctx={ctx} start={1.1 + i * 0.08} kind="fade">
            <RowNode ctx={ctx} row={r} />
          </Enter>
        ))}
        {rows?.more && (
          <Enter ctx={ctx} start={1.5} kind="fade">
            <TextNode layout={rows.more} />
          </Enter>
        )}
        {measurePlaced && <Label ctx={ctx} layout={measurePlaced} start={1.5} />}
        {printPlaced && <Label ctx={ctx} layout={printPlaced} start={1.6} />}
        {labelPlaced && <Label ctx={ctx} layout={labelPlaced} start={1.7} />}
        {notePlaced && (
          <Enter ctx={ctx} start={1.8}>
            <TextNode layout={notePlaced} />
          </Enter>
        )}
      </g>
    ),
    boxes,
  };
}

/** The print line on a specimen card; the same text is listed in the manifest. */
export function specimenPrintLine(motifs: number, edgeDensity: number, entropy: number): string {
  return `${motifs.toLocaleString("en-GB")} motifs · edge density ${(edgeDensity * 100).toFixed(1)}% · entropy ${entropy.toFixed(2)} bits`;
}
