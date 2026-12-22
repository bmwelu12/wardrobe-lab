import { useCallback, useEffect, useRef, useState, type PointerEvent } from "react";
import { api, type MaskDetail, type MaskEditOp } from "../../../api/client";
import { Button } from "../../../design";
import { palette } from "../../../design/tokens";
import { frameFrom, toImagePoint, type Frame } from "./geometry";
import { counts, effective, emptyHistory, push, redo, undo, type History } from "./history";

type Tool = "box" | "include" | "exclude" | "brush" | "erase" | "move";
type View = "selection" | "original" | "mask" | "isolated";

const TOOLS: Array<[Tool, string, string, string]> = [
  ["box", "Frame", "F", "Drag a frame around the garment: everything outside it is background"],
  ["include", "Include", "I", "Click on the garment: the assistant grows the selection from it"],
  ["exclude", "Exclude", "X", "Click on skin, wall or another garment to take its region out"],
  ["brush", "Brush", "B", "Paint pixels into the garment, exactly"],
  ["erase", "Eraser", "E", "Paint pixels out of the garment, exactly"],
  ["move", "Move", "M", "Drag to pan; the wheel zooms (or hold the space bar with any tool)"],
];

const VIEWS: Array<[View, string]> = [
  ["selection", "Selection"],
  ["original", "Original"],
  ["mask", "Mask"],
  ["isolated", "Isolated"],
];

const ZOOM_MIN = 1;
const ZOOM_MAX = 8;
const pct = (v: number) => `${(v * 100).toFixed(1)} %`;

function maskStyle(url: string) {
  return {
    maskImage: `url("${url}")`,
    WebkitMaskImage: `url("${url}")`,
    maskMode: "luminance",
    maskSize: "100% 100%",
    WebkitMaskSize: "100% 100%",
  } as const;
}

/** The area outside the mask: a full layer with the mask cut out of it. */
function outsideStyle(url: string) {
  const layers = `linear-gradient(#fff, #fff), url("${url}")`;
  return {
    maskImage: layers,
    WebkitMaskImage: layers,
    maskMode: "luminance, luminance",
    maskSize: "100% 100%, 100% 100%",
    WebkitMaskSize: "100% 100%, 100% 100%",
    maskComposite: "exclude",
    WebkitMaskComposite: "xor",
  } as const;
}

/**
 * Garment isolation editor (segmentation.interactive). Every action is an operation; the
 * mask shown is computed by the API from the base version and the whole list, so it is
 * the mask that will be stored. Nothing is stored until "Save" or "Confirm and save".
 */
export function GarmentEditor({
  itemId,
  photoId,
  catalogueNumber,
  imageSrc,
  width,
  height,
  base,
  onDone,
  onCancel,
}: {
  itemId: number;
  /** A photograph other than the primary one (M14); undefined: the primary. */
  photoId?: number;
  catalogueNumber: number;
  imageSrc: string;
  width: number;
  height: number;
  /** The mask to start from (the current version), or null to start empty. */
  base: MaskDetail | null;
  onDone: () => void;
  onCancel: () => void;
}) {
  const usable = base && base.status === "ok" ? base : null;
  const baseVersion = usable?.version ?? null;
  const [tool, setTool] = useState<Tool>(usable ? "include" : "box");
  const [view, setView] = useState<View>("selection");
  const [brush, setBrush] = useState(24);
  const [history, setHistory] = useState<History>(emptyHistory);
  const [zoom, setZoom] = useState(1);
  const [pan, setPan] = useState({ x: 0, y: 0 });
  const [spaceHeld, setSpaceHeld] = useState(false);
  const [preview, setPreview] = useState<{
    url: string | null;
    pixels: number | null;
    coverage: number | null;
  }>({
    url: usable?.files?.mask ?? null,
    pixels: usable?.quality?.pixels ?? null,
    coverage: usable?.quality?.coverage ?? null,
  });
  const [computing, setComputing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [liveStroke, setLiveStroke] = useState<Array<[number, number]> | null>(null);
  const [liveBox, setLiveBox] = useState<Frame | null>(null);
  const [cursor, setCursor] = useState<[number, number] | null>(null);
  const viewport = useRef<HTMLDivElement>(null);
  const stage = useRef<SVGSVGElement>(null);
  const drag = useRef<{ kind: "pan" | "box" | "stroke"; start: [number, number] } | null>(null);
  const objectUrl = useRef<string | null>(null);

  const ops = history.ops;
  const live = effective(ops);
  const n = counts(ops);

  // Recompute the preview whenever the operations change (debounced; stale answers dropped).
  useEffect(() => {
    if (ops.length === 0) {
      setPreview({
        url: usable?.files?.mask ?? null,
        pixels: usable?.quality?.pixels ?? null,
        coverage: usable?.quality?.coverage ?? null,
      });
      setError(null);
      return;
    }
    const ctrl = new AbortController();
    const t = setTimeout(() => {
      setComputing(true);
      api
        .previewMaskEdit(itemId, baseVersion, ops, ctrl.signal, photoId)
        .then((p) => {
          const url = URL.createObjectURL(p.blob);
          if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
          objectUrl.current = url;
          setPreview({ url, pixels: p.pixels, coverage: p.coverage });
          setError(null);
        })
        .catch((e: unknown) => {
          if (!ctrl.signal.aborted) setError(e instanceof Error ? e.message : String(e));
        })
        .finally(() => {
          if (!ctrl.signal.aborted) setComputing(false);
        });
    }, 180);
    return () => {
      clearTimeout(t);
      ctrl.abort();
    };
    // `usable` follows `baseVersion`.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ops, itemId, baseVersion, photoId]);

  useEffect(
    () => () => {
      if (objectUrl.current) URL.revokeObjectURL(objectUrl.current);
    },
    [],
  );

  const add = useCallback((op: MaskEditOp) => setHistory((h) => push(h, op)), []);

  const zoomAt = useCallback(
    (next: number, cx?: number, cy?: number) => {
      const z = Math.min(ZOOM_MAX, Math.max(ZOOM_MIN, next));
      const box = viewport.current?.getBoundingClientRect();
      const px = cx ?? (box ? box.width / 2 : 0);
      const py = cy ?? (box ? box.height / 2 : 0);
      setPan((p) =>
        z === 1
          ? { x: 0, y: 0 }
          : { x: px - ((px - p.x) * z) / zoom, y: py - ((py - p.y) * z) / zoom },
      );
      setZoom(z);
    },
    [zoom],
  );

  // Wheel zoom around the pointer (a native listener: React's wheel events are passive).
  useEffect(() => {
    const el = viewport.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const box = el.getBoundingClientRect();
      zoomAt(zoom * (e.deltaY < 0 ? 1.15 : 1 / 1.15), e.clientX - box.left, e.clientY - box.top);
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [zoom, zoomAt]);

  // Keyboard: tools, undo/redo, brush size, space to pan.
  useEffect(() => {
    const keys: Record<string, Tool> = {
      f: "box",
      i: "include",
      x: "exclude",
      b: "brush",
      e: "erase",
      m: "move",
    };
    const down = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.isContentEditable)) return;
      const k = e.key.toLowerCase();
      if ((e.metaKey || e.ctrlKey) && k === "z") {
        e.preventDefault();
        setHistory((h) => (e.shiftKey ? redo(h) : undo(h)));
      } else if ((e.metaKey || e.ctrlKey) && k === "y") {
        e.preventDefault();
        setHistory(redo);
      } else if (e.key === " ") {
        e.preventDefault();
        setSpaceHeld(true);
      } else if (e.key === "[") setBrush((b) => Math.max(2, b - 4));
      else if (e.key === "]") setBrush((b) => Math.min(200, b + 4));
      else if (!e.metaKey && !e.ctrlKey && !e.altKey && keys[k]) setTool(keys[k]!);
    };
    const up = (e: KeyboardEvent) => {
      if (e.key === " ") setSpaceHeld(false);
    };
    window.addEventListener("keydown", down);
    window.addEventListener("keyup", up);
    return () => {
      window.removeEventListener("keydown", down);
      window.removeEventListener("keyup", up);
    };
  }, []);

  const point = (e: PointerEvent): [number, number] => {
    const box = stage.current!.getBoundingClientRect();
    return toImagePoint(e.clientX, e.clientY, box, width, height);
  };

  const panning = tool === "move" || spaceHeld;

  const onDown = (e: PointerEvent<SVGSVGElement>) => {
    if (saving) return;
    e.currentTarget.setPointerCapture?.(e.pointerId);
    if (panning || e.button === 1) {
      drag.current = { kind: "pan", start: [e.clientX - pan.x, e.clientY - pan.y] };
      return;
    }
    if (e.button !== 0) return;
    const p = point(e);
    if (tool === "include" || tool === "exclude") {
      add({ op: "click", mode: tool, x: Math.round(p[0]), y: Math.round(p[1]) });
    } else if (tool === "box") {
      drag.current = { kind: "box", start: p };
      setLiveBox(frameFrom(p, p));
    } else if (tool === "brush" || tool === "erase") {
      drag.current = { kind: "stroke", start: p };
      setLiveStroke([p]);
    }
  };

  const onMove = (e: PointerEvent<SVGSVGElement>) => {
    const p = point(e);
    setCursor(p);
    const d = drag.current;
    if (!d) return;
    if (d.kind === "pan") setPan({ x: e.clientX - d.start[0], y: e.clientY - d.start[1] });
    else if (d.kind === "box") setLiveBox(frameFrom(d.start, p));
    else
      setLiveStroke((s) => {
        if (!s) return s;
        const prev = s[s.length - 1]!;
        return Math.hypot(p[0] - prev[0], p[1] - prev[1]) < 1.5 ? s : [...s, p];
      });
  };

  const onUp = () => {
    const d = drag.current;
    drag.current = null;
    if (!d) return;
    if (d.kind === "box" && liveBox) {
      if (liveBox.width >= 2 && liveBox.height >= 2) add({ op: "box", ...liveBox });
      setLiveBox(null);
    } else if (d.kind === "stroke" && liveStroke) {
      add({
        op: "brush",
        mode: tool === "erase" ? "erase" : "add",
        width: brush,
        points: liveStroke.slice(0, 5000),
      });
      setLiveStroke(null);
    }
  };

  const finish = async (confirm: boolean) => {
    setSaving(true);
    setError(null);
    try {
      let version = baseVersion;
      if (ops.length > 0) {
        const saved = await api.saveMaskEdit(itemId, baseVersion, ops, photoId);
        if (saved.status !== "ok") throw new Error(saved.failure_reason ?? "the edit failed");
        version = saved.version;
      }
      if (confirm && version !== null) await api.confirmMask(itemId, version, photoId);
      onDone();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setSaving(false);
    }
  };

  const empty = preview.pixels === 0 || (preview.url === null && ops.length === 0);
  const hint = TOOLS.find(([t]) => t === tool)?.[3];
  const lastBox = [...live].reverse().find((o) => o.op === "box") as Frame | undefined;
  const clicks = live.filter((o) => o.op === "click") as Array<
    Extract<MaskEditOp, { op: "click" }>
  >;
  const marker = Math.max(4, Math.min(width, height) / 90) / zoom;

  return (
    <div className="flex flex-col gap-5" aria-label="Garment isolation editor">
      <div className="flex flex-wrap items-end justify-between gap-x-10 gap-y-4 border-b border-bone pb-4">
        <div role="radiogroup" aria-label="Tool" className="flex flex-wrap gap-x-5 gap-y-2">
          {TOOLS.map(([t, label, key, tip]) => (
            <button
              key={t}
              type="button"
              role="radio"
              aria-checked={tool === t}
              title={`${tip} (${key})`}
              onClick={() => setTool(t)}
              className={`label ${tool === t ? "text-black underline decoration-oxblood decoration-2 underline-offset-[6px]" : "text-taupe hover:text-espresso"}`}
            >
              {label} <span className="font-mono text-taupe">{key}</span>
            </button>
          ))}
        </div>
        <label className="flex items-center gap-3">
          <span className="label text-taupe">Brush</span>
          <input
            type="range"
            min={2}
            max={200}
            value={brush}
            onChange={(e) => setBrush(Number(e.target.value))}
            className="accent-oxblood"
            aria-label="Brush size in pixels"
          />
          <span className="w-14 font-mono text-label text-espresso">{brush} px</span>
        </label>
        <div className="flex items-center gap-5">
          <Button variant="text" disabled={!ops.length} onClick={() => setHistory(undo)}>
            Undo
          </Button>
          <Button variant="text" disabled={!history.undone.length} onClick={() => setHistory(redo)}>
            Redo
          </Button>
          <Button
            variant="text"
            disabled={live.length === 0 && preview.url === null}
            onClick={() => add({ op: "reset" })}
          >
            Reset
          </Button>
        </div>
      </div>

      <div className="flex flex-wrap items-baseline justify-between gap-4">
        <p className="font-mono text-label text-taupe">{hint}.</p>
        <div className="flex items-center gap-6">
          <div className="flex gap-4" role="group" aria-label="Preview">
            {VIEWS.map(([v, label]) => (
              <button
                key={v}
                type="button"
                aria-pressed={view === v}
                onClick={() => setView(v)}
                className={`label ${view === v ? "text-black underline decoration-oxblood decoration-2 underline-offset-[6px]" : "text-taupe hover:text-espresso"}`}
              >
                {label}
              </button>
            ))}
          </div>
          <div className="flex items-center gap-3" role="group" aria-label="Zoom">
            <button
              type="button"
              className="label text-espresso"
              aria-label="Zoom out"
              onClick={() => zoomAt(zoom / 1.5)}
            >
              −
            </button>
            <span className="w-12 text-center font-mono text-label text-espresso">
              {Math.round(zoom * 100)} %
            </span>
            <button
              type="button"
              className="label text-espresso"
              aria-label="Zoom in"
              onClick={() => zoomAt(zoom * 1.5)}
            >
              +
            </button>
            <button
              type="button"
              className="label text-taupe hover:text-espresso"
              onClick={() => zoomAt(1)}
            >
              Fit
            </button>
          </div>
        </div>
      </div>

      <div
        ref={viewport}
        className="relative overflow-hidden bg-ivory-deep"
        style={{ height: "min(78vh, 900px)" }}
        data-testid="editor-viewport"
      >
        <div
          className="absolute left-1/2 top-0 h-full"
          style={{
            width: `min(100%, calc(min(78vh, 900px) * ${width / height}))`,
            transform: "translateX(-50%)",
          }}
        >
          <div
            className="relative"
            style={{
              transform: `translate(${pan.x}px, ${pan.y}px) scale(${zoom})`,
              transformOrigin: "0 0",
            }}
          >
            {view === "mask" ? (
              preview.url ? (
                <img
                  src={preview.url}
                  alt="Mask: white is garment"
                  className="block w-full select-none"
                  draggable={false}
                />
              ) : (
                <div className="w-full bg-black" style={{ aspectRatio: `${width} / ${height}` }} />
              )
            ) : view === "isolated" ? (
              <div
                className="w-full"
                style={{
                  aspectRatio: `${width} / ${height}`,
                  backgroundImage: `repeating-conic-gradient(${palette.ivory} 0 25%, ${palette.bone} 0 50%)`,
                  backgroundSize: "24px 24px",
                }}
              >
                {preview.url && (
                  <img
                    src={imageSrc}
                    alt={`Isolated garment, specimen ${catalogueNumber}`}
                    className="block w-full select-none"
                    style={maskStyle(preview.url)}
                    draggable={false}
                  />
                )}
              </div>
            ) : (
              <>
                <img
                  src={imageSrc}
                  alt={`Photograph of specimen ${catalogueNumber}`}
                  className="block w-full select-none"
                  draggable={false}
                />
                {view === "selection" && preview.url && (
                  <div
                    data-testid="outside-wash"
                    className="pointer-events-none absolute inset-0"
                    style={{
                      background: palette.ivory,
                      opacity: 0.62,
                      ...outsideStyle(preview.url),
                    }}
                  />
                )}
                {view === "selection" && preview.url && (
                  <div
                    data-testid="selection-tint"
                    className="pointer-events-none absolute inset-0"
                    style={{
                      background: palette.oxblood,
                      opacity: 0.28,
                      ...maskStyle(preview.url),
                    }}
                  />
                )}
              </>
            )}
            <svg
              ref={stage}
              data-testid="mask-editor-stage"
              viewBox={`0 0 ${width} ${height}`}
              className="absolute inset-0 h-full w-full touch-none"
              style={{
                cursor: panning
                  ? drag.current?.kind === "pan"
                    ? "grabbing"
                    : "grab"
                  : tool === "brush" || tool === "erase"
                    ? "none"
                    : "crosshair",
              }}
              onPointerDown={onDown}
              onPointerMove={onMove}
              onPointerUp={onUp}
              onPointerLeave={() => {
                setCursor(null);
                onUp();
              }}
            >
              {lastBox && !liveBox && (
                <rect
                  {...lastBox}
                  fill="none"
                  stroke={palette.black}
                  strokeWidth={1.5}
                  vectorEffect="non-scaling-stroke"
                  strokeDasharray="8 4"
                />
              )}
              {liveBox && (
                <rect
                  data-testid="frame"
                  {...liveBox}
                  fill="none"
                  stroke={palette.oxblood}
                  strokeWidth={1.5}
                  vectorEffect="non-scaling-stroke"
                  strokeDasharray="8 4"
                />
              )}
              {liveStroke && (
                <polyline
                  data-testid="live-stroke"
                  points={liveStroke.map((p) => p.join(",")).join(" ")}
                  fill="none"
                  stroke={tool === "erase" ? palette.ivory : palette.oxblood}
                  strokeOpacity={0.6}
                  strokeWidth={brush}
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
              )}
              {clicks.map((c, i) => (
                <circle
                  key={i}
                  data-testid={`click-${c.mode}`}
                  cx={c.x}
                  cy={c.y}
                  r={marker}
                  fill={c.mode === "include" ? palette.oxblood : palette.ivory}
                  stroke={palette.black}
                  strokeWidth={1.5}
                  vectorEffect="non-scaling-stroke"
                />
              ))}
              {cursor && (tool === "brush" || tool === "erase") && !panning && (
                <circle
                  cx={cursor[0]}
                  cy={cursor[1]}
                  r={brush / 2}
                  fill="none"
                  stroke={tool === "erase" ? palette.black : palette.oxblood}
                  strokeWidth={1}
                  vectorEffect="non-scaling-stroke"
                />
              )}
            </svg>
          </div>
        </div>
        {computing && (
          <p
            className="label absolute right-4 top-3 bg-ivory px-2 py-1 text-espresso"
            aria-live="polite"
          >
            Computing mask…
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-baseline justify-between gap-x-8 gap-y-2 font-mono text-label text-taupe">
        <span aria-live="polite" data-testid="editor-summary">
          {preview.pixels == null
            ? preview.url
              ? "starting from the current mask"
              : "no selection yet"
            : `${preview.pixels.toLocaleString("en-GB")} px selected · ${pct(preview.coverage ?? 0)} of the photo`}
          {" · "}
          {n.box ? "frame · " : ""}
          {n.include} include · {n.exclude} exclude · {n.brush} brush · {n.erase} erase
        </span>
        <span>
          segmentation.interactive · starts from{" "}
          {baseVersion ? `version ${baseVersion}` : "an empty mask"}
        </span>
      </div>

      {error && (
        <p
          role="alert"
          className="border-l-2 border-oxblood pl-4 font-mono text-label text-oxblood"
        >
          {error}
        </p>
      )}

      <div className="flex flex-wrap items-center gap-6 border-t border-bone pt-5">
        <Button disabled={saving || computing || empty || !!error} onClick={() => finish(true)}>
          {saving ? "Saving…" : "Confirm and save"}
        </Button>
        <Button
          variant="text"
          disabled={saving || computing || empty || !!error || ops.length === 0}
          onClick={() => finish(false)}
        >
          Save without confirming
        </Button>
        <Button variant="text" onClick={onCancel} disabled={saving}>
          Cancel
        </Button>
        <p className="max-w-prose text-caption text-espresso">
          Confirm only when the selection holds this garment and nothing else: no skin, wall,
          furniture or other clothing. Only confirmed pixels are measured.
        </p>
      </div>
    </div>
  );
}
