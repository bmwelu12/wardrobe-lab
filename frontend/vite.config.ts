/// <reference types="vitest/config" />
import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The app is served on loopback only and talks to the API through a proxy,
// so photographs never leave this machine. `make preview` points the proxy at a
// separate, read-only API on sample data (WARDROBE_LAB_API); the default is the
// normal local API.
// (No @types/node in this project: read the variable without the Node typings.)
const env = (globalThis as { process?: { env: Record<string, string | undefined> } }).process?.env;
const api = env?.WARDROBE_LAB_API ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    host: "127.0.0.1",
    port: 5173,
    strictPort: true,
    proxy: { "/api": api },
  },
  preview: { host: "127.0.0.1", strictPort: true, proxy: { "/api": api } },
  test: {
    environment: "jsdom",
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
