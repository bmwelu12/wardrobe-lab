import { describe, expect, it } from "vitest";
import { mastheadParts } from "./Masthead";

describe("mastheadParts", () => {
  it("claims nothing before the counts are known", () => {
    expect(mastheadParts({ experiment: "001" })).toEqual([
      "Experiment 001",
      "Findings not yet computed",
    ]);
  });

  it("states the real counts", () => {
    expect(mastheadParts({ experiment: "001", specimens: 7, measured: 5 })).toEqual([
      "Experiment 001",
      "n = 7 specimens",
      "5 colour-measured",
      "Findings not yet computed",
    ]);
    expect(
      mastheadParts({ experiment: "001", specimens: 1, measured: 0, findingsVersion: "1.0.0" }),
    ).toEqual(["Experiment 001", "n = 1 specimen", "0 colour-measured", "Findings v1.0.0"]);
  });
});
