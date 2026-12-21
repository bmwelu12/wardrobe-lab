import { interpolateRgb } from "d3";
import { palette } from "../design/tokens";
import { useWidth } from "./useWidth";

export interface MatrixProps {
  labels: string[];
  /** Row/column order (indices into labels and matrix). */
  order: number[];
  matrix: number[][];
  /** Pairs flagged as near-duplicates, as "i-j" keys with i < j. */
  flagged: Set<string>;
  onSelect?: (i: number, j: number) => void;
  title: string;
}

/** Ivory (0) to espresso (1): a monochrome scale (DESIGN.md). */
export const cellColour = interpolateRgb(palette.ivory, palette.espresso);
/** matrix[i][j], 0 where absent (the matrix is always square). */
export const at = (m: number[][], i: number, j: number) => m[i]?.[j] ?? 0;
export const pairKey = (i: number, j: number) => (i < j ? `${i}-${j}` : `${j}-${i}`);

export function SimilarityMatrix({ labels, order, matrix, flagged, onSelect, title }: MatrixProps) {
  const [ref, width] = useWidth<HTMLDivElement>(640);
  const n = order.length;
  const gutter = 64;
  const cell = Math.max(6, Math.min(48, Math.floor((Math.min(width, 900) - gutter) / n)));
  const size = gutter + cell * n;
  const showLabels = cell >= 14;
  return (
    <div ref={ref} className="overflow-x-auto">
      {/* With clickable cells it is a group of buttons; role="img" would hide them. */}
      <svg
        viewBox={`0 0 ${size} ${size}`}
        width={size}
        height={size}
        role={onSelect ? "group" : "img"}
        aria-label={title}
      >
        <title>{title}</title>
        {order.map((i, r) =>
          order.map((j, c) => {
            const v = at(matrix, i, j);
            const self = i === j;
            const flag = !self && flagged.has(pairKey(i, j));
            return (
              <rect
                key={`${i}-${j}`}
                data-testid={self ? undefined : `cell-${i}-${j}`}
                x={gutter + c * cell}
                y={gutter + r * cell}
                width={cell - 1}
                height={cell - 1}
                fill={self ? palette.bone : cellColour(v)}
                stroke={flag ? palette.oxblood : "none"}
                strokeWidth={flag ? 2 : 0}
                role={self || !onSelect ? undefined : "button"}
                tabIndex={self || !onSelect ? undefined : 0}
                aria-label={self ? undefined : `${labels[i]} and ${labels[j]}: ${v.toFixed(2)}`}
                style={{ cursor: self || !onSelect ? "default" : "pointer" }}
                onClick={self || !onSelect ? undefined : () => onSelect(i, j)}
                onKeyDown={
                  self || !onSelect
                    ? undefined
                    : (e) => {
                        if (e.key === "Enter" || e.key === " ") {
                          e.preventDefault();
                          onSelect(i, j);
                        }
                      }
                }
              >
                <title>{self ? labels[i] : `${labels[i]} · ${labels[j]} · ${v.toFixed(2)}`}</title>
              </rect>
            );
          }),
        )}
        {showLabels &&
          order.map((i, k) => (
            <g key={`l${i}`} className="font-mono" fontSize={10} fill={palette.taupe}>
              <text x={gutter - 6} y={gutter + k * cell + cell / 2 + 3} textAnchor="end">
                {labels[i]}
              </text>
              <text
                transform={`translate(${gutter + k * cell + cell / 2 + 3},${gutter - 6}) rotate(-90)`}
              >
                {labels[i]}
              </text>
            </g>
          ))}
      </svg>
    </div>
  );
}
