import { useRef, useState } from "react";
import { api, type Media, type Storyboard } from "../../api/client";
import { Button, StatementMarker, TextInput } from "../../design";

const errText = (e: unknown) => (e instanceof Error ? e.message : String(e));

export function mediaLabel(m: Media): string {
  const what = m.kind === "video" ? "Clip" : m.kind === "photo" ? "Photo" : "Audio";
  const len = m.duration_ms ? ` · ${(m.duration_ms / 1000).toFixed(1)} s` : "";
  return `${what} ${m.id}${len}`;
}

/**
 * Your clips, photos and voiceover: uploaded to this machine's data folder only, with
 * location and every other metadata stripped from the copies the Studio uses.
 */
export function MediaPanel({
  media,
  board,
  onMediaChanged,
  onBoard,
}: {
  media: Media[];
  board: Storyboard;
  onMediaChanged: () => void;
  onBoard: (b: Storyboard) => void;
}) {
  const [busy, setBusy] = useState<string | null>(null);
  const [message, setMessage] = useState<{ kind: "error" | "info"; text: string } | null>(null);
  const [recording, setRecording] = useState<MediaRecorder | null>(null);
  const chunks = useRef<Blob[]>([]);
  const audio = media.filter((m) => m.has_audio && m.kind !== "photo");
  const vo = board.voiceover;

  async function run(label: string, fn: () => Promise<void>) {
    setBusy(label);
    setMessage(null);
    try {
      await fn();
    } catch (e) {
      setMessage({ kind: "error", text: errText(e) });
    } finally {
      setBusy(null);
    }
  }

  async function upload(files: FileList | null) {
    if (!files?.length) return;
    await run("upload", async () => {
      const done: Media[] = [];
      for (const f of Array.from(files)) {
        setMessage({ kind: "info", text: `Preparing ${f.name} on this machine…` });
        done.push(await api.uploadMedia(f, f.name));
      }
      const stripped = done.filter((m) => m.had_location).length;
      setMessage({
        kind: "info",
        text: `Added ${done.map(mediaLabel).join(", ")}.${stripped ? ` Location data was found in ${stripped} and removed from every copy the Studio uses.` : ""}`,
      });
      onMediaChanged();
    });
  }

  async function setVoiceover(update: Parameters<typeof api.updateStoryboard>[1]) {
    await run("voiceover", async () => onBoard(await api.updateStoryboard(board.id, update)));
  }

  async function record() {
    if (recording) {
      recording.stop();
      return;
    }
    await run("record", async () => {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      chunks.current = [];
      rec.ondataavailable = (e) => chunks.current.push(e.data);
      rec.onstop = () => {
        stream.getTracks().forEach((t) => t.stop());
        setRecording(null);
        const blob = new Blob(chunks.current, { type: rec.mimeType || "audio/webm" });
        void run("upload", async () => {
          const m = await api.uploadMedia(
            blob,
            `voiceover-${new Date().toISOString().slice(0, 19)}.webm`,
          );
          onMediaChanged();
          onBoard(await api.updateStoryboard(board.id, { voiceover_id: m.id }));
          setMessage({
            kind: "info",
            text: `Recorded ${mediaLabel(m)} and set it as the voiceover.`,
          });
        });
      };
      rec.start();
      setRecording(rec);
      setMessage({ kind: "info", text: "Recording… press Stop when you are done." });
    });
  }

  return (
    <div
      className="flex flex-col gap-6 border-t border-black pt-4"
      role="group"
      aria-label="Your media"
    >
      <div className="flex flex-wrap items-baseline gap-4">
        <p className="label text-taupe">Your media · {media.length}</p>
        <StatementMarker kind="footage" />
      </div>
      <p className="max-w-measure text-caption text-espresso">
        Clips, photos and voiceover stay in this machine’s data folder. Location and all other
        metadata are removed from the copies the Studio uses; the originals are kept and never
        served.
      </p>
      <label className="flex flex-col gap-1 font-mono text-label text-black">
        Add clips, photos or audio
        <input
          type="file"
          multiple
          accept="video/*,image/*,audio/*,.mov,.mp4,.heic"
          disabled={!!busy}
          onChange={(e) => {
            void upload(e.target.files);
            e.target.value = "";
          }}
        />
      </label>
      {media.length > 0 && (
        <ul className="grid grid-cols-2 gap-4 sm:grid-cols-3" aria-label="Media files">
          {media.map((m) => (
            <li key={m.id} className="flex flex-col gap-1 border-t border-bone pt-2">
              {m.kind !== "audio" ? (
                <img
                  src={m.urls.poster}
                  alt={mediaLabel(m)}
                  className="aspect-[9/16] w-full bg-black object-cover"
                />
              ) : (
                <div className="flex aspect-[9/16] w-full items-center justify-center bg-ivory-deep font-mono text-label text-taupe">
                  Audio
                </div>
              )}
              <span className="font-mono text-label text-black">{mediaLabel(m)}</span>
              {m.had_location && (
                <span className="font-mono text-label text-taupe">Location removed</span>
              )}
              <span className="font-mono text-label text-taupe">
                {m.used_by ? `Used ${m.used_by}×` : "Unused"}
              </span>
              <Button
                variant="text"
                className="self-start"
                disabled={!!busy}
                onClick={() => {
                  if (
                    window.confirm(
                      `Delete ${mediaLabel(m)} and its original from this machine?${m.used_by ? " Scenes using it become placeholders again." : ""}`,
                    )
                  )
                    void run("delete", async () => {
                      await api.deleteMedia(m.id);
                      onMediaChanged();
                      onBoard(await api.getStoryboard(board.id));
                    });
                }}
              >
                Delete
              </Button>
            </li>
          ))}
        </ul>
      )}

      <div
        className="flex flex-col gap-3 border-t border-black pt-3"
        role="group"
        aria-label="Voiceover"
      >
        <p className="label text-taupe">Voiceover</p>
        <div className="flex flex-wrap items-end gap-4">
          <label className="flex flex-col gap-1 font-mono text-label text-black">
            Sound
            <select
              className="border-b border-black bg-transparent py-1 font-mono text-label"
              value={vo?.media.id ?? ""}
              disabled={!!busy}
              onChange={(e) =>
                void setVoiceover({ voiceover_id: e.target.value ? Number(e.target.value) : null })
              }
            >
              <option value="">None</option>
              {audio.map((m) => (
                <option key={m.id} value={m.id}>
                  {mediaLabel(m)}
                </option>
              ))}
            </select>
          </label>
          <Button
            variant="text"
            disabled={!!busy && busy !== "record"}
            onClick={() => void record()}
          >
            {recording ? "Stop recording" : "Record in the browser"}
          </Button>
        </div>
        {vo && (
          <div className="grid grid-cols-2 gap-4">
            <TextInput
              label="Starts at (s)"
              type="number"
              min={0}
              max={600}
              step={0.1}
              key={`vo-${vo.offset_ms}`}
              defaultValue={vo.offset_ms / 1000}
              onBlur={(e) => {
                const ms = Math.max(0, Math.round(Number(e.target.value) * 1000));
                if (ms !== vo.offset_ms) void setVoiceover({ voiceover_offset_ms: ms });
              }}
            />
            <label className="flex flex-col gap-1 font-mono text-label text-black">
              Volume {Math.round(vo.volume * 100)}%
              <input
                type="range"
                min={0}
                max={2}
                step={0.05}
                aria-label="Voiceover volume"
                className="accent-oxblood"
                defaultValue={vo.volume}
                key={`vol-${vo.volume}`}
                onMouseUp={(e) =>
                  void setVoiceover({ voiceover_volume: Number(e.currentTarget.value) })
                }
                onKeyUp={(e) =>
                  void setVoiceover({ voiceover_volume: Number(e.currentTarget.value) })
                }
              />
            </label>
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
