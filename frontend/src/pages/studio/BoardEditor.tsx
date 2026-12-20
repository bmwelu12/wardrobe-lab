import { useEffect, useMemo, useRef, useState } from "react";
import { api, type Item, type Scene, type Storyboard, type Template } from "../../api/client";
import { useAsync } from "../../api/useAsync";
import { Button, Select, StatementMarker, TextArea, TextInput } from "../../design";
import {
  defaultZone,
  FORMATS,
  SAFE_PRESETS,
  safeRect,
  zoneFor,
  type Format,
  type Ground,
  type SafeZone,
} from "../../studio/formats";
import { buildBundle, bundleName, download, sceneSvg, scenePng } from "../../studio/export";
import { checkScene, sceneLabel } from "../../studio/manifest";
import { sceneKinds } from "../../studio/templates/frame";
import { renderScene, sceneDuration } from "../../studio/SceneSvg";
import { lintText } from "../../studio/tokens";

const today = () => new Date().toISOString().slice(0, 10);

const STATUS: Record<Scene["status"], string> = {
  ok: "Current",
  stale: "Newer measurement available",
  missing: "Waiting for analysis",
  broken: "Source removed",
};

const ENTRANCES = ["none", "fade", "rise", "draw", "type"] as const;

const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function BoardEditor({
  board: initial,
  items,
  templates,
  fontsReady,
}: {
  board: Storyboard;
  items: Item[];
  templates: Template[];
  fontsReady: boolean;
}) {
  const [board, setBoard] = useState(initial);
  useEffect(() => setBoard(initial), [initial]);
  const [selectedId, setSelectedId] = useState<number | null>(initial.scenes[0]?.id ?? null);
  const [drafts, setDrafts] = useState<Record<number, Record<string, string>>>({});
  const [showGuides, setShowGuides] = useState(true);
  const [overlay, setOverlay] = useState(false);
  const [t, setT] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const [message, setMessage] = useState<{ kind: "error" | "info"; text: string } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [newTemplate, setNewTemplate] = useState("specimen");
  const [newItem, setNewItem] = useState("");
  const [newItems, setNewItems] = useState<number[]>([]);
  const [newFinding, setNewFinding] = useState("");
  const [newOutfit, setNewOutfit] = useState("");
  const wantsOutfits = !!templates.find((x) => x.name === newTemplate)?.needs_outfit;
  const [outfits] = useAsync(
    (sig) => api.outfits(sig),
    wantsOutfits ? `board-outfits-${initial.scenes.length}` : null,
  );
  const wantsFindings = !!templates.find((x) => x.name === newTemplate)?.needs_finding;
  const [findings] = useAsync(
    (sig) => api.findings(initial.experiment_id, sig),
    wantsFindings ? `board-findings-${initial.experiment_id}-${initial.scenes.length}` : null,
  );

  const format = board.format as Format;
  const ground = board.ground as Ground;
  const zone = zoneFor(format, board.safe_zones as Partial<Record<Format, SafeZone>>);
  const date = today();

  // Scenes with unsaved text applied, so preview, lint and export checks see the draft.
  const scenes = useMemo(
    () =>
      board.scenes.map((s) => (drafts[s.id] ? { ...s, text: { ...s.text, ...drafts[s.id] } } : s)),
    [board.scenes, drafts],
  );
  const scene = scenes.find((s) => s.id === selectedId) ?? scenes[0] ?? null;
  const dur = scene ? sceneDuration(scene) : 0;
  const time = t ?? dur;

  const rendered = useMemo(
    () => (scene ? renderScene({ scene, format, ground, zone, t: time, overlay, date }) : null),
    // fontsReady: re-measure text once the fonts have loaded.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [
      scene,
      format,
      ground,
      zone.top,
      zone.right,
      zone.bottom,
      zone.left,
      time,
      overlay,
      date,
      fontsReady,
    ],
  );

  // Playback: advance t with the clock, stop at the end on the settled frame.
  const raf = useRef<number>();
  useEffect(() => {
    if (!playing) return;
    const t0 = performance.now() - (t !== null && t < dur ? t : 0) * 1000;
    const tick = (now: number) => {
      const s = (now - t0) / 1000;
      if (s >= dur) {
        setT(null);
        setPlaying(false);
        return;
      }
      setT(s);
      raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current!);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, dur]);

  async function run<T>(label: string, fn: () => Promise<T>): Promise<T | undefined> {
    setBusy(label);
    setMessage(null);
    try {
      return await fn();
    } catch (e) {
      setMessage({ kind: "error", text: errText(e) });
      return undefined;
    } finally {
      setBusy(null);
    }
  }

  const replaceScene = (s: Scene) =>
    setBoard((b) => ({ ...b, scenes: b.scenes.map((x) => (x.id === s.id ? s : x)) }));

  const patchBoard = (update: Parameters<typeof api.updateStoryboard>[1]) =>
    run("board", async () => setBoard(await api.updateStoryboard(board.id, update)));

  const setZone = (z: SafeZone) => patchBoard({ safe_zones: { [format]: z } });

  async function saveText(s: Scene) {
    const draft = drafts[s.id];
    if (!draft) return;
    const saved = await run("text", () => api.updateScene(s.id, { text: draft }));
    if (saved) {
      replaceScene(saved);
      setDrafts((d) => {
        const rest = { ...d };
        delete rest[s.id];
        return rest;
      });
    }
  }

  async function move(s: Scene, delta: number) {
    const ids = board.scenes.map((x) => x.id);
    const i = ids.indexOf(s.id);
    const j = i + delta;
    if (j < 0 || j >= ids.length) return;
    [ids[i], ids[j]] = [ids[j]!, ids[i]!];
    const b = await run("order", () => api.orderScenes(board.id, ids));
    if (b) setBoard(b);
  }

  async function remove(s: Scene) {
    if (
      !window.confirm(
        `Remove scene ${s.position + 1} (${s.template})? Measurements are not affected.`,
      )
    )
      return;
    await run("delete", () => api.deleteScene(s.id));
    const b = await run("reload", () => api.getStoryboard(board.id));
    if (b) setBoard(b);
    if (selectedId === s.id) setSelectedId(b?.scenes[0]?.id ?? null);
  }

  async function add() {
    const tpl = templates.find((x) => x.name === newTemplate);
    if (!tpl) return;
    const b = await run("add", () =>
      api.addScene(
        board.id,
        tpl.name,
        tpl.needs_item ? Number(newItem) : null,
        tpl.max_items > 0 || (tpl.needs_outfit && newOutfit === "mine") ? newItems : null,
        tpl.needs_finding ? newFinding : null,
        tpl.needs_outfit && newOutfit && newOutfit !== "mine" ? Number(newOutfit) : null,
      ),
    );
    if (b) {
      setBoard(b);
      setSelectedId(b.scenes[b.scenes.length - 1]?.id ?? null);
    }
  }

  const check = scene
    ? checkScene(scene, rendered?.outside.map((o) => `“${o.label}” leaves the safe area`) ?? [])
    : null;
  const blockedScenes = scenes.filter((s) => !checkScene(s).ok);
  const hasDrafts = Object.keys(drafts).length > 0;
  const opts = { format, ground, zone, date };

  async function exportScene(kind: "png" | "overlay" | "svg") {
    if (!scene) return;
    const base = `wardrobe-lab_${board.experiment_id}_${sceneLabel(scene)}_${format.replace(":", "x")}`;
    await run(kind, async () => {
      if (kind === "svg")
        download(new Blob([await sceneSvg(scene, opts)], { type: "image/svg+xml" }), `${base}.svg`);
      else
        download(
          await scenePng(scene, { ...opts, overlay: kind === "overlay" }),
          `${base}${kind === "overlay" ? "_overlay" : ""}.png`,
        );
      setMessage({
        kind: "info",
        text: `Exported ${base}. Its numbers are listed in the bundle's sources file.`,
      });
    });
  }

  async function exportBundle() {
    await run("bundle", async () => {
      const blob = await buildBundle({ ...board, scenes }, opts, new Date().toISOString(), (d, n) =>
        setMessage({ kind: "info", text: `Rendering scene ${d} of ${n}…` }),
      );
      const name = bundleName(board, format, date);
      download(blob, name);
      setMessage({
        kind: "info",
        text: `Exported ${name}: PNG, transparent overlay and SVG for each scene, captions, sources.json and sources.txt.`,
      });
    });
  }

  const presets = SAFE_PRESETS[format];
  const tpl = templates.find((x) => x.name === newTemplate);
  const isolated = items.filter((i) => i.isolation.state === "ok");

  return (
    <div className="flex flex-col gap-8">
      {/* Board settings */}
      <div
        className="flex flex-wrap items-end gap-6 border-y border-black py-4"
        role="group"
        aria-label="Board settings"
      >
        <p className="mr-auto font-display text-h4 text-black">{board.title}</p>
        <Select
          label="Format"
          value={format}
          placeholder="Format"
          options={Object.entries(FORMATS).map(([value, f]) => ({ value, label: f.label }))}
          onChange={(e) => e.target.value && void patchBoard({ format: e.target.value as Format })}
        />
        <Select
          label="Ground"
          value={ground}
          placeholder="Ground"
          options={[
            { value: "ivory", label: "Ivory" },
            { value: "espresso", label: "Espresso" },
          ]}
          onChange={(e) => e.target.value && void patchBoard({ ground: e.target.value as Ground })}
        />
        <label className="flex items-center gap-2 font-mono text-label text-black">
          <input
            type="checkbox"
            checked={showGuides}
            onChange={(e) => setShowGuides(e.target.checked)}
          />
          Safe-area guides
        </label>
        <label className="flex items-center gap-2 font-mono text-label text-black">
          <input type="checkbox" checked={overlay} onChange={(e) => setOverlay(e.target.checked)} />
          Overlay preview
        </label>
      </div>

      <div className="grid gap-10 xl:grid-cols-[260px_minmax(0,1fr)_380px]">
        {/* Scene list */}
        <div className="flex flex-col gap-4">
          <p className="label text-taupe">Scenes · {scenes.length}</p>
          <ol className="flex flex-col border-t border-black" aria-label="Scenes">
            {scenes.map((s, i) => (
              <li
                key={s.id}
                className={`flex items-center gap-2 border-b border-bone py-2 ${s.id === scene?.id ? "bg-ivory-deep" : ""}`}
              >
                <button
                  type="button"
                  className="flex flex-1 flex-col items-start px-1 text-left"
                  aria-current={s.id === scene?.id ? "true" : undefined}
                  onClick={() => {
                    setSelectedId(s.id);
                    setT(null);
                    setPlaying(false);
                  }}
                >
                  <span className="font-mono text-label text-black">
                    {String(i + 1).padStart(2, "0")} ·{" "}
                    {templates.find((x) => x.name === s.template)?.label ?? s.template}
                  </span>
                  <span
                    className={`font-mono text-label ${s.status === "ok" ? "text-taupe" : "text-oxblood"}`}
                  >
                    {s.data.item
                      ? `No. ${String(s.data.item.catalogue_number).padStart(3, "0")} · `
                      : ""}
                    {STATUS[s.status]}
                  </span>
                </button>
                <button
                  type="button"
                  className="font-mono text-label text-taupe hover:text-oxblood disabled:opacity-30"
                  aria-label={`Move scene ${i + 1} up`}
                  disabled={i === 0 || !!busy}
                  onClick={() => void move(s, -1)}
                >
                  ↑
                </button>
                <button
                  type="button"
                  className="font-mono text-label text-taupe hover:text-oxblood disabled:opacity-30"
                  aria-label={`Move scene ${i + 1} down`}
                  disabled={i === scenes.length - 1 || !!busy}
                  onClick={() => void move(s, 1)}
                >
                  ↓
                </button>
                <button
                  type="button"
                  className="font-mono text-label text-taupe hover:text-oxblood"
                  aria-label={`Remove scene ${i + 1}`}
                  disabled={!!busy}
                  onClick={() => void remove(s)}
                >
                  ×
                </button>
              </li>
            ))}
          </ol>
          <div className="flex flex-col gap-3" role="group" aria-label="Add a scene">
            <Select
              label="Add a scene"
              value={newTemplate}
              placeholder="Template"
              options={templates.map((x) => ({ value: x.name, label: x.label }))}
              onChange={(e) => setNewTemplate(e.target.value)}
            />
            {tpl?.needs_item && (
              <Select
                label="Specimen"
                value={newItem}
                placeholder="Choose a specimen"
                options={isolated.map((i) => ({
                  value: String(i.id),
                  label: `No. ${String(i.catalogue_number).padStart(3, "0")}${i.record.name ? ` · ${i.record.name}` : ""}`,
                }))}
                onChange={(e) => setNewItem(e.target.value)}
              />
            )}
            {tpl?.needs_outfit && (
              <Select
                label="Outfit"
                value={newOutfit}
                placeholder={
                  outfits.state === "loading" ? "Trying combinations…" : "Choose an outfit"
                }
                options={[
                  ...(outfits.state === "ready"
                    ? outfits.data.outfits.map((o) => ({
                        value: String(o.id),
                        label: `${String(o.rank).padStart(2, "0")} · ${o.item_ids.map((i) => `No. ${String(i).padStart(3, "0")}`).join(", ")} · ${o.score.toFixed(2)}`,
                      }))
                    : []),
                  { value: "mine", label: "Your choice: pick the pieces" },
                ]}
                onChange={(e) => {
                  setNewOutfit(e.target.value);
                  setNewItems([]);
                }}
              />
            )}
            {tpl && (tpl.max_items > 0 || (tpl.needs_outfit && newOutfit === "mine")) && (
              <fieldset className="flex flex-col gap-1">
                <legend className="label mb-1 text-taupe">
                  {tpl.needs_outfit
                    ? "Pieces (2–4): your choice, scored by the rules"
                    : `Specimens (${tpl.min_items}–${tpl.max_items}, in order)`}
                </legend>
                {isolated.map((i) => {
                  const on = newItems.includes(i.id);
                  return (
                    <label key={i.id} className="flex items-center gap-2 font-mono text-caption">
                      <input
                        type="checkbox"
                        checked={on}
                        disabled={!on && newItems.length >= (tpl.needs_outfit ? 4 : tpl.max_items)}
                        onChange={() =>
                          setNewItems(on ? newItems.filter((x) => x !== i.id) : [...newItems, i.id])
                        }
                      />
                      No. {String(i.catalogue_number).padStart(3, "0")}
                      {i.record.name ? ` · ${i.record.name}` : ""}
                    </label>
                  );
                })}
              </fieldset>
            )}
            {tpl?.needs_finding && (
              <Select
                label="Finding"
                value={newFinding}
                placeholder={
                  findings.state === "loading" ? "Computing findings…" : "Choose a finding"
                }
                options={
                  findings.state === "ready"
                    ? findings.data.findings.map((f) => ({
                        value: f.key,
                        label: `${String(f.number).padStart(2, "0")} · ${f.title}${f.status === "ok" ? ` · ${f.display}` : " · not available yet"}`,
                      }))
                    : []
                }
                onChange={(e) => setNewFinding(e.target.value)}
              />
            )}
            <Button
              variant="text"
              className="self-start"
              disabled={
                !tpl ||
                (tpl.needs_finding && !newFinding) ||
                (tpl.needs_outfit && !newOutfit) ||
                (tpl.needs_outfit && newOutfit === "mine" && newItems.length < 2) ||
                (tpl.needs_item && !newItem) ||
                (tpl.max_items > 0 && newItems.length < tpl.min_items) ||
                !!busy
              }
              onClick={() => void add()}
            >
              Add scene
            </Button>
          </div>
        </div>

        {/* Preview */}
        <div className="flex flex-col gap-3">
          {scene && rendered ? (
            <>
              <figure className="flex flex-col gap-2">
                <div
                  className={`relative mx-auto w-full border border-black ${overlay ? "studio-checker" : ""}`}
                  style={{
                    aspectRatio: `${rendered.width} / ${rendered.height}`,
                    maxWidth: `calc(72vh * ${rendered.width / rendered.height})`,
                  }}
                  data-testid="scene-preview"
                >
                  <div className="absolute inset-0 [&>svg]:h-full [&>svg]:w-full">
                    {rendered.node}
                  </div>
                  {showGuides && (
                    <Guides
                      format={format}
                      zone={zone}
                      outside={rendered.outside.map((o) => o.rect)}
                    />
                  )}
                </div>
                <figcaption className="font-mono text-label text-taupe">
                  {sceneLabel(scene)} · {FORMATS[format].label} · {time.toFixed(1)} s of{" "}
                  {dur.toFixed(1)} s{time >= dur ? " · final frame (what stills export)" : ""}
                </figcaption>
              </figure>
              <div className="flex items-center gap-4">
                <Button
                  variant="text"
                  onClick={() =>
                    playing
                      ? setPlaying(false)
                      : (setT(t !== null && t < dur ? t : 0), setPlaying(true))
                  }
                >
                  {playing ? "Pause" : "Play"}
                </Button>
                <input
                  type="range"
                  aria-label="Scene time"
                  className="flex-1 accent-oxblood"
                  min={0}
                  max={dur}
                  step={0.05}
                  value={time}
                  onChange={(e) => {
                    setPlaying(false);
                    const v = Number(e.target.value);
                    setT(v >= dur ? null : v);
                  }}
                />
              </div>
            </>
          ) : (
            <p className="text-body text-espresso">
              This board has no scenes. Add one from the list.
            </p>
          )}
        </div>

        {/* Scene panel */}
        {scene && check && (
          <div className="flex flex-col gap-6">
            <div
              className="flex flex-col gap-2 border-t border-black pt-3"
              role="status"
              aria-label="Scene status"
            >
              <p
                className={`font-mono text-label uppercase tracking-label ${scene.status === "ok" ? "text-black" : "text-oxblood"}`}
              >
                {STATUS[scene.status]}
              </p>
              {scene.issues.map((i, k) => (
                <p
                  key={k}
                  className={`text-body ${i.level === "block" ? "text-oxblood" : "text-espresso"}`}
                >
                  {i.message}
                </p>
              ))}
              {(scene.status === "stale" || scene.status === "broken") && (
                <Button
                  variant="text"
                  className="self-start"
                  disabled={!!busy}
                  onClick={() =>
                    void run("bindings", async () =>
                      replaceScene(await api.updateBindings(scene.id)),
                    )
                  }
                >
                  Update to the current measurements
                </Button>
              )}
            </div>

            <SceneTextFields
              scene={scene}
              onDraft={(field, value) =>
                setDrafts((d) => ({ ...d, [scene.id]: { ...d[scene.id], [field]: value } }))
              }
              onSave={() => void saveText(scene)}
            />

            <div className="grid grid-cols-2 gap-4">
              <Select
                label="Entrance"
                value={scene.entrance}
                placeholder="Entrance"
                options={ENTRANCES.map((e) => ({ value: e, label: e === "type" ? "type-on" : e }))}
                onChange={(e) =>
                  e.target.value &&
                  void run("entrance", async () =>
                    replaceScene(
                      await api.updateScene(scene.id, {
                        entrance: e.target.value as (typeof ENTRANCES)[number],
                      }),
                    ),
                  )
                }
              />
              <TextInput
                label="Duration (s)"
                type="number"
                min={0.5}
                max={15}
                step={0.5}
                key={`${scene.id}-${scene.duration_ms}`}
                defaultValue={scene.duration_ms / 1000}
                onBlur={(e) => {
                  const ms = Math.round(Number(e.target.value) * 1000);
                  if (ms && ms !== scene.duration_ms)
                    void run("duration", async () =>
                      replaceScene(await api.updateScene(scene.id, { duration_ms: ms })),
                    );
                }}
              />
            </div>

            <SafeZoneEditor
              format={format}
              zone={zone}
              presets={presets}
              onChange={(z) => void setZone(z)}
            />

            <div className="flex flex-col gap-2 border-t border-black pt-3">
              <p className="label text-taupe">Sources</p>
              <ul className="flex flex-col gap-1">
                {scene.sources.map((s, i) => (
                  <li key={i} className="font-mono text-label text-espresso">
                    {s.label}
                    {s.params_hash ? ` · params ${s.params_hash.slice(0, 12)}` : ""}
                  </li>
                ))}
              </ul>
              <div className="flex gap-3">
                {Object.keys(scene.tokens).length > 0 &&
                  sceneKinds(scene).map((k) => <StatementMarker key={k} kind={k} />)}
                {scene.text.annotation?.trim() && <StatementMarker kind="opinion" />}
              </div>
            </div>

            <div
              className="flex flex-col gap-3 border-t border-black pt-3"
              role="group"
              aria-label="Export"
            >
              <p className="label text-taupe">Export · {FORMATS[format].label}</p>
              {check.reasons.map((r, i) => (
                <p key={i} className="text-body text-oxblood">
                  Blocked: {r}
                </p>
              ))}
              {check.warnings.map((w, i) => (
                <p key={i} className="text-body text-espresso">
                  Note: {w}
                </p>
              ))}
              {hasDrafts && (
                <p className="font-mono text-label text-oxblood">
                  Unsaved text: click outside the field to save before exporting.
                </p>
              )}
              <div className="flex flex-wrap gap-4">
                <Button
                  disabled={!check.ok || !!busy || hasDrafts}
                  onClick={() => void exportScene("png")}
                >
                  PNG
                </Button>
                <Button
                  variant="text"
                  disabled={!check.ok || !!busy || hasDrafts}
                  onClick={() => void exportScene("overlay")}
                >
                  Overlay PNG
                </Button>
                <Button
                  variant="text"
                  disabled={!check.ok || !!busy || hasDrafts}
                  onClick={() => void exportScene("svg")}
                >
                  SVG
                </Button>
              </div>
              <Button
                variant="text"
                className="self-start"
                disabled={blockedScenes.length > 0 || scenes.length === 0 || !!busy || hasDrafts}
                onClick={() => void exportBundle()}
              >
                Bundle: all {scenes.length} scenes + sources
              </Button>
              {blockedScenes.length > 0 && (
                <p className="font-mono text-label text-oxblood">
                  Bundle blocked by scene{blockedScenes.length === 1 ? "" : "s"}{" "}
                  {blockedScenes.map((s) => s.position + 1).join(", ")}.
                </p>
              )}
            </div>
          </div>
        )}
      </div>
      {message && (
        <p
          role={message.kind === "error" ? "alert" : "status"}
          className={`font-mono text-label ${message.kind === "error" ? "text-oxblood" : "text-espresso"}`}
        >
          {message.text}
        </p>
      )}
    </div>
  );
}

function SceneTextFields({
  scene,
  onDraft,
  onSave,
}: {
  scene: Scene;
  onDraft: (field: string, value: string) => void;
  onSave: () => void;
}) {
  const fields = Object.keys(scene.text);
  const tokens = Object.entries(scene.tokens);
  const [focus, setFocus] = useState(fields[0] ?? "");
  const refs = useRef<Record<string, HTMLTextAreaElement | null>>({});
  if (fields.length === 0) return null;

  function insert(name: string) {
    const el = refs.current[focus];
    const current = scene.text[focus] ?? "";
    const at = el?.selectionStart ?? current.length;
    const next = `${current.slice(0, at)}{${name}}${current.slice(el?.selectionEnd ?? at)}`;
    onDraft(focus, next);
  }

  return (
    <div className="flex flex-col gap-4" role="group" aria-label="Scene text">
      {fields.map((f) => (
        <div
          key={f}
          className="flex flex-col gap-1"
          ref={(div) => {
            refs.current[f] = div?.querySelector("textarea") ?? null;
          }}
        >
          <TextArea
            label={f === "annotation" ? "Owner's note (opinion)" : f}
            rows={
              f === "title" || f === "subtitle" || f === "caption" || f === "annotation" ? 3 : 1
            }
            value={scene.text[f] ?? ""}
            maxLength={600}
            onFocus={() => setFocus(f)}
            onChange={(e) => onDraft(f, e.target.value)}
            onBlur={onSave}
          />
          {lintText(f, scene.text[f] ?? "", scene.tokens).map((issue, i) => (
            <p
              key={i}
              className={`font-mono text-label ${issue.level === "block" ? "text-oxblood" : "text-espresso"}`}
              role="note"
            >
              {issue.message}
            </p>
          ))}
        </div>
      ))}
      {tokens.length > 0 && (
        <details className="border-t border-bone pt-2">
          <summary className="label cursor-pointer text-taupe">
            Insert a value into “{focus}”
          </summary>
          <ul className="mt-2 flex flex-col gap-1">
            {tokens.map(([name, v]) => (
              <li key={name}>
                <button
                  type="button"
                  className="w-full text-left font-mono text-label text-espresso hover:text-oxblood"
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => {
                    insert(name);
                    setTimeout(onSave, 0);
                  }}
                  title={v.source}
                >
                  {`{${name}}`} = {v.value} <span className="text-taupe">· {v.kind}</span>
                </button>
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}

function SafeZoneEditor({
  format,
  zone,
  presets,
  onChange,
}: {
  format: Format;
  zone: SafeZone;
  presets: (typeof SAFE_PRESETS)[Format];
  onChange: (z: SafeZone) => void;
}) {
  const sides = ["top", "right", "bottom", "left"] as const;
  const max = { top: 900, right: 500, bottom: 900, left: 500 };
  return (
    <div
      className="flex flex-col gap-3 border-t border-black pt-3"
      role="group"
      aria-label="Safe area"
    >
      <Select
        label="Safe area (approximate; check the app)"
        value={zone.preset}
        placeholder="Preset"
        options={[
          ...Object.entries(presets).map(([value, p]) => ({ value, label: p.label })),
          { value: "custom", label: "Custom" },
        ]}
        onChange={(e) => {
          const p = presets[e.target.value];
          if (p)
            onChange({
              preset: e.target.value,
              top: p.top,
              right: p.right,
              bottom: p.bottom,
              left: p.left,
            });
          else if (e.target.value === "custom") onChange({ ...zone, preset: "custom" });
        }}
      />
      <div className="grid grid-cols-4 gap-2">
        {sides.map((side) => (
          <TextInput
            key={`${format}-${side}-${zone[side]}`}
            label={side}
            type="number"
            min={0}
            max={max[side]}
            defaultValue={zone[side]}
            onBlur={(e) => {
              const v = Math.max(0, Math.min(max[side], Math.round(Number(e.target.value))));
              if (v !== zone[side]) onChange({ ...zone, preset: "custom", [side]: v });
            }}
          />
        ))}
      </div>
      <Button variant="text" className="self-start" onClick={() => onChange(defaultZone(format))}>
        Reset to {Object.values(presets)[0]!.label}
      </Button>
    </div>
  );
}

/** Platform-interface margins (hatched) and anything that leaves the safe area (outlined). Preview only. */
function Guides({
  format,
  zone,
  outside,
}: {
  format: Format;
  zone: SafeZone;
  outside: { x: number; y: number; width: number; height: number }[];
}) {
  const { width, height } = FORMATS[format];
  const s = safeRect(format, zone);
  return (
    <svg
      className="pointer-events-none absolute inset-0 h-full w-full"
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden="true"
      data-testid="safe-guides"
    >
      <path
        d={`M0 0H${width}V${height}H0Z M${s.x} ${s.y}V${s.y + s.height}H${s.x + s.width}V${s.y}Z`}
        fill="#6B1E24"
        fillOpacity={0.12}
        fillRule="evenodd"
      />
      <rect
        x={s.x}
        y={s.y}
        width={s.width}
        height={s.height}
        fill="none"
        stroke="#6B1E24"
        strokeWidth={2}
        strokeDasharray="10 8"
      />
      {outside.map((r, i) => (
        <rect key={i} {...r} fill="none" stroke="#6B1E24" strokeWidth={4} />
      ))}
    </svg>
  );
}
