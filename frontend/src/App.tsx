import { Outlet, Route, Routes, useLocation } from "react-router-dom";
import { useEffect, useState } from "react";
import { api, LAB_CHANGED } from "./api/client";
import { useAsync } from "./api/useAsync";
import { useApiStatus } from "./api/useApiStatus";
import { Masthead, Nav, Rule } from "./design";
import { sections } from "./pages/navigation";
import { ArchivePage } from "./pages/archive/ArchivePage";
import { MethodsPage } from "./pages/methods/MethodsPage";
import { OutfitsPage } from "./pages/outfits/OutfitsPage";
import { RulesPage } from "./pages/outfits/RulesPage";
import { SessionsPage } from "./pages/sessions/SessionsPage";
import { Placeholder } from "./pages/Placeholder";
import { experimentRoutes } from "./experiments";

/** Sections with a real page; the rest show their milestone. */
const BUILT = new Set([
  "/",
  "/specimens",
  "/methods",
  "/studio",
  "/similarity",
  "/outfits",
  "/sessions",
  ...experimentRoutes.map((r) => r.path),
]);
import { ComparePage } from "./pages/similarity/ComparePage";
import { SimilarityPage } from "./pages/similarity/SimilarityPage";
import { SpecimenPage } from "./pages/specimen/SpecimenPage";
import { StyleSheet } from "./pages/StyleSheet";
import { StudioPage } from "./pages/studio/StudioPage";

function ApiStatusLine() {
  const status = useApiStatus();
  const text =
    status.state === "checking"
      ? "API · checking"
      : status.state === "connected"
        ? status.health.read_only
          ? `Preview · sample data · read-only · ${status.health.version}`
          : `API 127.0.0.1 · connected · ${status.health.version}`
        : "API · not running (make dev)";
  return (
    <p className="label text-taupe" role="status">
      {text}
    </p>
  );
}

/** Bumps whenever the client changed something (any successful write, or findings that
 * were just computed), so summaries of the collection are read again. */
function useLabChanges(): number {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const bump = () => setTick((t) => t + 1);
    window.addEventListener(LAB_CHANGED, bump);
    return () => window.removeEventListener(LAB_CHANGED, bump);
  }, []);
  return tick;
}

function Layout() {
  // Refreshed on every navigation and after every change, so the counts and the findings
  // status follow uploads, edits, deletions and recomputation. The status comes from the
  // API (GET /experiments/e001/status), the same source the Findings page reads.
  const { pathname } = useLocation();
  const tick = useLabChanges();
  const key = `masthead-${pathname}-${tick}`;
  const [items] = useAsync((s) => api.listItems({}, s), key);
  const [status] = useAsync((s) => api.experimentStatus("e001", s), key);
  const list = items.state === "ready" ? items.data : undefined;
  const st = status.state === "ready" ? status.data : undefined;
  return (
    <div className="mx-auto max-w-page px-6 md:px-16">
      <Masthead
        experiment="001"
        specimens={list?.length}
        measured={list?.filter((i) => i.analysis.colour.state === "ok").length}
        findings={st && { state: st.state, version: st.snapshot_version }}
      />
      <Nav items={sections} />
      <Rule className="mt-4" />
      <main>
        <Outlet />
      </main>
      <footer className="flex flex-wrap justify-between gap-4 border-t border-black py-6">
        <p className="label text-taupe">The Wardrobe Lab · photographs stay on this machine</p>
        <ApiStatusLine />
      </footer>
    </div>
  );
}

export function App() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<ArchivePage />} />
        <Route path="/specimens" element={<ArchivePage key="index" initialView="index" />} />
        <Route path="/specimens/:id" element={<SpecimenPage />} />
        <Route path="/style" element={<StyleSheet />} />
        <Route path="/methods" element={<MethodsPage />} />
        <Route path="/studio" element={<StudioPage />} />
        <Route path="/similarity" element={<SimilarityPage />} />
        <Route path="/similarity/compare/:a/:b" element={<ComparePage />} />
        <Route path="/outfits" element={<OutfitsPage />} />
        <Route path="/outfits/rules" element={<RulesPage />} />
        <Route path="/sessions" element={<SessionsPage />} />
        {experimentRoutes.map(({ path, page: Page }) => (
          <Route key={path} path={path} element={<Page />} />
        ))}
        {sections
          .filter((s) => s.milestone && !BUILT.has(s.to))
          .map((s) => (
            <Route
              key={s.to}
              path={s.to}
              element={<Placeholder title={s.label} milestone={s.milestone!} summary={s.summary} />}
            />
          ))}
      </Route>
    </Routes>
  );
}
