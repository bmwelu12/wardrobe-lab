// The browser engine's parity check, in Node: `npm run engine:parity` (after
// `npm run engine`, and `scripts/engine_parity.py` for the cases). Not part of `npm test`.
import { defineConfig } from "vitest/config";

export default defineConfig({
  test: {
    environment: "node",
    include: ["src/engine/**/*.parity.ts"],
    testTimeout: 30 * 60 * 1000,
    hookTimeout: 5 * 60 * 1000,
  },
});
