import { useEffect, useMemo, useRef, useState } from "react";
import type { Scene, Storyboard } from "../../api/client";
import { Button } from "../../design";
import { FORMATS, type Format, type Ground, type SafeZone } from "../../studio/formats";
import { renderScene } from "../../studio/SceneSvg";
import { clipTime, FPS, layersAt, lengthReading, type Layer } from "../../studio/timeline";

const prefersReducedMotion = () =>
  typeof window !== "undefined" &&
  typeof window.matchMedia === "function" &&
  window.matchMedia("(prefers-reduced-motion: reduce)").matches;

/**
 * The whole board, played at 30 fps from the same templates and the same timeline as the
 * MP4: your clips play under the frames, transitions overlap as they will in the export,
 * and the voiceover plays at its offset. Scrubbing shows any frame.
 */
export function BoardPreview({
  board,
  scenes,
  format,
  ground,
  zone,
  date,
  fontsReady,
}: {
  board: Storyboard;
  scenes: Scene[];
  format: Format;
  ground: Ground;
  zone: SafeZone;
  date: string;
  fontsReady: boolean;
}) {
  const total = board.timeline.total_frames;
  const [frame, setFrame] = useState(0);
  const [playing, setPlaying] = useState(false);
  const raf = useRef<number>();
  const voice = useRef<HTMLAudioElement>(null);
  const reduced = prefersReducedMotion();
  const f = Math.min(frame, Math.max(0, total - 1));
  const layers = useMemo(() => layersAt(board, scenes, f), [board, scenes, f]);

  useEffect(() => {
    if (!playing) return;
    const f0 = frame >= total - 1 ? 0 : frame;
    const t0 = performance.now() - (f0 / FPS) * 1000;
    const tick = (now: number) => {
      const next = Math.floor(((now - t0) / 1000) * FPS);
      if (next >= total) {
        setFrame(total - 1);
        setPlaying(false);
        return;
      }
      setFrame(next);
      raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current!);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, total]);

  // The voiceover follows the board clock.
  const vo = board.voiceover;
  useEffect(() => {
    const el = voice.current;
    if (!el || !vo) return;
    el.volume = Math.min(1, vo.volume);
    const at = f / FPS - vo.offset_ms / 1000;
    if (!playing || at < 0) {
      el.pause();
      if (at >= 0 && Number.isFinite(el.duration)) el.currentTime = Math.min(at, el.duration);
      return;
    }
    if (el.paused || Math.abs(el.currentTime - at) > 0.25) {
      el.currentTime = at;
      void el.play().catch(() => undefined);
    }
  }, [f, playing, vo]);

  const { width, height } = FORMATS[format];
  const reading = lengthReading(board.timeline);
  if (total === 0) return <p className="text-body text-espresso">This board has no scenes.</p>;
  return (
    <div className="flex flex-col gap-3" data-testid="board-preview">
      <div
        className="relative mx-auto w-full overflow-hidden border border-black bg-black"
        style={{ aspectRatio: `${width} / ${height}`, maxWidth: `calc(72vh * ${width / height})` }}
      >
        {layers.map((layer, i) => (
          <SceneLayer
            key={layer.scene.id}
            layer={layer}
            incoming={i > 0}
            playing={playing}
            format={format}
            ground={ground}
            zone={zone}
            date={date}
            reduced={reduced}
            fontsReady={fontsReady}
          />
        ))}
      </div>
      {vo?.media.urls.audio && <audio ref={voice} src={vo.media.urls.audio} preload="auto" />}
      <div className="flex items-center gap-4">
        <Button
          variant="text"
          onClick={() => {
            if (!playing && f >= total - 1) setFrame(0);
            setPlaying(!playing);
          }}
        >
          {playing ? "Pause" : "Play the board"}
        </Button>
        <input
          type="range"
          aria-label="Board time"
          className="flex-1 accent-oxblood"
          min={0}
          max={total - 1}
          step={1}
          value={f}
          onChange={(e) => {
            setPlaying(false);
            setFrame(Number(e.target.value));
          }}
        />
      </div>
      <p className="font-mono text-label text-taupe" data-testid="board-clock">
        {(f / FPS).toFixed(2)} s of {reading.seconds.toFixed(1)} s · frame {f + 1} of {total}
        {layers.length > 1 ? ` · ${layers[1]!.transition}` : ""}
        {reduced ? " · reduced motion: each scene shows its final frame" : ""}
      </p>
    </div>
  );
}

function SceneLayer({
  layer,
  incoming,
  playing,
  format,
  ground,
  zone,
  date,
  reduced,
  fontsReady,
}: {
  layer: Layer;
  incoming: boolean;
  playing: boolean;
  format: Format;
  ground: Ground;
  zone: SafeZone;
  date: string;
  reduced: boolean;
  fontsReady: boolean;
}) {
  const { scene } = layer;
  const t = reduced ? scene.duration_ms / 1000 : layer.t;
  const rendered = useMemo(
    () => renderScene({ scene, format, ground, zone, t, date }),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [scene, format, ground, zone.top, zone.right, zone.bottom, zone.left, t, date, fontsReady],
  );
  const video = useRef<HTMLVideoElement>(null);
  const want = clipTime(scene, layer.t);
  useEffect(() => {
    const el = video.current;
    if (!el || want === null) return;
    el.muted = scene.mute;
    if (!playing) {
      el.pause();
      if (Math.abs(el.currentTime - want) > 0.02) el.currentTime = want;
      return;
    }
    const end = Math.min(scene.trim_out_ms ?? Infinity, scene.data.media?.duration_ms ?? Infinity);
    if (want * 1000 >= end - 1000 / FPS) {
      el.pause(); // the last frame is held
      return;
    }
    if (el.paused || Math.abs(el.currentTime - want) > 0.15) {
      el.currentTime = want;
      void el.play().catch(() => undefined);
    }
  }, [want, playing, scene]);

  const p = layer.enter;
  const style: React.CSSProperties = {};
  if (incoming && layer.transition === "dissolve") style.opacity = p;
  if (incoming && layer.transition === "wipe") style.clipPath = `inset(0 0 0 ${(1 - p) * 100}%)`;
  const proxy = scene.data.media?.kind === "video" ? scene.data.media.urls.proxy : null;
  return (
    <>
      <div className="absolute inset-0" style={style} data-scene={scene.id}>
        {proxy && (
          <video
            ref={video}
            src={proxy}
            className="absolute inset-0 h-full w-full object-cover"
            playsInline
            preload="auto"
            aria-hidden="true"
          />
        )}
        <div className="absolute inset-0 [&>svg]:h-full [&>svg]:w-full">{rendered.node}</div>
      </div>
      {incoming && layer.transition === "wipe" && (
        <div
          className="absolute inset-y-0 w-[2px]"
          style={{
            left: `${(1 - p) * 100}%`,
            background: scene.data.media || ground === "espresso" ? "#D8CCB8" : "#3A2A21",
          }}
          aria-hidden="true"
        />
      )}
    </>
  );
}
