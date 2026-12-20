import type { Config } from "tailwindcss";
import { fonts, palette, typeScale } from "./src/design/tokens";

/**
 * The theme replaces Tailwind's defaults rather than extending them, so only
 * the DESIGN.md palette exists, corners are square and there are no shadows
 * or gradients to reach for.
 */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    colors: { transparent: "transparent", current: "currentColor", ...palette },
    fontFamily: {
      display: [...fonts.display],
      serif: [...fonts.serif],
      mono: [...fonts.mono],
    },
    fontSize: typeScale,
    borderRadius: { none: "0", DEFAULT: "0", full: "9999px" },
    extend: {
      maxWidth: { page: "1440px", measure: "66ch" },
      letterSpacing: { label: "0.06em" },
      transitionDuration: { DEFAULT: "180ms" },
    },
  },
  corePlugins: {
    boxShadow: false,
    dropShadow: false,
    gradientColorStops: false,
    backgroundImage: false,
    backdropBlur: false,
    backdropFilter: false,
  },
} satisfies Config;
