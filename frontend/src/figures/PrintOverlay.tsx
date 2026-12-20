import { useId } from "react";
import { palette } from "../design/tokens";

export type OverlayMode = "photo" | "edges" | "layer" | "motifs";

export interface PatchRect {
  x: number;
  y: number;
  side: number;
}

/**
 * The isolated item with one measured layer drawn over it, in working-image pixels:
 * the Canny edge map, the print layer (every pixel not in the ground colour), or the
 * motifs (circles of equal area at each component's centroid).
 */
export function PrintOverlay({
  cutout,
  width,
  height,
  edges,
  layer,
  motifs,
  patch,
  mode,
  title,
}: {
  cutout: string;
  width: number;
  height: number;
  edges: string | null;
  layer: string | null;
  /** [x, y, area] in working pixels. */
  motifs: number[][];
  patch?: PatchRect | null;
  mode: OverlayMode;
  title: string;
}) {
  const id = useId().replace(/:/g, "");
  const overlayUrl = mode === "edges" ? edges : mode === "layer" ? layer : null;
  return (
    <svg
      viewBox={`0 0 ${width} ${height}`}
      className="h-auto w-full"
      role="img"
      aria-label={title}
      data-mode={mode}
    >
      <image href={cutout} width={width} height={height} opacity={mode === "photo" ? 1 : 0.3} />
      {overlayUrl && (
        <>
          <mask id={`m${id}`}>
            <image href={overlayUrl} width={width} height={height} />
          </mask>
          <rect
            width={width}
            height={height}
            fill={mode === "edges" ? palette.oxblood : palette.black}
            fillOpacity={mode === "layer" ? 0.85 : 1}
            mask={`url(#m${id})`}
            data-testid={`overlay-${mode}`}
          />
        </>
      )}
      {mode === "motifs" &&
        motifs.map(([x, y, area], i) => (
          <circle
            key={i}
            cx={x}
            cy={y}
            r={Math.sqrt(area! / Math.PI)}
            fill="none"
            stroke={palette.oxblood}
            strokeWidth={Math.max(1.5, width / 500)}
            data-testid="motif"
          />
        ))}
      {patch && mode !== "photo" && (
        <rect
          x={patch.x}
          y={patch.y}
          width={patch.side}
          height={patch.side}
          fill="none"
          stroke={palette.black}
          strokeWidth={Math.max(1.5, width / 500)}
          strokeDasharray={`${width / 120} ${width / 160}`}
        />
      )}
    </svg>
  );
}
