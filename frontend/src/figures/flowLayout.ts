/**
 * Layout of a palette flow: two palette strips (a above, b below) and the optimal
 * Earth Mover's flow between them as ribbons. Pure geometry, shared by the Compare page
 * and the Studio comparison template.
 */

export interface FlowSwatch {
  hex: string | null;
  share: number;
}

export interface Flow {
  a: number;
  b: number;
  mass: number;
}

export interface Segment {
  x: number;
  width: number;
  hex: string;
  share: number;
}

export interface Ribbon {
  a: number;
  b: number;
  mass: number;
  path: string;
  hex: string;
}

function segments(swatches: FlowSwatch[], x0: number, width: number): Segment[] {
  const total = swatches.reduce((s, c) => s + c.share, 0) || 1;
  let cursor = x0;
  return swatches.map((c) => {
    const w = (c.share / total) * width;
    const seg = { x: cursor, width: w, hex: c.hex ?? "#000000", share: c.share };
    cursor += w;
    return seg;
  });
}

export function flowLayout(
  a: FlowSwatch[],
  b: FlowSwatch[],
  flows: Flow[],
  { x = 0, width, yA, yB }: { x?: number; width: number; yA: number; yB: number },
): { a: Segment[]; b: Segment[]; ribbons: Ribbon[] } {
  const sa = segments(a, x, width);
  const sb = segments(b, x, width);
  const cursorA = sa.map((s) => s.x);
  const cursorB = sb.map((s) => s.x);
  const mid = (yA + yB) / 2;
  // Order flows so ribbons leave each a-segment left to right by target, and enter each
  // b-segment left to right by source: no ribbon crosses another within a segment.
  const fromA = [...flows].sort((p, q) => p.a - q.a || p.b - q.b);
  const xa = new Map<Flow, [number, number]>();
  for (const f of fromA) {
    const w = f.mass * width;
    const start = cursorA[f.a] ?? x;
    xa.set(f, [start, start + w]);
    cursorA[f.a] = start + w;
  }
  const intoB = [...flows].sort((p, q) => p.b - q.b || p.a - q.a);
  const ribbons: Ribbon[] = [];
  for (const f of intoB) {
    const w = f.mass * width;
    const [a0, a1] = xa.get(f) ?? [x, x];
    const b0 = cursorB[f.b] ?? x;
    const b1 = b0 + w;
    cursorB[f.b] = b1;
    const r = (n: number) => n.toFixed(2);
    ribbons.push({
      a: f.a,
      b: f.b,
      mass: f.mass,
      hex: sa[f.a]?.hex ?? "#000000",
      path:
        `M${r(a0)},${r(yA)} C${r(a0)},${r(mid)} ${r(b0)},${r(mid)} ${r(b0)},${r(yB)} ` +
        `L${r(b1)},${r(yB)} C${r(b1)},${r(mid)} ${r(a1)},${r(mid)} ${r(a1)},${r(yA)} Z`,
    });
  }
  return { a: sa, b: sb, ribbons };
}
