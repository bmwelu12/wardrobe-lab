import { useRef, useState, type PointerEvent } from "react";
import type { MaskCorrection } from "../../../api/client";
import { Button } from "../../../design";
import { palette } from "../../../design/tokens";
import { frameFrom, outlinePath, toImagePoint, type Frame } from "./geometry";

type Tool = "frame" | "item" | "background";
interface Stroke {
  mode: "item" | "background";
  width: number;
  points: Array<[number, number]>;
}

const TOOLS: Array<[Tool, string, string]> = [
  ["frame", "Frame", "Drag a box around the whole item"],
  ["item", "Keep", "Paint over parts that belong to the item"],
  ["background", "Remove", "Paint over backdrop that was included"],
];

export function MaskEditor({
  imageSrc,
  width,
  height,
  outline,
  busy,
  onRun,
  onCancel,
}: {
  imageSrc: string;
  width: number;
  height: number;
  outline: Array<Array<[number, number]>>;
  busy: boolean;
  onRun: (correction: Omit<MaskCorrection, "base_version">) => void;
  onCancel: () => void;
}) {
  const stage = useRef<SVGSVGElement>(null);
  const [tool, setTool] = useState<Tool>("item");
  const [brush, setBrush] = useState(24);
  const [strokes, setStrokes] = useState<Stroke[]>([]);
  const [frame, setFrame] = useState<Frame | null>(null);
  const [dragStart, setDragStart] = useState<[number, number] | null>(null);
  const drawing = useRef(false);

  const point = (e: PointerEvent): [number, number] => {
    const box = stage.current!.getBoundingClientRect();
    return toImagePoint(e.clientX, e.clientY, box, width, height);
  };

  const down = (e: PointerEvent<SVGSVGElement>) => {
    if (busy) return;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    drawing.current = true;
    const p = point(e);
    if (tool === "frame") {
      setDragStart(p);
      setFrame(frameFrom(p, p));
    } else {
      setStrokes((s) => [...s, { mode: tool, width: brush, points: [p] }]);
    }
  };
  const move = (e: PointerEvent<SVGSVGElement>) => {
    if (!drawing.current) return;
    const p = point(e);
    if (tool === "frame" && dragStart) setFrame(frameFrom(dragStart, p));
    else
      setStrokes((s) => {
        const last = s[s.length - 1];
        if (!last) return s;
        const prev = last.points[last.points.length - 1]!;
        if (Math.hypot(p[0] - prev[0], p[1] - prev[1]) < 2) return s;
        return [...s.slice(0, -1), { ...last, points: [...last.points, p] }];
      });
  };
  const up = () => {
    drawing.current = false;
    setDragStart(null);
  };

  const nothing = strokes.length === 0 && frame === null;

  return (
    <div className="flex flex-col gap-4" aria-label="Mask editor">
      <div className="flex flex-wrap items-end gap-8">
        <div role="radiogroup" aria-label="Tool" className="flex gap-5">
          {TOOLS.map(([t, label, hint]) => (
            <button
              key={t}
              type="button"
              role="radio"
              aria-checked={tool === t}
              title={hint}
              onClick={() => setTool(t)}
              className={`label ${tool === t ? "text-black underline decoration-oxblood decoration-2 underline-offset-[6px]" : "text-taupe"}`}
            >
              {label}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-3">
          <span className="label text-taupe">Brush</span>
          <input
            type="range"
            min={4}
            max={120}
            value={brush}
            onChange={(e) => setBrush(Number(e.target.value))}
            className="accent-oxblood"
            aria-label="Brush size in pixels"
          />
          <span className="w-14 font-mono text-label text-espresso">{brush} px</span>
        </label>
        <Button
          variant="text"
          disabled={!strokes.length}
          onClick={() => setStrokes((s) => s.slice(0, -1))}
        >
          Undo stroke
        </Button>
        <Button
          variant="text"
          disabled={nothing}
          onClick={() => {
            setStrokes([]);
            setFrame(null);
          }}
        >
          Clear
        </Button>
      </div>
      <p className="font-mono text-label text-taupe">
        {TOOLS.find(([t]) => t === tool)?.[2]}. Strokes are absolute: kept and removed areas always
        stay that way.
      </p>
      <div className="relative bg-ivory-deep p-6">
        <div
          className="relative mx-auto"
          style={{ maxWidth: `min(100%, calc(78vh * ${width / height}))` }}
        >
          <img src={imageSrc} alt="" className="block w-full select-none" draggable={false} />
          <svg
            ref={stage}
            data-testid="mask-editor-stage"
            viewBox={`0 0 ${width} ${height}`}
            className="absolute inset-0 h-full w-full touch-none"
            style={{ cursor: tool === "frame" ? "crosshair" : "cell" }}
            onPointerDown={down}
            onPointerMove={move}
            onPointerUp={up}
            onPointerLeave={up}
          >
            <path
              d={outlinePath(outline)}
              fill="none"
              stroke={palette.oxblood}
              strokeWidth={1.5}
              vectorEffect="non-scaling-stroke"
              strokeDasharray="4 3"
            />
            {strokes.map((s, i) => (
              <polyline
                key={i}
                data-testid={`stroke-${s.mode}`}
                points={s.points.map((p) => p.join(",")).join(" ")}
                fill="none"
                stroke={s.mode === "item" ? palette.oxblood : palette.ivory}
                strokeOpacity={0.6}
                strokeWidth={s.width}
                strokeLinecap="round"
                strokeLinejoin="round"
              />
            ))}
            {frame && (
              <rect
                data-testid="frame"
                {...frame}
                fill="none"
                stroke={palette.black}
                strokeWidth={1.5}
                vectorEffect="non-scaling-stroke"
                strokeDasharray="8 4"
              />
            )}
          </svg>
        </div>
      </div>
      <div className="flex items-center gap-6">
        <Button
          disabled={nothing || busy}
          onClick={() =>
            onRun({ rect: frame, strokes: strokes.map((s) => ({ ...s, points: s.points })) })
          }
        >
          {busy ? "Isolating…" : "Run isolation"}
        </Button>
        <Button variant="text" onClick={onCancel} disabled={busy}>
          Cancel
        </Button>
        <span className="font-mono text-label text-taupe">
          {frame ? "frame set · " : ""}
          {strokes.filter((s) => s.mode === "item").length} keep ·{" "}
          {strokes.filter((s) => s.mode === "background").length} remove
        </span>
      </div>
    </div>
  );
}
