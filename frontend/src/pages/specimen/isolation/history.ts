import type { MaskEditOp } from "../../../api/client";

/** The editor's operations with undo and redo. Every operation is kept, in order, and
 * sent whole to the API: the mask is always recomputed from the base version and the
 * list, so undo is exact. */
export interface History {
  ops: MaskEditOp[];
  undone: MaskEditOp[];
}

export const emptyHistory: History = { ops: [], undone: [] };

export function push(h: History, op: MaskEditOp): History {
  return { ops: [...h.ops, op], undone: [] };
}

export function undo(h: History): History {
  const last = h.ops[h.ops.length - 1];
  return last ? { ops: h.ops.slice(0, -1), undone: [last, ...h.undone] } : h;
}

export function redo(h: History): History {
  const [next, ...rest] = h.undone;
  return next ? { ops: [...h.ops, next], undone: rest } : h;
}

/** Operations that still count: everything after the last reset (included). */
export function effective(ops: MaskEditOp[]): MaskEditOp[] {
  const i = ops.map((o) => o.op).lastIndexOf("reset");
  return i < 0 ? ops : ops.slice(i);
}

export function counts(ops: MaskEditOp[]) {
  const live = effective(ops);
  return {
    include: live.filter((o) => o.op === "click" && o.mode === "include").length,
    exclude: live.filter((o) => o.op === "click" && o.mode === "exclude").length,
    brush: live.filter((o) => o.op === "brush" && o.mode === "add").length,
    erase: live.filter((o) => o.op === "brush" && o.mode === "erase").length,
    box: live.some((o) => o.op === "box"),
  };
}
