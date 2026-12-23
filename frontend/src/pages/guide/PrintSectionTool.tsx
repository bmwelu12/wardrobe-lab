import { useId, useRef, useState, type KeyboardEvent, type PointerEvent } from "react";

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

const MIN = 16; // working-image pixels

/** A centred starting rectangle covering the middle of the photograph. */
export function defaultRect(w: number, h: number): Rect {
  const width = Math.round(w * 0.4);
  const height = Math.round(h * 0.3);
  return { x: Math.round((w - width) / 2), y: Math.round((h - height) / 2), width, height };
}

export function clampRect(r: Rect, w: number, h: number): Rect {
  const width = Math.max(MIN, Math.min(Math.round(r.width), w));
  const height = Math.max(MIN, Math.min(Math.round(r.height), h));
  const x = Math.max(0, Math.min(Math.round(r.x), w - width));
  const y = Math.max(0, Math.min(Math.round(r.y), h - height));
  return { x, y, width, height };
}

/** Normalised rectangle between two corner points. */
export function fromCorners(a: [number, number], b: [number, number]): Rect {
  return {
    x: Math.min(a[0], b[0]),
    y: Math.min(a[1], b[1]),
    width: Math.abs(a[0] - b[0]),
    height: Math.abs(a[1] - b[1]),
  };
}

/**
 * Draw a rectangle over a representative section of the print. The selection is exactly
 * that rectangle; every measurement then describes that section of the piece.
 */
export function PrintSectionTool({
  src,
  width,
  height,
  busy,
  onConfirm,
  onCancel,
}: {
  src: string;
  width: number;
  height: number;
  busy: boolean;
  onConfirm: (r: Rect) => void;
  onCancel?: () => void;
}) {
  const [rect, setRect] = useState<Rect>(() => defaultRect(width, height));
  const start = useRef<[number, number] | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const maskId = `hole-${useId().replace(/[^a-zA-Z0-9]/g, "")}`;

  const toImage = (e: PointerEvent): [number, number] => {
    const b = box.current!.getBoundingClientRect();
    const sx = width / b.width;
    const sy = height / b.height;
    return [
      Math.max(0, Math.min(width, (e.clientX - b.left) * sx)),
      Math.max(0, Math.min(height, (e.clientY - b.top) * sy)),
    ];
  };

  const down = (e: PointerEvent) => {
    e.currentTarget.setPointerCapture?.(e.pointerId);
    start.current = toImage(e);
  };
  const move = (e: PointerEvent) => {
    if (!start.current) return;
    const r = fromCorners(start.current, toImage(e));
    if (r.width >= 4 && r.height >= 4) setRect(clampRect(r, width, height));
  };
  const up = () => {
    start.current = null;
  };

  const key = (e: KeyboardEvent) => {
    const step = Math.max(4, Math.round(Math.min(width, height) * 0.02));
    const d: Record<string, Partial<Rect>> = e.shiftKey
      ? {
          ArrowRight: { width: rect.width + step },
          ArrowLeft: { width: rect.width - step },
          ArrowDown: { height: rect.height + step },
          ArrowUp: { height: rect.height - step },
        }
      : {
          ArrowRight: { x: rect.x + step },
          ArrowLeft: { x: rect.x - step },
          ArrowDown: { y: rect.y + step },
          ArrowUp: { y: rect.y - step },
        };
    const change = d[e.key];
    if (change) {
      e.preventDefault();
      setRect(clampRect({ ...rect, ...change }, width, height));
    }
  };

  const pc = (v: number, of: number) => `${(v / of) * 100}%`;
  return (
    <div className="flex flex-col gap-4">
      <p className="font-serif text-body text-espresso">
        Drag across a typical patch of the print: only the print, no background, skin or other
        clothes. The measurements will describe that section.
      </p>
      <div
        ref={box}
        role="application"
        tabIndex={0}
        aria-label="Print section. Drag to draw; arrow keys move it, Shift and arrow keys resize it."
        onPointerDown={down}
        onPointerMove={move}
        onPointerUp={up}
        onPointerCancel={up}
        onKeyDown={key}
        data-testid="print-section"
        className="relative w-full max-w-xl cursor-crosshair touch-none select-none outline-none focus-visible:ring-2 focus-visible:ring-oxblood"
        style={{ aspectRatio: `${width} / ${height}` }}
      >
        <img
          src={src}
          alt=""
          draggable={false}
          className="absolute inset-0 h-full w-full object-fill"
        />
        <svg className="absolute inset-0 h-full w-full" aria-hidden="true">
          <defs>
            <mask id={maskId}>
              <rect width="100%" height="100%" fill="white" />
              <rect
                x={pc(rect.x, width)}
                y={pc(rect.y, height)}
                width={pc(rect.width, width)}
                height={pc(rect.height, height)}
                fill="black"
              />
            </mask>
          </defs>
          <rect width="100%" height="100%" fill="#0F0D0C" opacity="0.55" mask={`url(#${maskId})`} />
          <rect
            x={pc(rect.x, width)}
            y={pc(rect.y, height)}
            width={pc(rect.width, width)}
            height={pc(rect.height, height)}
            fill="none"
            stroke="#F5F0E6"
            strokeWidth="2"
          />
        </svg>
      </div>
      <p className="label text-taupe" data-testid="print-section-size">
        Section {rect.width} × {rect.height} px ·{" "}
        {Math.round(((rect.width * rect.height) / (width * height)) * 100)}% of the photograph
      </p>
      <div className="flex flex-wrap gap-4">
        <button
          type="button"
          disabled={busy}
          onClick={() => onConfirm(rect)}
          className="label bg-black px-5 py-3 text-ivory transition-colors hover:bg-oxblood disabled:bg-taupe"
        >
          {busy ? "Measuring…" : "Use this section and measure"}
        </button>
        {onCancel && (
          <button type="button" onClick={onCancel} className="label text-oxblood underline">
            Cancel
          </button>
        )}
      </div>
    </div>
  );
}
