# Design

The Wardrobe Lab should look like a luxury fashion editorial printed inside a scientific journal: the restraint and photography of a fashion magazine, with the figure numbers, footnotes and tables of a research paper.

## Principles

1. **Editorial, not dashboard.** Pages are laid out like spreads, with a strong grid, generous margins and hierarchy carried by type, not by boxes.
2. **The garment is the image.** Photography and cutouts get space and quiet backgrounds. The interface frames them and never competes with the print.
3. **Every number has a source.** Figures carry a number, a caption, units and a method note, as in a journal.
4. **Measured, recorded and opinion look different** (see "Statement kinds"). A reader should know at a glance which one they are looking at.
5. **Hairlines over containers.** Separate content with thin rules and white space. No card grids.

## Never

- Gradients, glassmorphism, drop shadows, glows.
- Rounded corners (the radius is 0 everywhere; the one exception is circular colour swatches in the a*–b* plot).
- Generic SaaS layout: sidebar of icons, KPI tiles, card grids, pastel status chips.
- Emoji, stock icons in place of words, "AI sparkle" motifs.
- Animal print used as decoration. The prints appear only as the photographed specimens.

## Palette

| Token | Hex | Use |
|---|---|---|
| `ivory` | `#F5F0E6` | Page background |
| `ivory-deep` | `#EAE2D3` | Alternate bands, table stripes, image mats |
| `espresso` | `#3A2A21` | Body text, secondary rules |
| `black` | `#0F0D0C` | Headlines, primary rules, figure axes |
| `oxblood` | `#6B1E24` | Accent: links, active state, highlighted data, *opinion* marker |
| `oxblood-deep` | `#4A1418` | Hover / pressed |
| `taupe` | `#6E6054` | Annotations, gridline labels, captions (≥ 4.5:1 on ivory and ivory-deep, checked by a test) |
| `bone` | `#D8CCB8` | Hairlines on ivory |

Data colours in charts come from the measured garments themselves (their HEX codes). Chart chrome (axes, labels, gridlines) uses only black, espresso, taupe and bone. Oxblood marks the one thing a figure wants you to see. A dark mode inverts to espresso/black ground with ivory text for exports that sit over video.

## Typography

| Role | Family | Notes |
|---|---|---|
| Display | **Cormorant Garamond** (500, 600 italic) | Masthead, page titles, experiment titles; tight tracking at large sizes |
| Text | **Newsreader** (400, 400 italic, 600) | Body copy, captions, findings prose; optical sizes |
| Annotation | **IBM Plex Mono** (400, 500) | All measured values, HEX codes, units, method notes, figure labels, IDs |

All three are open-licensed (SIL OFL) and are bundled through `@fontsource` packages, so nothing loads from a CDN.

Scale (rem, 16 px base): 0.75 mono labels · 0.875 captions · 1.0625 body · 1.375 · 2 · 3 · 4.5 · 7 display. Body measure 60–70 characters. Mono labels in small caps or uppercase with +0.06em tracking.

## Layout

- 12-column grid, 1440 px max width, 24 px gutters, outer margin ≥ 64 px on desktop.
- Masthead: "THE WARDROBE LAB" in display caps, a thin black rule, and a mono line: `EXPERIMENT 001 · n = 37 SPECIMENS · ANALYSIS v1.0.0 · 2026-12-20`.
- Navigation is a single line of text links under the masthead (Archive, Specimens, Findings, Similarity, Outfits, Studio, Methods). The active link is underlined in oxblood.
- Sections open with a numbered heading: `§ 2 — Colour` in mono + serif title.

## Components

| Component | Description |
|---|---|
| **Specimen plate** | Cutout on an ivory-deep mat, catalogue number (`No. 014`), name in serif italic, recorded fields in a two-column mono list, measured palette strip beneath. |
| **Figure** | Number (`Fig. 3`), title, the D3 chart, caption in Newsreader, method note in mono taupe (`k-means, CIELAB, k=5 (silhouette), seed 42 · colour.kmeans_lab v1.0.0`). |
| **Table** | Journal style: top and bottom black rules, a bone hairline under the header, no vertical lines, mono for numbers, right-aligned. |
| **Annotation** | Leader line + mono label pointing at a feature in an image or chart. |
| **Finding** | Serif statement, the value large in mono, the formula and *n* beneath, statement-kind marker in the margin. |
| **Footnote** | Superscript numbers linking to method notes at the foot of the page. |
| **Buttons** | Text with an underline, or a black rectangle with ivory mono uppercase label. Square. |
| **Inputs** | Bottom border only; mono values. |

## Statement kinds

| Kind | Marker | Treatment |
|---|---|---|
| **Measured** | `■ MEASURED` in black mono | Values in Plex Mono, method footnote required |
| **Recorded** | `□ RECORDED` in espresso mono | Values in Newsreader, "entered by owner" note |
| **Opinion** | `◆ STYLING OPINION` in oxblood mono | Serif italic text, oxblood left rule, "Why" trace beneath |

Markers appear in the left margin of findings and in the footer of every export. They are also announced to screen readers.

## Charts (D3)

- Thin strokes (1 px axes, 0.5 px gridlines in bone, gridlines only where needed).
- Direct labels instead of legends wherever possible.
- Colour bars: proportional horizontal strips of the measured HEX colours, labelled with HEX and share in mono.
- a*–b* plane: circular swatches sized by share, on a faint polar grid with hue angles in mono.
- Similarity matrix: monochrome espresso scale, oxblood outline on near-duplicates, rows ordered by hierarchical clustering.
- Distributions: strip plots / dot plots with each specimen as a dot, rather than bars, so individual pieces stay visible.
- Every chart has a data table alternative (toggle "View data").

## Content Studio

Formats: 1080×1920 (9:16), 1080×1350 (4:5), 1080×1080 (1:1).

**Frame.** Every scene uses the same frame:
- a masthead line at the top;
- the subject in the middle;
- a provenance line at the foot, e.g. `THE WARDROBE LAB · EXP 001 · No. 014 · n = 37 · MEASURED · colour.kmeans_lab v1.0.0 · 2026-12-20`.

On video the provenance line can shrink to `EXP 001 · MEASURED`, with the full line in `sources.txt`; it can't be removed.

**Grounds.** Ivory (default) and espresso (over video, and for transparent overlays meant for dark footage).

**Safe zones.** Text and data never sit under the platform's interface: the caption and buttons at the bottom and right, and the tabs at the top. Studio shows the zone as a thin taupe hairline overlay with hatching, as on a printer's proof. Presets are editable.

**Templates** read like journal plates:
- A **title card** is a typeset cover: experiment number in mono, the question in large italic Cormorant, a hairline rule.
- A **specimen card** is a museum label: isolated garment on ivory-deep, catalogue number, measured values in a mono table.
- The **colour extraction** scene is a lab demonstration. Sampled pixels drift from their places in the photograph into cluster columns; each column settles into a swatch; HEX and share type in below in mono. Swatch heights are the measured shares.

**Motion vocabulary**, small and fixed:
- **Entrances:** fade, rise (12 px), draw (rules and outlines stroke in), type-on (mono text only), and none.
- **Transitions:** cut, dissolve and wipe along a hairline rule.

Easing is cubic-out, 300–600 ms for entrances. Nothing bounces, spins, zooms on text or uses glow. Numbers never count up from zero, because that would show values that weren't measured; they appear complete.

## Motion

Minimal: 150–200 ms opacity and position transitions; charts draw in once on first view. Respect `prefers-reduced-motion` in the app. In Studio preview, reduced motion shows the final frame of each scene; exported video keeps the chosen animation.

## Accessibility

Text contrast ≥ 4.5:1 for every text pairing in `frontend/src/design/tokens.ts` (enforced by `tokens.test.ts`), visible focus ring (2 px oxblood outline, square), full keyboard use, alt text for every specimen (owner-provided name + measured palette summary).
