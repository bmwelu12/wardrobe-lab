import type { Schemas } from "../api/client";

export type Format = "9:16" | "4:5" | "1:1";
export type Ground = "ivory" | "espresso";
export type SafeZone = Schemas["SafeZone"];

export const FORMATS: Record<Format, { width: number; height: number; label: string }> = {
  "9:16": { width: 1080, height: 1920, label: "9:16 · 1080 × 1920" },
  "4:5": { width: 1080, height: 1350, label: "4:5 · 1080 × 1350" },
  "1:1": { width: 1080, height: 1080, label: "1:1 · 1080 × 1080" },
};

/**
 * Margins kept clear of platform interface (captions, buttons, tabs). Approximate and
 * editable: the apps change their layouts, so check against the current app.
 */
export const SAFE_PRESETS: Record<
  Format,
  Record<string, Omit<SafeZone, "preset"> & { label: string }>
> = {
  "9:16": {
    tiktok: { label: "Vertical video", top: 150, right: 130, bottom: 384, left: 60 },
    reels: { label: "Instagram Reels", top: 220, right: 120, bottom: 420, left: 60 },
  },
  "4:5": { feed: { label: "Instagram feed", top: 60, right: 60, bottom: 60, left: 60 } },
  "1:1": { square: { label: "Square post", top: 60, right: 60, bottom: 60, left: 60 } },
};

export function defaultZone(format: Format): SafeZone {
  const [preset, z] = Object.entries(SAFE_PRESETS[format])[0]!;
  return { preset, top: z.top, right: z.right, bottom: z.bottom, left: z.left };
}

export function zoneFor(format: Format, saved: Partial<Record<Format, SafeZone>>): SafeZone {
  return saved[format] ?? defaultZone(format);
}

export interface Rect {
  x: number;
  y: number;
  width: number;
  height: number;
}

export function safeRect(format: Format, zone: SafeZone): Rect {
  const { width, height } = FORMATS[format];
  return {
    x: zone.left,
    y: zone.top,
    width: width - zone.left - zone.right,
    height: height - zone.top - zone.bottom,
  };
}

export function inside(box: Rect, area: Rect, tolerance = 0.5): boolean {
  return (
    box.x >= area.x - tolerance &&
    box.y >= area.y - tolerance &&
    box.x + box.width <= area.x + area.width + tolerance &&
    box.y + box.height <= area.y + area.height + tolerance
  );
}
