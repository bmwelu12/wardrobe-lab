import { useEffect, useState } from "react";
import { api, type Item, type Storyboard } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { Button, SectionHeading } from "../../design";
import { loadSceneFonts } from "../../studio/fonts";
import { BoardEditor } from "./BoardEditor";

export const DEFAULT_TITLE = "Experiment 001 · Can you quantify an obsession?";

/**
 * Builds the starting board from what is measured now: a title card, the colour
 * extraction and (once its print is measured) the pattern analysis of the first measured specimen, a card per measured specimen (up to three),
 * a comparison of that specimen with its nearest neighbour (once similarity can be measured),
 * and a closing card. Later milestones add findings scenes.
 */
export async function startDefaultBoard(items: Item[]): Promise<Storyboard> {
  let board = await api.createStoryboard(DEFAULT_TITLE);
  const measured = items
    .filter((i) => i.analysis.colour.state === "ok")
    .sort((a, b) => a.catalogue_number - b.catalogue_number)
    .slice(0, 3);
  board = await api.addScene(board.id, "title");
  if (measured[0]) board = await api.addScene(board.id, "colour", measured[0].id);
  if (measured[0]?.analysis.print.state === "ok")
    board = await api.addScene(board.id, "pattern", measured[0].id);
  if (measured[0]?.analysis.print.state === "ok") {
    const nearest = await api
      .neighbours(measured[0].id)
      .then((n) => n.neighbours[0]?.item.item_id)
      .catch(() => undefined); // fewer than three specimens measured: no comparison yet
    if (nearest !== undefined)
      board = await api.addScene(board.id, "compare", null, [measured[0].id, nearest]);
  }
  for (const item of measured) board = await api.addScene(board.id, "specimen", item.id);
  // One collection insight per finding the collection can already answer.
  const findings = await api.findings(board.experiment_id).catch(() => null);
  for (const f of findings?.findings ?? [])
    if (f.status === "ok") board = await api.addScene(board.id, "insight", null, null, f.key);
  // Outfit application: the rules' top outfit, if they recommend one yet.
  const top = await api
    .outfits()
    .then((o) => o.outfits[0])
    .catch(() => undefined);
  if (top?.id) board = await api.addScene(board.id, "outfit", null, null, null, top.id);
  board = await api.addScene(board.id, "closing");
  return board;
}

export function StudioPage() {
  const [boards, reload] = useAsync((s) => api.listStoryboards(s), "storyboards");
  const [items] = useAsync((s) => api.listItems({}, s), "studio-items");
  const [templates] = useAsync((s) => api.templates(s), "templates");
  const [fontsReady, setFontsReady] = useState(false);
  const [boardId, setBoardId] = useState<number | null>(null);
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
    if (items.state !== "ready") return;
    setBusy(true);
    setError(null);
    try {
      const b = await startDefaultBoard(items.data);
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
        Stills for TikTok and Instagram, built from the stored measurements. Scenes hold references
        to results, never copied numbers. A scene whose source has changed is marked, and one whose
        source is gone cannot be exported. Every export carries a sources file listing each number
        shown and where it came from.
      </p>
      {(boards.state === "error" || error) && (
        <p role="alert" className="font-mono text-label text-oxblood">
          {error ?? (boards.state === "error" ? boards.error : "")}
        </p>
      )}
      {boards.state === "ready" && !current && (
        <div className="flex flex-col items-start gap-4 border-t border-black pt-6">
          <p className="max-w-measure text-body text-espresso">
            No storyboard yet. The starting board has a title card, the colour extraction and
            pattern analysis of the first measured specimen, a card for each of up to three measured
            specimens, and a closing card. Every scene can be edited, reordered or removed.
          </p>
          <Button onClick={() => void start()} disabled={busy || items.state !== "ready"}>
            {busy ? "Building…" : "Start the Experiment 001 board"}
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
        />
      )}
    </section>
  );
}
