import { Outlet, Route, Routes } from "react-router-dom";
import { useApiStatus } from "./api/useApiStatus";
import { Masthead, Nav, Rule } from "./design";
import { sections } from "./pages/navigation";
import { ArchivePage } from "./pages/archive/ArchivePage";
import { Placeholder } from "./pages/Placeholder";
import { SpecimenPage } from "./pages/specimen/SpecimenPage";
import { StyleSheet } from "./pages/StyleSheet";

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

function Layout() {
  return (
    <div className="mx-auto max-w-page px-6 md:px-16">
      <Masthead experiment="001" />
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
        {sections
          .filter((s) => s.milestone)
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
