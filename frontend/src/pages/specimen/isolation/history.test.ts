import { describe, expect, it } from "vitest";
import type { MaskEditOp } from "../../../api/client";
import { counts, effective, emptyHistory, push, redo, undo } from "./history";

const inc: MaskEditOp = { op: "click", mode: "include", x: 1, y: 2 };
const exc: MaskEditOp = { op: "click", mode: "exclude", x: 3, y: 4 };
const brush: MaskEditOp = { op: "brush", mode: "add", width: 10, points: [[1, 1]] };

describe("editor history", () => {
  it("undoes and redoes in order, and a new operation clears redo", () => {
    let h = push(push(emptyHistory, inc), exc);
    h = undo(h);
    expect(h.ops).toEqual([inc]);
    expect(h.undone).toEqual([exc]);
    h = redo(h);
    expect(h.ops).toEqual([inc, exc]);
    h = push(undo(h), brush);
    expect(h).toEqual({ ops: [inc, brush], undone: [] });
    expect(undo(emptyHistory)).toBe(emptyHistory);
    expect(redo(emptyHistory)).toBe(emptyHistory);
  });

  it("counts only what follows the last reset, and reset can be undone", () => {
    const h = push(push(push(emptyHistory, inc), { op: "reset" }), brush);
    expect(effective(h.ops)).toEqual([{ op: "reset" }, brush]);
    expect(counts(h.ops)).toMatchObject({ include: 0, brush: 1 });
    const back = undo(undo(h));
    expect(counts(back.ops)).toMatchObject({ include: 1, brush: 0 });
  });
});
