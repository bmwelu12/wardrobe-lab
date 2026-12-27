import { NavLink, Outlet, Route, Routes, useLocation } from "react-router-dom";
import { useEffect, useState } from "react";
import { api, LAB_CHANGED } from "./api/client";
import { useAsync } from "./api/useAsync";
import { useApiStatus } from "./api/useApiStatus";
import { Masthead, Rule } from "./design";
import { AnalyseStep } from "./pages/guide/AnalyseStep";
import { DiscoverStep } from "./pages/guide/DiscoverStep";
import { GuideHome } from "./pages/guide/GuideHome";
import { StepNav } from "./pages/guide/steps";
import { StyleStep } from "./pages/guide/StyleStep";
import { UploadStep } from "./pages/guide/UploadStep";
import { sections } from "./pages/navigation";
import { ArchivePage } from "./pages/archive/ArchivePage";
import { MethodsPage } from "./pages/methods/MethodsPage";
import { OutfitsPage } from "./pages/outfits/OutfitsPage";
import { RulesPage } from "./pages/outfits/RulesPage";
import { SessionsPage } from "./pages/sessions/SessionsPage";
import { Placeholder } from "./pages/Placeholder";
import { experimentRoutes } from "./experiments";
import { useWebEngine } from "./web/boot";
import { DataPage, storageText } from "./web/DataPage";
import { WEB } from "./web/mode";

/** Sections with a real page; the rest show their milestone. */
const BUILT = new Set([
  "/archive",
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
        ? `API 127.0.0.1 · connected · ${status.health.version}`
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

/** The web app's own links: the rules, the visitor's data, the methods. */
function WebNav() {
  const links = [
    { to: "/", label: "Overview", end: true },
    { to: "/outfits/rules", label: "Your rules" },
    { to: "/data", label: "Your data" },
    { to: "/methods", label: "Methods" },
  ];
  return (
    <nav aria-label="The Lab" className="mt-4 flex flex-wrap items-baseline gap-x-5 gap-y-1">
      {links.map((l) => (
        <NavLink
          key={l.to}
          to={l.to}
          end={l.end}
          className={({ isActive }) =>
            `font-mono text-label transition-colors hover:text-oxblood ${
              isActive
                ? "text-black underline decoration-oxblood underline-offset-4"
                : "text-espresso"
            }`
          }
        >
          {l.label}
        </NavLink>
      ))}
    </nav>
  );
}

function StorageStatusLine() {
  const engine = useWebEngine();
  return (
    <p className="label text-taupe" role="status">
      {`Engine ${engine?.version ?? ""} · in this browser · ${storageText(engine?.storage?.state)}`}
    </p>
  );
}

/** The full laboratory, for when the guided steps are not enough. */
function LabNav() {
  return (
    <nav aria-label="Sections" className="mt-4 flex flex-wrap items-baseline gap-x-5 gap-y-1">
      <NavLink to="/" end className="label text-taupe hover:text-oxblood">
        Overview
      </NavLink>
      <span className="label text-taupe" aria-hidden="true">
        ·
      </span>
      <span className="label text-taupe">The lab (advanced):</span>
      {sections.map((s) => (
        <NavLink
          key={s.to}
          to={s.to}
          className={({ isActive }) =>
            `font-mono text-label transition-colors hover:text-oxblood ${
              isActive
                ? "text-black underline decoration-oxblood underline-offset-4"
                : "text-espresso"
            }`
          }
        >
          {s.label}
        </NavLink>
      ))}
    </nav>
  );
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
      <StepNav />
      {WEB ? <WebNav /> : <LabNav />}
      <Rule className="mt-4" />
      <main>
        <Outlet />
      </main>
      <footer className="flex flex-wrap justify-between gap-4 border-t border-black py-6">
        <p className="label text-taupe">
          {WEB
            ? "The Wardrobe Lab · photographs stay in this browser, never uploaded"
            : "The Wardrobe Lab · photographs stay on this machine"}
        </p>
        {WEB ? <StorageStatusLine /> : <ApiStatusLine />}
      </footer>
    </div>
  );
}

/** The web app: the four steps, a piece's page, the rules, the visitor's data, methods. */
function WebApp() {
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<GuideHome />} />
        <Route path="/upload" element={<UploadStep />} />
        <Route path="/analyse" element={<AnalyseStep />} />
        <Route path="/discover" element={<DiscoverStep />} />
        <Route path="/style" element={<StyleStep />} />
        <Route path="/specimens/:id" element={<SpecimenPage />} />
        <Route path="/outfits/rules" element={<RulesPage />} />
        <Route path="/methods" element={<MethodsPage />} />
        <Route path="/data" element={<DataPage />} />
        <Route path="*" element={<GuideHome />} />
      </Route>
    </Routes>
  );
}

export function App() {
  if (WEB) return <WebApp />;
  return (
    <Routes>
      <Route element={<Layout />}>
        <Route path="/" element={<GuideHome />} />
        <Route path="/upload" element={<UploadStep />} />
        <Route path="/analyse" element={<AnalyseStep />} />
        <Route path="/discover" element={<DiscoverStep />} />
        <Route path="/style" element={<StyleStep />} />
        <Route path="/archive" element={<ArchivePage />} />
        <Route path="/specimens" element={<ArchivePage key="index" initialView="index" />} />
        <Route path="/specimens/:id" element={<SpecimenPage />} />
        <Route path="/style-sheet" element={<StyleSheet />} />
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
