import { describe, expect, it } from "vitest";
import { mastheadParts } from "./Masthead";

describe("mastheadParts", () => {
  it("claims nothing before the counts and the status are known", () => {
    expect(mastheadParts({ experiment: "001" })).toEqual(["Experiment 001"]);
  });

  it("states the real counts and the findings status", () => {
    expect(
      mastheadParts({
        experiment: "001",
        specimens: 7,
        measured: 5,
        findings: { state: "not_computed", version: null },
      }),
    ).toEqual([
      "Experiment 001",
      "n = 7 specimens",
      "5 colour-measured",
      "Findings not yet computed",
    ]);
    expect(
      mastheadParts({
        experiment: "001",
        specimens: 1,
        measured: 0,
        findings: { state: "outdated", version: "1.1.0" },
      }),
    ).toEqual([
      "Experiment 001",
      "n = 1 specimen",
      "0 colour-measured",
      "Findings v1.1.0 · outdated",
    ]);
  });

  it("names every state", () => {
    const text = (state: "computing" | "complete" | "incomplete" | "failed") =>
      mastheadParts({ experiment: "001", findings: { state, version: "1.1.0" } })[1];
    expect(text("complete")).toBe("Findings v1.1.0 · complete");
    expect(text("incomplete")).toBe("Findings v1.1.0 · incomplete");
    expect(text("computing")).toBe("Findings computing");
    expect(text("failed")).toBe("Findings failed");
  });
});
