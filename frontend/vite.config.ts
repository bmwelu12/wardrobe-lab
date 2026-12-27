/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The local app is served on loopback only and talks to the API through a proxy, so
// photographs never leave this machine. The web app (`--mode web`) has no API to proxy
// to: its service worker answers /api/... with the local API running in the browser.
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: mode === "web" ? 5174 : 5173,
    strictPort: true,
    proxy: mode === "web" ? undefined : { "/api": "http://127.0.0.1:8000" },
  },
  preview: { host: "127.0.0.1", port: mode === "web" ? 4174 : 4173 },
  build: { outDir: mode === "web" ? "dist-web" : "dist" },
  // The browser engine (src/engine): Pyodide loads its runtime from public/engine itself,
  // so it must not be pre-bundled; the worker is an ES module.
  optimizeDeps: { exclude: ["pyodide"] },
  worker: { format: "es" },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
}));
