/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The app is served on loopback only and talks to the API through a proxy,
// so photographs never leave this machine.
export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/api": "http://127.0.0.1:8000" },
  },
  preview: { host: "127.0.0.1" },
  // The browser engine (src/engine): Pyodide loads its runtime from public/engine itself,
  // so it must not be pre-bundled; the worker is an ES module.
  optimizeDeps: { exclude: ["pyodide"] },
  worker: { format: "es" },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
