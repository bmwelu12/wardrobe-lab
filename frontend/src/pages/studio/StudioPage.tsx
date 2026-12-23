import { useEffect, useState } from "react";
import { api, type Storyboard } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { Button, SectionHeading } from "../../design";
import { loadSceneFonts } from "../../studio/fonts";
import { BoardEditor } from "./BoardEditor";

/** The Experiment 001 storyboard (R8.19), built by the server from what is measured now:
 * opening hook (your footage), collection intro, data collection (your footage), computational
 * analysis, colour extraction, pattern findings, outfit application, closing card. */
export function startDefaultBoard(): Promise<Storyboard> {
  return api.defaultStoryboard("e001");
}

export function StudioPage() {
  const [boards, reload] = useAsync((s) => api.listStoryboards(s), "storyboards");
  const [items] = useAsync((s) => api.listItems({}, s), "studio-items");
  const [templates] = useAsync((s) => api.templates(s), "templates");
  const [mediaTick, setMediaTick] = useState(0);
  const [media] = useAsync((s) => api.listMedia(s), `studio-media-${mediaTick}`);
  const [fontsReady, setFontsReady] = useState(false);
  // ?board=<id> opens that storyboard (the guided Style step links here after saving).
  const [boardId, setBoardId] = useState<number | null>(
    () => Number(new URLSearchParams(window.location.search).get("board")) || null,
  );
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let live = true;
    void loadSceneFonts().finally(() => live && setFontsReady(true));
    return () => {
      live = false;
    };
  }, []);

  const list = boards.state === "ready" ? boards.data : [];
  const current = list.find((b) => b.id === boardId) ?? list[0];

  async function start() {
    setBusy(true);
    setError(null);
    try {
      const b = await startDefaultBoard();
      setBoardId(b.id);
      reload();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="flex flex-col gap-10 py-12">
      <SectionHeading number="S" title="Studio" />
      <p className="max-w-measure text-lead text-espresso">
        Stills and short videos for TikTok and Instagram, built from the stored measurements and
        your own footage. Scenes hold references to results, never copied numbers. A scene whose
        source has changed is marked, and one whose source is gone, or a placeholder still waiting
        for your footage, cannot be exported. Every export carries a sources file listing each
        number shown and where it came from. Video is encoded on this machine.
      </p>
      {(boards.state === "error" || error) && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {error ?? (boards.state === "error" ? boards.error : "")}
        </p>
      )}
      {boards.state === "ready" && !current && (
        <div className="flex flex-col items-start gap-4 border-t border-black pt-6">
          <p className="max-w-measure text-body text-espresso">
            No storyboard yet. The Experiment 001 storyboard runs: opening hook (your footage),
            collection intro, data collection (your footage), computational analysis, colour
            extraction, pattern findings, outfit application and a closing card. Scenes without
            their data yet stay as placeholders until it exists. Every scene can be edited,
            reordered or removed.
          </p>
          <Button onClick={() => void start()} disabled={busy}>
            {busy ? "Building…" : "Start the Experiment 001 storyboard"}
          </Button>
        </div>
      )}
      {current && list.length > 0 && (
        <div className="flex flex-wrap items-end gap-6" role="group" aria-label="Storyboards">
          <label className="flex flex-col gap-1 font-mono text-label text-black">
            Storyboard
            <select
              className="border-b border-black bg-transparent py-1 font-mono text-label"
              value={current.id}
              onChange={(e) => setBoardId(Number(e.target.value))}
            >
              {list.map((b) => (
                <option key={b.id} value={b.id}>
                  {b.title} · v{b.version}
                </option>
              ))}
            </select>
          </label>
          <Button variant="text" onClick={() => void start()} disabled={busy}>
            {busy ? "Building…" : "New Experiment 001 storyboard"}
          </Button>
        </div>
      )}
      {current && templates.state === "ready" && items.state === "ready" && (
        <BoardEditor
          key={current.id}
          board={current}
          items={items.data}
          templates={templates.data}
          fontsReady={fontsReady}
          media={media.state === "ready" ? media.data : []}
          onMediaChanged={() => setMediaTick((n) => n + 1)}
          onDuplicated={(b) => {
            setBoardId(b.id);
            reload();
          }}
        />
      )}
    </section>
  );
}
