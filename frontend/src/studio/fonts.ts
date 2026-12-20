// Local font files (bundled by Vite), embedded into exported SVGs so they render
// identically as standalone files and when rasterised: nothing is fetched from the web.
import cg500 from "@fontsource/cormorant-garamond/files/cormorant-garamond-latin-500-normal.woff2?url";
import cg500i from "@fontsource/cormorant-garamond/files/cormorant-garamond-latin-500-italic.woff2?url";
import cg600i from "@fontsource/cormorant-garamond/files/cormorant-garamond-latin-600-italic.woff2?url";
import nr400 from "@fontsource/newsreader/files/newsreader-latin-400-normal.woff2?url";
import nr400i from "@fontsource/newsreader/files/newsreader-latin-400-italic.woff2?url";
import nr600 from "@fontsource/newsreader/files/newsreader-latin-600-normal.woff2?url";
import pm400 from "@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-400-normal.woff2?url";
import pm500 from "@fontsource/ibm-plex-mono/files/ibm-plex-mono-latin-500-normal.woff2?url";

export const FONT_FACES = [
  { family: "Cormorant Garamond", weight: 500, style: "normal", url: cg500 },
  { family: "Cormorant Garamond", weight: 500, style: "italic", url: cg500i },
  { family: "Cormorant Garamond", weight: 600, style: "italic", url: cg600i },
  { family: "Newsreader", weight: 400, style: "normal", url: nr400 },
  { family: "Newsreader", weight: 400, style: "italic", url: nr400i },
  { family: "Newsreader", weight: 600, style: "normal", url: nr600 },
  { family: "IBM Plex Mono", weight: 400, style: "normal", url: pm400 },
  { family: "IBM Plex Mono", weight: 500, style: "normal", url: pm500 },
] as const;

/** Make sure the page has the scene fonts, so canvas text measurement matches the render. */
export async function loadSceneFonts(): Promise<void> {
  if (typeof document === "undefined" || !document.fonts) return;
  await Promise.all(
    FONT_FACES.map((f) =>
      document.fonts
        .load(`${f.style === "italic" ? "italic " : ""}${f.weight} 40px "${f.family}"`)
        .catch(() => []),
    ),
  );
}
