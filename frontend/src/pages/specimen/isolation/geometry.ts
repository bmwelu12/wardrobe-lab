/** Polygons (working-image px) → one SVG path; holes render with even-odd fill. */
export function outlinePath(polys: Array<Array<[number, number]>>): string {
  return polys
    .filter((p) => p.length >= 3)
    .map((p) => `M${p.map(([x, y]) => `${x},${y}`).join("L")}Z`)
    .join("");
}

/** Path that covers everything outside the outline: frame minus item (even-odd). */
export function outsidePath(width: number, height: number, polys: Array<Array<[number, number]>>) {
  return `M0,0H${width}V${height}H0Z${outlinePath(polys)}`;
}

/** Convert a pointer position to working-image pixels. */
export function toImagePoint(
  clientX: number,
  clientY: number,
  box: { left: number; top: number; width: number; height: number },
  imageWidth: number,
  imageHeight: number,
): [number, number] {
  const x = ((clientX - box.left) / box.width) * imageWidth;
  const y = ((clientY - box.top) / box.height) * imageHeight;
  return [
    Math.round(Math.min(imageWidth - 1, Math.max(0, x)) * 10) / 10,
    Math.round(Math.min(imageHeight - 1, Math.max(0, y)) * 10) / 10,
  ];
}

export interface Frame {
  x: number;
  y: number;
  width: number;
  height: number;
}

export function frameFrom(a: [number, number], b: [number, number]): Frame {
  const x = Math.round(Math.min(a[0], b[0]));
  const y = Math.round(Math.min(a[1], b[1]));
  return {
    x,
    y,
    width: Math.max(1, Math.round(Math.abs(a[0] - b[0]))),
    height: Math.max(1, Math.round(Math.abs(a[1] - b[1]))),
  };
}
