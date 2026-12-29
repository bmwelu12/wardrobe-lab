// Start the web app: one tab at a time, the service worker that answers /api/..., and the
// engine worker running the local API on this browser's storage. Shows each stage until
// the API answers, then the app.
import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { EngineClient, type StartStage } from "../engine/client";
import type { DataOp, HttpRequest, Saving } from "../engine/protocol";

export interface WebEngine {
  version: string;
  storage: { state: Saving; message?: string } | null;
  data(op: DataOp, body?: Uint8Array): Promise<Uint8Array | undefined>;
}

const Context = createContext<WebEngine | null>(null);

/** The running engine (null outside the web app). */
export function useWebEngine(): WebEngine | null {
  return useContext(Context);
}

type Boot =
  | { state: "starting"; stage: StartStage | "worker" | "lock" }
  | { state: "elsewhere" }
  | { state: "unsupported"; missing: string[] }
  | { state: "failed"; message: string }
  | { state: "ready"; engine: EngineClient; version: string };

const STAGES: Array<[StartStage | "worker" | "lock", string]> = [
  ["lock", "Checking this is the only open tab"],
  ["worker", "Preparing this tab to answer the Lab’s requests"],
  ["download", "Loading the analysis engine (about 48 MB the first time, then from the cache)"],
  ["runtime", "Starting Python"],
  ["packages", "Loading NumPy, OpenCV, scikit-learn and the rest"],
  ["engine", "Loading the Lab’s own code"],
  ["storage", "Opening your wardrobe in this browser’s storage"],
];

function missingFeatures(): string[] {
  const missing: string[] = [];
  if (!("serviceWorker" in navigator)) missing.push("service workers");
  if (typeof indexedDB === "undefined") missing.push("IndexedDB storage");
  if (typeof WebAssembly === "undefined") missing.push("WebAssembly");
  if (!("locks" in navigator)) missing.push("Web Locks");
  if (!window.isSecureContext) missing.push("a secure (https) connection");
  return missing;
}

/** Hold the lock for as long as the tab is open; false if another tab holds it. */
function holdTabLock(): Promise<boolean> {
  return new Promise((resolve) => {
    void navigator.locks.request("wardrobe-lab", { ifAvailable: true }, async (lock) => {
      resolve(lock !== null);
      if (lock) await new Promise(() => {});
    });
  });
}

async function controlled(): Promise<void> {
  const base = import.meta.env.BASE_URL;
  await navigator.serviceWorker.register(`${base}api-sw.js`, { scope: base });
  await navigator.serviceWorker.ready;
  if (navigator.serviceWorker.controller) return;
  await new Promise<void>((resolve) =>
    navigator.serviceWorker.addEventListener("controllerchange", () => resolve(), { once: true }),
  );
}

/** Rendered outside React's StrictMode (main.tsx): its start-up runs exactly once, so one
 *  engine is loaded and the tab lock is taken once. */
export function WebBoot({ children }: { children: ReactNode }) {
  const [boot, setBoot] = useState<Boot>({ state: "starting", stage: "lock" });
  const [storage, setStorage] = useState<WebEngine["storage"]>(null);

  useEffect(() => {
    let engine: EngineClient | undefined;
    let cancelled = false;
    const relay = (e: MessageEvent<{ kind?: string; request?: HttpRequest }>) => {
      if (e.data?.kind === "wardrobe-lab-api" && e.data.request && engine)
        engine.forward(e.data.request, e.ports[0]!);
    };
    void (async () => {
      const missing = missingFeatures();
      if (missing.length) return setBoot({ state: "unsupported", missing });
      if (!(await holdTabLock())) return setBoot({ state: "elsewhere" });
      if (cancelled) return;
      setBoot({ state: "starting", stage: "worker" });
      engine = new EngineClient((stage) => !cancelled && setBoot({ state: "starting", stage }), {
        api: true,
        onStorage: (state, message) => setStorage({ state, message }),
      });
      navigator.serviceWorker.addEventListener("message", relay);
      await controlled();
      void navigator.storage?.persist?.();
      const version = await engine.ready;
      if (!cancelled) setBoot({ state: "ready", engine, version });
    })().catch((err: unknown) => !cancelled && setBoot({ state: "failed", message: String(err) }));
    return () => {
      cancelled = true;
      navigator.serviceWorker.removeEventListener("message", relay);
      engine?.terminate();
    };
  }, []);

  if (boot.state === "ready")
    return (
      <Context.Provider
        value={{
          version: boot.version,
          storage,
          data: (op, body) => boot.engine.data(op, body),
        }}
      >
        {children}
      </Context.Provider>
    );
  return <BootScreen boot={boot} />;
}

function BootScreen({ boot }: { boot: Exclude<Boot, { state: "ready" }> }) {
  return (
    <main className="mx-auto flex min-h-screen max-w-measure flex-col justify-center gap-8 px-6 py-16">
      <header className="flex flex-col gap-2">
        <p className="label text-taupe">The Wardrobe Lab · Experiment 001</p>
        <h1 className="font-display text-h2 italic leading-none text-black">
          Can you quantify an obsession?
        </h1>
      </header>
      {boot.state === "starting" && (
        <ol className="flex flex-col gap-2" aria-live="polite">
          {STAGES.map(([key, label], i) => {
            const at = STAGES.findIndex(([k]) => k === boot.stage);
            const state = i < at ? "done" : i === at ? "now" : "later";
            return (
              <li
                key={key}
                aria-current={state === "now" ? "step" : undefined}
                className={`font-mono text-label ${
                  state === "now" ? "text-black" : state === "done" ? "text-taupe" : "text-bone"
                }`}
              >
                {String(i + 1).padStart(2, "0")} · {label}
                {state === "done" ? " · done" : state === "now" ? " …" : ""}
              </li>
            );
          })}
        </ol>
      )}
      {boot.state === "elsewhere" && (
        <p role="alert" className="font-serif text-body text-black">
          The Lab is already open in another tab of this browser. Use that tab, or close it and
          reload this one: two tabs writing to the same wardrobe could lose changes.
        </p>
      )}
      {boot.state === "unsupported" && (
        <p role="alert" className="font-serif text-body text-black">
          This browser cannot run the Lab: it lacks {boot.missing.join(", ")}. A recent Chrome,
          Edge, Firefox or Safari can.
        </p>
      )}
      {boot.state === "failed" && (
        <div role="alert" className="flex flex-col gap-2">
          <p className="font-serif text-body text-black">The analysis engine could not start.</p>
          <p className="font-mono text-label text-oxblood">{boot.message}</p>
        </div>
      )}
      <p className="max-w-measure font-serif text-body text-espresso">
        Everything runs in this browser. Your photographs, measurements and rules are kept in its
        own storage on this device and are never uploaded.
      </p>
    </main>
  );
}
