// The parity check in a real browser, through the worker the app uses. The cases and the
// server's results are served at /engine-parity/ by scripts/engine-parity-browser.mjs.
import { EngineClient, type StartStage } from "./client";
import { compare, type Comparison } from "./compare";

declare global {
  interface Window {
    parity?: Comparison & { error?: string; seconds?: number; startSeconds?: number };
  }
}

const status = document.getElementById("status")!;

async function run(): Promise<void> {
  const t0 = performance.now();
  const engine = new EngineClient((s: StartStage) => (status.textContent = `starting: ${s}`), {
    base: "/",
  });
  await engine.ready;
  const startSeconds = (performance.now() - t0) / 1000;
  status.textContent = "running";
  const cases = (await (await fetch("/engine-parity/cases.json")).json()) as { name: string }[];
  const expected: unknown = await (await fetch("/engine-parity/expected.json")).json();
  const files = await Promise.all(
    cases.map(
      async (c) => new Uint8Array(await (await fetch(`/engine-parity/${c.name}`)).arrayBuffer()),
    ),
  );
  const got = await engine.call("parity", {
    cases: cases.map((c, i) => ({ ...c, data: files[i]! })),
  });
  window.parity = {
    ...compare(expected, got),
    seconds: (performance.now() - t0) / 1000,
    startSeconds,
  };
  status.textContent = "done";
}

run().catch((err: unknown) => {
  window.parity = {
    differences: [],
    rounding: 0,
    largestRelative: 0,
    lastDigit: 0,
    compared: 0,
    error: String(err),
  };
  status.textContent = "failed";
});
