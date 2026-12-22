import { useRef, useState, type PointerEvent } from "react";
import type { CardRect } from "../../api/client";
import { Button } from "../../design";
import { palette } from "../../design/tokens";
import { frameFrom, toImagePoint, type Frame } from "../specimen/isolation/geometry";

/** Drag a rectangle over the grey card on a working image (pixels of that image). */
export function CardPicker({
  imageSrc,
  width,
  height,
  busy,
  onCheck,
  onCancel,
}: {
  imageSrc: string;
  width: number;
  height: number;
  busy: boolean;
  onCheck: (rect: CardRect) => void;
  onCancel: () => void;
}) {
  const stage = useRef<SVGSVGElement>(null);
  const [frame, setFrame] = useState<Frame | null>(null);
  const start = useRef<[number, number] | null>(null);

  const point = (e: PointerEvent): [number, number] =>
    toImagePoint(e.clientX, e.clientY, stage.current!.getBoundingClientRect(), width, height);

  return (
    <div className="flex flex-col gap-3" aria-label="Grey card picker">
      <p className="font-mono text-label text-taupe">
        Drag a box inside the grey card, clear of its edges and of any glare. The middle of the box
        is measured; the border is left out.
      </p>
      <div className="bg-ivory-deep p-4">
        <div
          className="relative mx-auto"
          style={{ maxWidth: `min(100%, calc(70vh * ${width / height}))` }}
        >
          <img src={imageSrc} alt="" className="block w-full select-none" draggable={false} />
          <svg
            ref={stage}
            data-testid="card-stage"
            viewBox={`0 0 ${width} ${height}`}
            className="absolute inset-0 h-full w-full touch-none"
            style={{ cursor: "crosshair" }}
            onPointerDown={(e) => {
              if (busy) return;
              e.currentTarget.setPointerCapture?.(e.pointerId);
              const p = point(e);
              start.current = p;
              setFrame(frameFrom(p, p));
            }}
            onPointerMove={(e) => {
              if (start.current) setFrame(frameFrom(start.current, point(e)));
            }}
            onPointerUp={() => (start.current = null)}
            onPointerLeave={() => (start.current = null)}
          >
            {frame && (
              <rect
                data-testid="card-frame"
                {...frame}
                fill="none"
                stroke={palette.oxblood}
                strokeWidth={2}
                vectorEffect="non-scaling-stroke"
              />
            )}
          </svg>
        </div>
      </div>
      <div className="flex items-center gap-6">
        <Button
          disabled={!frame || frame.width < 2 || frame.height < 2 || busy}
          onClick={() =>
            frame && onCheck({ x: frame.x, y: frame.y, w: frame.width, h: frame.height })
          }
        >
          {busy ? "Checking…" : "Check card"}
        </Button>
        <Button variant="text" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
        <span className="font-mono text-label text-taupe" data-testid="card-frame-size">
          {frame ? `${frame.width} × ${frame.height} px at ${frame.x}, ${frame.y}` : "no box yet"}
        </span>
      </div>
    </div>
  );
}
