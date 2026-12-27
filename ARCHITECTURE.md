# Architecture

## Overview

```
┌──────────────────────────── browser (localhost:5173) ────────────────────────────┐
│  React + TS + Tailwind                                                            │
│  ┌──────────┐ ┌───────────┐ ┌───────────┐ ┌──────────┐ ┌──────────┐ ┌──────────┐ │
│  │ Archive  │ │ Specimen  │ │ Findings  │ │Similarity│ │ Outfits  │ │ Exports  │ │
│  └──────────┘ └───────────┘ └───────────┘ └──────────┘ └──────────┘ └──────────┘ │
│        D3 figures  ·  styling-rules editor  ·  export renderer (SVG → PNG)        │
└──────────────────────────────────────┬────────────────────────────────────────────┘
                                       │ JSON over HTTP (typed from OpenAPI)
┌──────────────────────────────────────┴───────── FastAPI (127.0.0.1:8000) ────────┐
│  api/          routes: items, uploads, masks, analysis, collection, similarity,   │
│                outfits, rules, experiments, methods, files                        │
│  services/     orchestration: run pipeline, recompute collection stats           │
│  analysis/     pure functions: normalise, segment, colour, print, texture,        │
│                features, similarity          (OpenCV, Pillow, NumPy, sklearn)     │
│  styling/      rules engine + styling_rules.yaml                                  │
│  experiments/  plug-ins: 001_obsession/ …                                         │
│  storage/      SQLite (SQLAlchemy) + local file store                             │
└──────────────────────────────────────┬────────────────────────────────────────────┘
                                       │
                    data/  (git-ignored)
                    ├── lab.sqlite3
                    └── items/<item_id>/original.<ext>, working.png, thumb.jpg, mask_v<n>.png, cutout.png
```

Analysis runs on the backend because OpenCV and scikit-learn live in Python. The frontend never computes a measurement; it only displays them and evaluates nothing but layout. The one exception is the styling rules preview, which calls the backend.

## Folder layout

```
wardrobe-lab/
├── backend/
│   ├── pyproject.toml
│   ├── wardrobe_lab/
│   │   ├── main.py                 # FastAPI app factory, binds 127.0.0.1
│   │   ├── config.py               # paths, defaults, seeds (pydantic-settings)
│   │   ├── api/                    # one router per resource
│   │   ├── services/               # pipeline.py, collection.py, isolation.py, studio/ (resolve, media, render)
│   │   ├── analysis/
│   │   │   ├── base.py             # Analyzer protocol, Result types, registry
│   │   │   ├── normalise.py
│   │   │   ├── segmentation.py
│   │   │   ├── colour.py
│   │   │   ├── print_structure.py
│   │   │   ├── texture.py
│   │   │   ├── features.py
│   │   │   ├── similarity.py
│   │   │   └── colour_names.py     # fixed named-colour table
│   │   ├── styling/
│   │   │   ├── engine.py
│   │   │   ├── rules.py            # rule types
│   │   │   └── styling_rules.yaml  # default rules (owner-editable copy lives in data/)
│   │   ├── browser/                # the engine in the page: codecs, bridge, rpc, parity (0.17)
│   │   ├── experiments/
│   │   │   ├── base.py             # Experiment protocol, registry
│   │   │   └── e001_obsession/
│   │   ├── storage/
│   │   │   ├── db.py, models.py    # SQLAlchemy models
│   │   │   ├── files.py            # file store, EXIF stripping
│   │   │   └── migrations/         # Alembic
│   │   └── cli.py                  # reproduce, export-methods
│   └── tests/
│       ├── fixtures/synthetic.py   # generates test images with known answers
│       ├── analysis/ api/ styling/ experiments/
├── frontend/
│   ├── package.json, vite.config.ts, tailwind.config.ts
│   └── src/
│       ├── api/                    # generated client + types
│       ├── engine/                 # the browser engine: worker, client, codecs (0.17)
│       ├── design/                 # tokens, typography, primitives (Rule, Figure, Annotation…)
│       ├── figures/                # D3 components, one per figure type
│       ├── pages/
│       ├── studio/                 # storyboard editor, templates/, timeline, renderer, safe zones
│       └── experiments/e001_obsession/
├── data/                           # git-ignored
├── Makefile
└── *.md
```

## Analysis pipeline

Each item passes through a fixed sequence. Each step is an **analyzer**.

```
original ─▶ normalise ─▶ segment ─▶ colour ─┐
                                    print ──┼─▶ features ─▶ (collection) similarity, experiment metrics
                                    texture ┘
```

### Analyzer contract

```python
class Analyzer(Protocol):
    name: str                 # "colour.kmeans_lab"
    version: str              # "1.0.0"; bump on any output change
    requires: tuple[str, ...] # names of upstream analyzers
    default_params: Mapping[str, Any]

    def run(self, ctx: ItemContext, params: Mapping[str, Any]) -> Measured: ...
```

- `ItemContext` holds the normalised image (NumPy, sRGB uint8), the mask, the CIELAB conversion (computed once) and upstream results.
- `Measured` is a typed result (pydantic) with `values`, `units`, `status` (`ok` / `failed`), `failure_reason`, and the provenance: `analyzer`, `version`, `params`, `input_hash` (SHA-256 of the working image + mask), `duration_ms`, `created_at`.
- Analyzers are pure: no file or database access. The pipeline service loads inputs and stores outputs.
- Analyzers register themselves in a registry; the pipeline resolves order from `requires`.
- A stored result is reused only if analyzer, version, params hash and mask version all match (a mask version's file never changes). Otherwise it is recomputed. The SHA-256 of working image + mask file is stored as provenance.
- The pipeline runs in the background after upload and after every mask change; `POST /api/analysis/pending` catches up.

### Normalisation

So that measurements are comparable across photos taken at different distances and resolutions:

1. Apply EXIF orientation; convert to sRGB (embedded ICC profile honoured via Pillow `ImageCms`, otherwise assumed sRGB); drop alpha onto white.
2. Resize so the long side is **1024 px** (`INTER_AREA`). Record the scale factor. Smaller images are never upscaled; they are flagged `low_resolution`.
3. No white balance at this step (grey-world would distort the colours the experiment measures). Photographs in a photo session with an accepted grey card are corrected afterwards: see "Photo sessions and colour correction".

Scale-dependent metrics (motif size, motif density) are also reported relative to the item's bounding box, since a scarf photographed close up and a coat photographed whole differ in physical scale. This limitation is stated on the Methods page.

### Photo sessions and colour correction (`colour.correction`, v1.0.0)

Photographs taken in different light differ in colour for reasons that have nothing to do with the garments. M13 corrects that with an 18 % grey card, per *photo session* (`services/sessions.py`, `analysis/correction.py`).

- **Sessions are recorded.** The owner says which photographs share a light. The capture *date* is read from each original's EXIF (DateTimeOriginal, else DateTimeDigitized, else DateTime) at upload, or lazily for older uploads, and photographs in no session are grouped by date as a suggestion. Nothing is grouped without the owner. The time and place are never stored.
- **The card is measured.** The owner draws a rectangle on the card, in one of the session's photographs or in a separate card photo (normalised like any upload). The inner 70 % of the rectangle is checked: at least 16 px a side, under 0.5 % of pixels clipped (≥ 250 or ≤ 5 in any channel), L* ≥ 15, L* SD ≤ 4, and luminance of a 3 × 3 grid of blocks within 6 % of the mean. A failing card is stored as refused with the reason, and the previous accepted card, if any, stays current. Each attempt is a new card version (`session_cards`).
- **The correction.** In sRGB's linear RGB, with the card's mean `m` and luminance `Y`: white balance `w_c = Y / m_c`, exposure `e = Y_t / Y` with `Y_t = 0.1842` (L* 50), gains `g_c = e · w_c`. The gains multiply every pixel of each working image in the session, which is re-encoded to sRGB and stored as `items/<id>/corrected_c<card>.png` (`item_corrections`, with its SHA-256 and the share of pixels the correction clipped).
- **What uses it.** Isolation always runs on the uncorrected working image, so masks never change because of a card (P5). Colour, print and texture run on the corrected image when the item's session has an accepted card. Each result stores its `correction_id`, which joins the reuse key. A new card, or moving a photograph into or out of a session, re-measures the photographs affected.
- **Labels.** Every result's provenance has a `basis`: *colour-corrected (session …, card v…, No. … / card photo)* or *as photographed*. Similarity and Experiment 001 return a `basis` summary of their specimens and a note when a collection mixes the two.
- **Validation** (`tests/test_correction.py`, thresholds fixed before the first run): a chart of 18 coloured and 6 neutral patches under a warm tungsten cast (1.05, 0.80, 0.50) and a cool shade cast (0.70, 0.80, 0.98). After correction the neutral patches are within ΔE00 2 of their true values (measured: 1.41 and 1.35 at worst), every coloured patch is closer than before, and the coloured median is ≤ 3 (measured: 0.28 and 0.24, from 7.7 and 6.3). End to end (`tests/test_sessions_api.py`): a leopard print photographed under the warm cast measures within ΔE00 2.5 of the neutral photograph in every palette cluster after correction.
- **Limits** (also on the Methods page): a diagonal correction in sRGB linear RGB, not the camera's own space, so it neutralises the card exactly and other colours less so in light far from daylight; one card corrects one light; the exposure scale assumes the card and garment are lit alike; highlights already clipped stay clipped.

### Segmentation (`segmentation.grabcut`, v1)

All steps run on the working image (long side ≤ 1024 px). Every parameter is stored with each mask version; `cv2.setRNGSeed(42)` is set before every GrabCut call, so the same input gives the same mask.

1. **Backdrop model:** a 3 % band around the frame, converted to CIELAB. The backdrop is *plain* when the median ΔE (CIE76) of band pixels from the band median is ≤ 6.
2. **Initial rectangle:** pixels further than `max(12, 3 × median band spread + 6)` ΔE from the backdrop are candidates. A closing kernel (3 % of the short side) joins print fragments; the largest region's bounding box plus a 3 % margin is the rectangle. Fallback: a 5 % inset rectangle (flagged).
3. **GrabCut:** 5 iterations at a 640 px work size (camel-on-beige took 32 s at full size), then the mask is upscaled. The region spanned by the joined fragments is added back, so light stripes that match the backdrop are not lost inside the item.
4. **Edge refinement:** 2 further GrabCut iterations at full working size, limited to a ±4 px band around the edge.
5. **Cleanup:** open/close (5 px elliptical kernel), keep the largest component (plus any the owner painted as item), fill holes up to 1 % of the frame.
6. **Quality flags** (stored as measured data): coverage, edge contact, regions before cleanup, discarded share, *missed share* (strong-contrast pixels left outside the mask), backdrop plain/spread, item-vs-backdrop ΔE, low contrast (< 15 ΔE), rectangle source. Each flag that fires becomes a plain-language warning.
7. **Failure:** coverage outside 2–98 % of the frame or a uniform image. The failure is stored as its own version with a reason. A failed run becomes current only when the item has no good mask.
8. **Owner corrections:** a rectangle and/or *keep*/*remove* brush strokes (working-image pixels), optionally on top of a base version. They become a new version (`created_by = owner`). Strokes are absolute: they are enforced before GrabCut and again after cleanup. Any version can be made current again.

Measured on the synthetic fixtures (`tests/fixtures/scenes.py`): IoU 0.999+ on plain backdrops; zebra on cream (white stripes ≈ backdrop) only 0.31 automatically but flagged, and 0.998 after one frame and three strokes; camel on beige is flagged for low contrast, and reaches 0.9999 after correction.

Why GrabCut and not a neural model: it needs no model download, runs offline, is deterministic for a given input and is explainable on camera. A learned segmenter (e.g. a locally stored U²-Net) can be added later as `segmentation.<name>` without changing any downstream code.

`segmentation.grabcut` assumes **one item on a plain backdrop**. On a photograph of the owner wearing several garments in a room it keeps the body, other clothing, furniture and walls (on the owner's five mirror photographs it warned "busy backdrop" and "no clear item found", and four of the five palettes were a single near-black colour). That is why an automatic mask is never measured until the owner has reviewed it (below).

### Garment isolation (`segmentation.interactive`, v1.1.0) and review

The owner selects the one garment to measure in the Specimen page editor (`analysis/interactive.py`, `GarmentEditor.tsx`). An edit is an ordered list of operations in working-image pixels, applied to a base version (or an empty mask) and stored with the new version (`corrections.ops`), so the mask can be rebuilt exactly:

- `box`: the garment lies inside this frame; everything outside it is background.
- `click` include / exclude: fixes a disc (6 px) as garment or background. An exclude click also removes the selected region connected to it whose CIE76 ΔE from the click's colour is below 12 *and* nearer the click's colour than every colour sampled at an include click, so one click takes out a wall stripe or a trouser leg, and a click on a hand does not take the tan fur behind it (skin and tan are within ΔE 12). A later click wins over an earlier brush stroke.
- Previews: the editor sends the whole operation list after every change. The state after each prefix is kept in a small in-memory cache keyed by a digest of the image, base mask, parameters and operations, so a preview computes only the new operations (a brush stroke in milliseconds, a click in about a second on a 1024 px photo). The result equals a full recomputation (tested).
- `brush` add / erase, with a width: exact pixels, never second-guessed.
- `reset`: start again from an empty mask.
- `area` (v1.1): the selection becomes exactly a rectangle the owner draws over a representative section of the print, for a piece that cannot be isolated whole (the guided Analyse step offers it). Earlier operations no longer count and nothing is assisted. Every measurement then describes that section, and the Discover step names the pieces measured this way.

Each run of box and click operations re-runs GrabCut (seeded, 5 iterations at 800 px, edges refined in a ±3 px band) with the current mask as probable labels, everything outside the latest box as background and every click and brush stroke so far as fixed labels; only the regions holding an include click or brushed pixels are kept, and small holes are filled only if the owner removed nothing there, so a print's dark rosettes stay in. Brushes apply after it, exactly. With only brush operations no assistant runs: the fully manual workflow needs nothing automatic. The editor previews every change (`POST /items/{id}/masks/edit/preview`, nothing stored), with undo and redo (the whole list is resent, so undo is exact), zoom and pan, and four views: selection (tinted), original, mask, isolated.

Known limit, shown by a test: a backdrop colour that lies wholly inside the frame (a wall stripe with no example outside it) gives GrabCut nothing to learn it from, so it stays selected until one exclude click removes it.

**Review states** (`services/isolation.review_state`, returned as `item.isolation.review` with a note):

| State | Meaning |
|---|---|
| Awaiting isolation | No usable mask |
| Needs review | Automatic mask, not reviewed |
| Manually corrected | Drawn or corrected by the owner, not yet confirmed |
| Confirmed | Confirmed; measurements queued or running |
| Reanalysis required | Confirmed, but the stored measurements were made on another mask, image or method version; they are being re-run |
| Analysis complete | Confirmed and measured; counts in collection results |

Only a **confirmed** mask (`masks.confirmed_at`, recorded) is analysed (`pipeline.analyse_item` refuses otherwise), and only confirmed, measured specimens enter similarity, Experiment 001 and outfits (`similarity.current_inputs` returns "isolation not confirmed"). A new mask version starts unconfirmed, so editing a confirmed mask removes the specimen from every collection result until the new mask is confirmed; its old results stay stored. Confirming queues the analysis; similarity, findings and outfits are recomputed when next opened (their fingerprints change), the experiment status reads *outdated* until then, and Studio scenes pinned to the old values show as stale. Withdrawing a confirmation keeps the mask. `Settings.confirm_auto_isolation` treats automatic masks as confirmed: for the synthetic fixtures and tests only.

### Colour (`colour.kmeans_lab`, v1)

- Pixels inside the mask eroded by 3 px, to drop edge halos, converted to CIELAB (D65) with an exact NumPy implementation of IEC 61966-2-1 sRGB. Fewer than 500 pixels: failure, with the count.
- K-means is fitted on a seeded random subsample of up to 20,000 pixels: `KMeans(n_clusters=k, n_init=10, random_state=42)`.
- **k** is scored by mean silhouette over k = 2…8 on a seeded 5,000-pixel sample. The largest k within 5 % of the best score is chosen. Plain silhouette picked 2 colours (0.902 vs 0.877) for a leopard print and folded its 4 % brown centres into the ground. The owner can set k (1–12); the choice is stored as an override and kept through mask changes until reset.
- All item pixels are assigned to their nearest centre; centres are recomputed as the mean of their pixels.
- **Merging**, closest pair first, each merge recorded:
  - centres closer than ΔE₀₀ 3; or
  - *no gap* between two clusters. Their pixels are projected onto the line joining the centres; if the density midway is ≥ 0.75 of the lower density at the centres, it is one colour that K-means cut in two. Near black, sensor noise gives two "blacks" ΔE₀₀ 6 apart, so a fixed threshold can't catch this.
  - **Limit (v1.1.0):** the no-gap test sees colour only. A soft-edged print whose two tones share a hue (dark rosettes on tan fur, photographed by a phone) has no density gap and looks like shading, so the automatic k merges it to one colour; the merge is recorded and shown (on a real leopard-fur photo: #231B15 and #92795B, ΔE₀₀ 34, silhouette 0.70 for k = 2, merged). Telling shading from print would need the spatial pattern, which this method does not use. When the owner sets k, only the ΔE₀₀ 3 merge applies; in v1.0.0 the no-gap merge undid the owner's k as well (fixed in 1.1.0, test `test_owner_k_is_not_undone_by_the_no_gap_merge`). For fur and other soft-edged prints, check the palette and set k.
- Clusters are ordered by share. The largest is the *ground*, the rest *print*.
- Per cluster: Lab, sRGB, HEX (out-of-gamut flag), share, pixel count, median ΔE₀₀ spread, and the nearest CSS Color 4 named colour (`colour_names.py`, 139 names, duplicate spellings removed) with its ΔE₀₀.
- Also stored:
  - silhouette scores for every k;
  - an 8×8×8 CIELAB histogram (sparse, for similarity);
  - 600 seeded sample pixels with position, cluster and Lab (for the a*–b* figure and the Studio animation);
  - a ≤ 160 px label map PNG (artefact; 255 = outside the item).
- ΔE₀₀ (CIEDE2000) is implemented in NumPy and matches all 34 Sharma, Wu & Dalal (2005) test pairs to 10⁻⁴.

### Print structure (`print.structure`, v1)

Requires `colour.kmeans_lab` on the same mask (see "Dependent analyzers" below). On the mask eroded by 3 px:

- **Print layer:** each pixel is assigned to the nearest stored colour centre in CIELAB (the rule K-means uses); pixels not assigned to the ground cluster form the print layer.
- **Motifs:** connected components of the print layer (8-connectivity); components below 0.01 % of the item's pixels are discarded as noise. **Motif density:** components per 10,000 item pixels. **Motif size:** median and IQR of component areas, and the diameter of a circle of the median area.
- **Edge density:** Canny on L* scaled to 0–255, Gaussian σ = 1, L2 gradient, **fixed thresholds 30 / 60**; edge pixels ÷ pixels of the mask eroded by 5 px, so the outline never counts.
- **Contrast:** RMS contrast of L* (sd ÷ 100), Michelson between the 5th and 95th percentiles of L*, ΔE₀₀ between the ground and the darkest print colour.
- Stored for figures and the Studio: the edge map and the print layer (PNG), and up to 1,500 motifs as centroid and area.

*Changed while building (M6):* the plan said Canny thresholds from each item's median L* (the σ = 0.33 rule). That makes edge density incomparable across items, because a dark item gets much lower thresholds than a light one, and its fabric noise starts counting as print. Fixed thresholds mean the same thing for every item. Calibrated on synthetic steps: a sharp L* step of about 10 or more is an edge, steps of 8 or less are not, and noise up to σ = 3 L* adds no edges, on black fabric too (tested).

### Texture and complexity (`texture.glcm_fft`, v1.1)

- **Denoise (v1.1):** for the co-occurrence matrix and the entropy only, L* is smoothed with a Gaussian of σ = 1 px, mask-aware (Σ g·L·m ÷ Σ g·m, so the backdrop never bleeds into the item's edge). On the synthetic scenes re-saved as JPEG at quality 95, 85 and 75 the largest change fell from 0.70 to 0.10 bits for entropy and from 0.085 to 0.044 for GLCM homogeneity. The test bounds are 0.15 bits and 0.05. The cost is that independent per-pixel texture (finer than about 2 px) counts as noise: its GLCM contrast falls by more than 90 %, while 8 px stripes keep over 60 % of theirs. Prints in the GLCM contrast become smaller numbers overall (about half on the leopard fixtures).
- Grey-level co-occurrence matrix on L* quantised to 32 levels, distances {1, 4}, angles {0°, 45°, 90°, 135°}, masked pixel pairs only. Contrast, homogeneity, energy, correlation. Implemented in NumPy (no extra dependency) and tested against hand-computed matrices.
- Shannon entropy of the L* histogram (64 bins), in bits.
- FFT of an L* patch: **the largest square that fits entirely inside the item** (chessboard distance transform), mean removed, 2-D Hann window, on unsmoothed L*. **High-frequency energy (v1.1)** is an RMS amplitude in L* units: by Parseval, √(Σ power above 0.1 cycles/px ÷ (n² · Σ w²)), which divides out the window's loss of energy (tested on sines of known amplitude). The AC RMS of the whole patch is stored beside it, and so is the share of spectral energy above 0.1 cycles/px (v1.0's measure, kept for reference). Dominant period from the peak of the radially averaged power spectrum (rings ≥ 2), with its prominence (peak ÷ median ring). Periods with prominence below 3 are shown as "no clear repeat".
- Stored: the GLCM table (8 matrices' statistics), the radial profile, the patch position and a 128 px log-power spectrum image.

*Changed while building (M6):* the plan said a "masked, windowed patch". Masking inside the patch puts a hard edge (the item's outline) into the transform and adds energy at every frequency, so the patch is now a square fully inside the item.

### Dependent analyzers

An analyzer can `require` others. The pipeline runs them in dependency order and gives each the current result of what it requires on the same mask (`ItemContext.upstream`). The input result ids are part of the reuse key and are stored in the result's summary as `inputs`, so a dependent re-runs whenever its input changes: setting k in § 3 re-measures the print, and going back to automatic k reuses the earlier print result. If the input failed, the dependent stores a failed result that says why.

### Print Intensity Index

Computed on request from stored results (`GET /api/collection/print`), never stored. A specimen missing any weighted component gets no index (never a zero; E001 1.2 lists them and withholds the finding when fewer than 3 pieces are complete). Six metrics (edge density, motif density, RMS contrast, L* entropy, GLCM contrast, high-frequency energy) become z-scores within the collection (population sd); the index is Σ wᵢ·zᵢ ÷ Σ wᵢ, equal weights by default, set per request. It needs at least 3 specimens with every weighted metric, and a metric with no spread contributes z = 0. It is relative to the collection and changes when the collection does.

Fixed in v1.1 (M12): in v1.0 high-frequency energy was a *share*. On a plain item, where the print contributes almost no power, sensor noise and weave make up most of what is left, so the two plain test items scored 0.93 and 0.94 against about 0.23 for the leopard prints. Since v1.1 the index, similarity and styling rules use the RMS instead, which weights the share by the patch's total AC power: the plain black fixture scores 0.98 L* (its noise level), the prints 8–11 L*. The share is still shown, labelled as reference. Period values on plain items are still noise, which is why the UI shows "no clear repeat" when prominence is below 3.

### Several photographs per specimen (M14)

A specimen has one or more photographs (`photos`): a front, a back, or a close detail of the print, the kind recorded by you; one is primary and stands for it in lists. Normalisation, isolation, review and confirmation, grey-card correction and every analyzer run per photograph: masks, results and corrections carry `photo_id`, and item routes take `?photo=<id>` (none: the primary). The first photograph uses the item folder, `items/<id>/`, as every Phase 1 photograph did (migration 0010 turned each item's photograph into its primary photo, with the item's id as its own and the same files and results); later ones go in `items/<id>/photos/<photo id>/`.

Which photograph each part of a specimen's features comes from is a stated rule by kind (`services/views.py`), never by which measurement happened to succeed:

- **palette:** every front and back photograph (the full views); with neither, the primary;
- **print structure and texture:** the first detail photograph; with none, the primary if it is a front, else the first front.

A chosen photograph that is not confirmed or not measured makes the specimen wait (and says which photograph), rather than falling back to another view. The specimen's review state is that of its photograph most in need of you (awaiting isolation, needs review, manually corrected, reanalysis required, confirmed, analysis complete, in that order); the archive counts a specimen as needing review when any photograph does.

### Features and similarity (`features v2.0.0`, `similarity v1.2.0`)

Computed for the collection, not per item (`services/similarity.py`), from each specimen's current colour, print and texture results, on the photographs the rule above names. Specimens without all three are left out and listed with the reason. So is a specimen with any of the three from an older analyzer version ("measured with an older method version; run make remeasure"), because its numbers mean something else.

- **features v2** (M14) pools the palette over the full views: each colour cluster carries its pixel count, so a photograph weighs by the isolated area measured on it. Clusters are taken largest first; each joins the nearest pooled colour within 5 ΔE₀₀ that holds no cluster of the same photograph yet, else starts a new one. A pooled colour's centre is the pixel-weighted mean of its CIELAB centres and its share is its pixels over all pixels. Clusters of one photograph are never pooled with each other (the colour method already kept them apart). 5 ΔE₀₀ is not a new threshold: it is the distance at which two palettes already count a colour as shared, a stated choice rather than a measured one. Texture comes from the print photograph alone, so a detail photo changes texture but not the palette (tested). A specimen with one photograph has exactly its v1.2 features, so a collection of single-photograph specimens keeps features version 1.2.0, its fingerprints and its stored snapshots; the version reads 2.0.0 as soon as one specimen pools several photographs.
- **features v1.1**, per specimen (v1.1: high-frequency energy as RMS replaces the share):
  - palette: the colour clusters (CIELAB centre and share);
  - eight texture scalars: edge density, motif density, print scale = ln(1 + median motif diameter in px; 0 with no motifs), RMS contrast, L* entropy, GLCM contrast, GLCM homogeneity and high-frequency energy (RMS L*). They are standardised within the collection (population sd; sd 0 gives z 0), and the scaler is stored.
  - The CIELAB histogram stays in the colour result; v1 does not use it, because the palette EMD already compares colour distributions with a perceptual ground distance.
- **Palette distance:** Earth Mover's Distance between the two palettes, with shares as mass and CIEDE2000 as the ground distance (`cv2.EMD`, `DIST_USER`). It is in ΔE₀₀: the mean colour change of the cheapest way to repaint one palette into the other.
- **Texture distance:** Euclidean distance between the z-scored vectors. Since v1.2 a value the analyzer could not measure (the frequency measures need a square of at least 32 px inside the garment) stays missing: the scaler uses measured values only, and a pair's distance runs over the K′ features both specimens have, scaled by √(K ÷ K′). v1.1 used 0 for it, which reads as "no high-frequency energy", i.e. a plain garment.
- **Similarity:** S = 1 − (w_p · d_p ÷ max d_p + w_t · d_t ÷ max d_t) ÷ (w_p + w_t), where each max is the largest distance in the collection. Defaults are w_p 0.6 and w_t 0.4; weights are set per request. Scores are relative: adding a specimen can change every score. At least 3 specimens are needed.
- **Shared colours:** EMD flows between colours at most 5 ΔE₀₀ apart.
- **Near-duplicates:** pairs at or above a threshold. By default it is the upper Tukey fence of all pair similarities, Q3 + 1.5 × IQR. On a small collection the fence can be 1 or more, so no pair could ever be flagged (in the M7 end-to-end run it was 1.9). Then, since similarity v1.1 (decided 2026-12-21), the threshold is the 95th percentile of the pair similarities (NumPy's linear interpolation). Which rule was used is stored with the threshold (`rule`: `fence` or `p95`, with both values) and stated wherever the threshold appears: the Similarity and Compare pages, Studio comparison scenes and the redundancy finding. The fallback flags the top 5 % of pairs by construction, so on a small collection a near-duplicate means *most alike here*, not *alike in absolute terms*. The owner can set a threshold on any request, without recomputing.
- **Order:** average-linkage clustering on 1 − S, optimal leaf order (SciPy).
- **Map:** principal coordinates (classical MDS, i.e. PCA on the distance matrix 1 − S). Two axes, each with its share of the variation. It is deterministic, so no seed is involved; t-SNE stays a later option.
- **Snapshots:** every result above is stored in `collection_snapshots` under a fingerprint of method versions, weights and the input result ids, and reused while those are unchanged. Studio comparison scenes pin a snapshot and go stale when the collection's current fingerprint differs.
- **Known limitations:**
  - Edge density, motif density and print scale are counted in pixels at the photograph's scale. The same garment photographed from twice the distance has about four times the motif density and twice the edge density, and half the print scale. Nothing corrects for this without a physical reference in the photograph; compare pieces photographed at a similar distance (product shots with product shots), and read differences between a close-up and an outfit photograph with care. The labels say "at photo scale".
  - Sizes and frequencies are in working pixels. A crop that is resampled back to full size reads as a softer texture: in the test fixtures it lost to a different leopard item made with the same recipe. A plain crop into the garment is correctly the nearest neighbour. In the M7 end-to-end run, a crop of the coat photograph re-saved as JPEG (quality 92) was nearest on palette alone (0.995). At default weights it came second, 0.971 against 0.974, to a bag made with the same synthetic leopard recipe. Re-compression shifted the noise-sensitive texture features: L* entropy rose 0.2 bits (z +0.37) and GLCM homogeneity at distance 1 changed by z −0.18. texture.glcm_fft v1.1 denoises before those two measures (see Texture).

## The guided workflow (0.15)

The front page leads through Experiment 001 in four steps; every other page stays under *The lab (advanced)*.

| Step | Route | What it uses |
|---|---|---|
| Upload | `/upload` | `POST /items`, then type and print family per piece (`PATCH /items/{id}`, saved in order) |
| Analyse | `/analyse` | The automatic cut-out to confirm (`PUT …/masks/{v}/confirmation`, which measures), or a print section (`POST …/masks/edit` with one `area` operation, then confirm) |
| Discover | `/discover` | `GET /guide/discover` |
| Style | `/style` | `GET /outfits`, `POST /outfits/evaluate`; saving makes a storyboard (finding scene + outfit scene, captions written with value tokens) and downloads its export bundle |

`GET /guide/discover` (`api/guide.py`) returns four findings, each available or carrying its reason. **Palette** (measured): `collection_palette` (the Experiment 001 function: weighted k-means in CIELAB, seed 42, k 2–8 by silhouette) over every measured piece, each piece weighing 1/n, so large photographs do not dominate; a swatch is the heaviest extracted colour of its group, never an average. **Base & accent** (measured): a piece's largest colour is its base, every other colour an accent, unless the owner set otherwise in `colour_roles` (item, hex, role; `PUT /guide/colour-roles/{item}`, null removes it); the palette's groups split by role, so the two shares add to 1. **Prints** (recorded): share of printed pieces per family, each piece once; `GET /guide/swatch/{item}` crops the largest axis-aligned square inside the confirmed cut-out, centred on the distance-transform maximum, to a 320 px JPEG. **Shorts**: pieces whose category has the word "shorts", with per-piece colours and roles, their palette (from three measured) and print families. All need at least three pieces (`e001.MIN_N`); nothing is read from a snapshot. Every swatch and piece colour carries a `name`: the nearest CSS named colour (CIEDE2000, `analysis.colour.nearest_name`), written as words.

## Experiments as plug-ins

```python
@dataclass(frozen=True)
class ExperimentDef:                     # backend/wardrobe_lab/experiments/__init__.py
    id: str                              # "e001"
    number: str                          # "001"
    title: str
    question: str
    version: str                         # bumped when a finding changes for the same inputs
    required_analyzers: tuple[str, ...]
    collect: Callable[[Session, params], Collected]   # reads current results and records
    compute: Callable[[Collected], dict]               # pure: findings + profile
```

- `collect` gathers the current measured results (features v1 for every specimen) and the owner's records, and fingerprints them together with the experiment version and parameters (seed, permutations, null draws, reference date).
- `compute` is a pure function of that input. `services/experiments.run` stores its output as a `collection_snapshots` row (kind `experiment`, method = experiment id) keyed by the fingerprint, and reuses it while nothing changes.
- A finding carries `key`, `number`, `title`, `kinds` (every statement kind it rests on: escalation is measured × recorded), `status` (`ok` or `insufficient` with the reason), `value` and `display`, `unit`, `formula`, `reading`, `n`, the item ids behind it, labelled `stats`, and `chart` rows for the page and the Studio. The Studio and the Findings page draw only those stored values.
- Frontend experiments register their routes in `src/experiments/<id>_<slug>/index.ts`, listed in `src/experiments/index.ts`.
- Adding an analyzer or experiment requires no change to shared modules beyond registration.

### Experiment 001 (`e001_obsession`, v1.2.0)

v1.1: redundancy uses the similarity v1.1 threshold (95th-percentile fallback) and states the rule; it reads features v1.1.

v1.2: reads features v1.2 (missing values stay missing). The Print Intensity Index finding leaves out a piece with an unmeasured component and names it, says it is withheld when fewer than 3 pieces are complete (v1.1 raised an error there), and its reading states the camera-distance limit. Only confirmed specimens count.

**Status** (`GET /experiments/{id}/status`, computes nothing): *not computed* (no snapshot), *computing*, *failed* (the last computation raised), *outdated* (the latest snapshot's inputs differ from the collection now), *incomplete* (current, but specimens are left out for missing or unconfirmed measurements, or findings are withheld for too few pieces), *complete*. The masthead reads it and refreshes on navigation, after every write and after findings are computed, so it can no longer disagree with the Findings page.


Metric definitions are in `EXPERIMENTS.md`; the implementation is `experiments/e001_obsession/metrics.py` (pure functions, hand-checked in `tests/test_e001_metrics.py`) and `compute.py`.

- **Print pieces:** every specimen whose recorded print family is not `none` (unrecorded families count as print and are listed). Partner pieces are excluded from every print metric and listed as excluded.
- **Minimums:** 3 measured print pieces for measured findings; 3 recorded families for the family mix; 10 dated pieces with an index for escalation; 1 piece with wears and a date for wear rate. Below them the finding says what is missing; it never shows a number.
- **Collection palette:** identical colours are merged first (summed weight), then weighted k-means (seed 42, single-threaded so near-ties cannot flip between runs), k = 2…8 by silhouette.
- **Redundancy and distinctiveness** use similarity v1.1 with the default weights over the print pieces only, computed in memory (not stored as a separate similarity snapshot).
- **Print Intensity Index:** the M6 index with equal weights over its six metrics, z-scored within the print pieces.
- **Obsession Profile:** five percentiles, each against a seeded null reference (1,000 draws; escalation uses its 10,000 permutations), mid-rank, oriented so that higher means narrower or more repetitive than chance: palette concentration (H vs a flat Dirichlet over the same k), ground sameness (median ground ΔE00 vs grounds drawn from all the collection's colours), redundancy (textures re-paired at random with palettes, same threshold), escalation (ρ vs shuffled dates), family loyalty (Shannon H vs uniform families). No combined score.

## Styling rules engine

Rules live in YAML so they can be read on camera and edited in the UI (`styling/styling_rules.yaml` is the default; saved versions live in the database). An excerpt:

```yaml
version: 1
size: { min: 2, max: 4 }   # pieces per outfit
show: 12                   # outfits listed
rules:
  - id: a-complete-outfit
    kind: constraint            # constraint = hard filter, preference = scored
    description: "A complete outfit: a dress or jumpsuit, or a top with a bottom. A jacket or coat is never the top."
    checks:
      - complete_outfit: {}
  - id: one-statement-print
    kind: constraint
    description: "One printed garment leads the outfit; a second printed garment only when the two prints suit each other."
    checks:
      - count: { where: { print: true, type: garment }, max: 1 }
    unless: tonal-print-pairing # excused when this preference passes
  - id: tonal-print-pairing
    kind: preference
    description: "Prints may pair if every pair of them has ground colours within ΔE 12 and print intensities at least 1 SD apart."
    weight: 0.8
    checks:
      - colour_distance: { between: [{ print: true }, { print: true }], colour: ground, max: 12, require: all }
      - metric_difference: { metric: print_intensity, between: [{ print: true }, { print: true }], min: 1.0, require: all }
  - id: a-plain-break
    kind: preference
    description: "When two prints meet, a plain garment sits between them."
    weight: 0.6
    when: { where: { print: true }, min: 2 }   # applies only to two-print outfits
    checks:
      - count: { where: { print: false, type: garment }, min: 1 }
```

- **Separate from the design.** No rule, analyzer or experiment uses a colour of the site's palette (`frontend/src/design/tokens.ts`); a test reads the tokens and checks the analysis, styling and experiment code for each of them. A fixed colour in a rule (`colour_distance: { to: … }`) is for a preference the owner writes; the default rules have none. (Until 0.16.2 a default `oxblood-accent` preference scored outfits against the site's oxblood.) Charts choose their own display colours for rows that are counts; the analysis sends colours only when they were measured.
- **Garment roles** (`styling/garments.py`) are read from the words of the recorded category: one-piece (dress, jumpsuit), outer (jacket, coat, blazer), bottom (trousers, pants, jeans, skirt, shorts), knit (knitwear, sweater, cardigan) and top (shirt, blouse, top, bodysuit). `complete_outfit` passes with a one-piece or a top (knit included) and a bottom; it does not apply when a garment's category names no role, since nothing about that garment is guessed. The default rules allow one bottom, one jacket or coat, one knit and one other top, knitwear over a dress, and no dress with a shirt or a bottom.
- **Explanations** (`styling/explain.py`) are written for each outfit from its own trace: one sentence per rule it passed, naming its pieces (the owner's names, else print and category) and their measured colours as plain colour words (the nearest CSS name, grouped: `styling/words.py`). A rule that failed or did not apply writes nothing; a rule the owner wrote speaks in its own description. They are written when read, so saved outfits and Studio outfit cards use today's names, and the numbers stay in the trace (*Technical details*).

- **Check types** are a fixed, tested set: `count` (pieces matching a filter), `colour_distance` (CIEDE2000 between two pieces' ground colours or closest colours, or to a fixed colour), `metric_difference` (|difference| of the Print Intensity Index or a texture scalar) and `combination` (filters that must be present, pairs that must not meet) and `complete_outfit`. Filters use recorded fields only (`print`, `type`, `category`, `category_word`, `garment`, `print_family`); a piece with no recorded family counts as print, as in Experiment 001. The YAML picks and parameterises checks; it cannot run code. Validation reports the YAML line of each mistake.
- **Pair checks** pass when any pair meets the bound (`require: any`, default) or all pairs do; with no pair to compare they do not apply. A missing measurement makes a pair *unknown*, never a pass; a constraint that is unknown rejects.
- **Candidates** are every combination of `size.min`…`size.max` pieces from the pool (a recorded type and measured colours and print). Constraint checks that can only get worse as pieces are added (`count` with only `max`, `combination` `forbid`) prune every larger candidate, unless the constraint has an `unless`; pruned candidates are counted per rule. On 40 synthetic pieces: about 102,000 candidates in about 3 s, stored and reused.
- **Score** = Σ weight of passed preferences ÷ Σ weight of the preferences that apply (0–1); a preference applies unless its `when` count fails. Ties: fewer pieces, then catalogue numbers.
- **Trace:** every rule's status (pass / fail / does not apply / unknown) and outcome (passed, failed, excused, rejected), its contribution, and each value used, marked measured or recorded.
- **Print intensity** is the M6 index with equal weights, z-scored within the print pieces (partners have none).
- **Runs** are stored with a fingerprint of the rule text, engine version, and per measured specimen its records and result ids; a new rule version or a changed record or measurement makes a new run. Studio outfit scenes go stale when it changes.
- **Feedback** (worn / rejected / cleared) is recorded per set of pieces, as history, and never changes a measurement, a rule or a score.
- Output is always typed `opinion`; a Studio outfit of pieces the owner picked is marked *your choice* and scored by the same rules.

## Data model (SQLite)

| Table | Key columns |
|---|---|
| `items` | id (AUTOINCREMENT, = catalogue number, never reused), created_at |
| `photos` (M14) | id, item_id, kind (`front`/`back`/`detail`, recorded), is_primary, folder ("" = the item folder), created_at, sha256 (unique across the collection), original_filename, source_format, byte_size, source/working size, scale_factor, exif_orientation, had_icc_profile, had_alpha, low_resolution, normalise_version, captured_on, captured_on_checked, session_id |
| `item_records` (recorded) | item_id, name, type, category, print_family, brand, acquired_on, price, times_worn, notes, updated_at |
| `masks` (measured) | id, item_id, photo_id, version (per photograph), method (`segmentation.grabcut` / `segmentation.interactive`), method_version, params, corrections (rect and strokes, or the editor's ops), base_version, status, failure_reason, quality, input_sha256, duration_ms, created_by (`auto`/`owner`), is_current, created_at, confirmed_at (recorded: the owner's confirmation; migration 0009) |
| `storyboards` | id, experiment_id, title, format, ground, version (raised by every change; renders name it), voiceover_id, voiceover_offset_ms, voiceover_volume, created_at, updated_at |
| `scenes` | id, storyboard_id, position, template, duration_ms (0.1 s steps), entrance, transition (`cut`/`dissolve`/`wipe`), text_json (owner's words), bindings_json (pinned references), media_id, trim_in_ms, trim_out_ms, mute |
| `studio_media` (your footage) | id, sha256 (unique), kind (`video`/`photo`/`audio`), original_filename, original_ext, duration_ms, width, height, has_audio, had_location, created_at |
| `studio_exports` | id, storyboard_id, storyboard_version, kind (`mp4`), scope (`board`/`scene`), scene_id, format, settings (the frame plan), manifest, status (`receiving`/`encoding`/`done`/`failed`), progress, error, files, created_at, finished_at |
| `photo_sessions` (recorded) | id, name, notes, created_at. Photographs carry `session_id`, `captured_on` (date only) and `captured_on_checked` |
| `session_cards` (measured) | id, session_id, version, source (`item`/`upload`), source_item_id, source_photo_id, rect, method, method_version, params, status (`ok`/`refused`), refusal_reason, values (patch means, gains, exposure, checks), working_sha256, is_current, created_at |
| `item_corrections` | id, item_id, photo_id, card_id, sha256 of the corrected image, clipped_share, created_at |
| `analysis_results` (measured) | id, item_id, photo_id, mask_id, correction_id (null: as photographed), analyzer, version, params, params_hash, overrides (owner's), input_hash, status, failure_reason, values (deferred), summary (for lists), artefacts, duration_ms, is_current, created_at |
| `collection_snapshots` (measured) | id, kind (`similarity` / `experiment`), method (`similarity`, `e001`), method_version, fingerprint (unique), params, inputs (per specimen: item, colour, print, texture result ids), values (similarity: matrices, scaler, order, map, threshold; experiment: findings, profile, exclusions), duration_ms, created_at |
| `styling_rule_sets` | id, version (unique), yaml, sha256, is_active, created_at |
| `outfit_runs` (opinion) | id, rule_set_id, engine_version, fingerprint (unique), inputs (per specimen: records and result ids), stats, excluded, duration_ms, created_at |
| `outfit_recommendations` (opinion) | id, run_id, rank, item_ids, score, trace |
| `outfit_feedback` (recorded) | id, items_key (sorted ids), recommendation_id, verdict (`worn`/`rejected`/`cleared`), created_at |

Measurement, record and opinion live in separate tables, so they cannot be mixed by accident.

## API (summary)

| Method & path | Purpose |
|---|---|
| `POST /items` (multipart) | Upload one or more photos |
| `GET /guide/discover` | The guided Discover step: palette, base & accent, animal prints and shorts, each with its pieces, or why it is not available yet |
| `PUT /guide/colour-roles/{item}` | Set or clear the owner's base/accent choice for one measured colour of a piece |
| `GET /guide/swatch/{item}` | A square crop of the piece's print from inside its confirmed cut-out |
| `POST /items/{id}/photos` (multipart: file, kind) | Add another photograph of the specimen (back or detail) |
| `PATCH /photos/{id}` (kind, is_primary), `DELETE /photos/{id}` | Record a photograph's kind, make it primary, or remove it and what was measured on it (a specimen keeps at least one) |
| `GET /items`, `GET /items/{id}`, `PATCH /items/{id}`, `DELETE /items/{id}` | Collection CRUD and recorded fields |
| `GET /items/{id}/files/{kind}` | Serve working / thumb. The original is never served: it may contain location data |
| `GET /vocabulary` | Types, print families and category suggestions for recorded fields |
| `GET /items/{id}/masks` | Every mask version, with params, quality, outline polygons |
| `POST /items/{id}/masks/auto` | Re-run automatic isolation → new version |
| `POST /items/{id}/masks` | Submit corrections (rectangle, strokes, base version) → new version |
| `POST /items/{id}/masks/edit/preview`, `POST /items/{id}/masks/edit` | Garment editor operations (box, include/exclude clicks, brush/erase, reset) on a base version: the resulting mask as a PNG without storing anything; or stored as a new, unconfirmed version |
| `PUT/DELETE /items/{id}/masks/{version}/confirmation` | Confirm a mask (it becomes current and is measured) or withdraw the confirmation (nothing deleted) |
| `PUT /items/{id}/masks/current` | Make an earlier version current |
| `GET /items/{id}/masks/{version}/files/{mask\|cutout\|cutout_thumb}` | Mask PNG, transparent cutout, cutout thumbnail (immutable) |
| `POST /isolation/pending` | Queue automatic isolation for items without a mask |
| `GET /items/{id}/colour`, `POST /items/{id}/colour` | Current colour result; re-measure with the owner's k or automatic k |
| `GET /items/{id}/results/{rid}/files/{name}` | Result artefacts (e.g. the colour label map) |
| `POST /analysis/pending` | Queue isolation and analysis for items missing either |
| `GET /collection/summary` | Collection-level distributions |
| `GET /similarity?palette=&texture=&threshold=`, `GET /items/{id}/neighbours?k=`, `GET /similarity/compare?a=&b=` | Matrix, order, map and near-duplicates; nearest neighbours; a pair's palette flow, shared colours and texture features |
| `GET /experiments/{id}/status` | Where the findings stand: not computed / computing / complete / outdated / incomplete / failed, with counts and exclusions (computes nothing) |
| `GET /experiments`, `GET /experiments/{id}/findings?as_of=` | Registered experiments; every finding and the Obsession Profile on the collection as it is now (stored snapshot, reused while unchanged) |
| `GET/PUT /styling/rules`, `GET /styling/rules/default`, `POST /styling/rules/preview` | The active rules (each save is a new version), the shipped default, recommendations for unsaved rules |
| `GET /outfits`, `POST /outfits/evaluate`, `POST /outfits/feedback` | Recommendations with traces (stored run, reused while unchanged); the rules applied to pieces you chose; worn / rejected (recorded) |
| `GET/POST /sessions`, `GET/PATCH/DELETE /sessions/{id}`, `GET /sessions/suggestions` | Photo sessions: create, rename, add and remove photographs (re-measured in the background), delete one without cards; photographs in no session grouped by capture date |
| `POST /sessions/{id}/card`, `POST /sessions/{id}/card/upload` (multipart), `GET /sessions/{id}/cards/{version}/file`, `GET /items/{id}/corrected` | Mark the grey card in a session photograph or a separate card photo (accepted or refused with the reason); the card image; the corrected working image |
| `GET /methods` | Every method (normalise, segmentation, analyzers): version, parameters, limitations, runs, last run |
| `GET/POST /studio/storyboards`, `GET/PATCH/DELETE /studio/storyboards/{id}`, `POST /studio/storyboards/{id}/duplicate` | Storyboards with their scenes, version, voiceover and timeline |
| `POST /studio/storyboards/default?experiment=e001` | Build the default Experiment 001 storyboard (eight scenes) from current data |
| `POST /studio/storyboards/{id}/scenes`, `PATCH/DELETE /studio/scenes/{id}`, `PUT /studio/storyboards/{id}/order`, `POST /studio/scenes/{id}/update-bindings` | Scenes: template, text, duration, transition, clip and trim, mute; re-pin to current measurements |
| `GET/POST /studio/media` (multipart), `GET/DELETE /studio/media/{id}`, `GET /studio/media/{id}/{proxy\|audio\|photo\|poster}` | Your clips, photos and voiceover. Only the stripped copies are served, never the original |
| `POST /studio/renders`, `PUT /studio/renders/{id}/frames`, `POST /studio/renders/{id}/encode`, `GET /studio/renders/{id}`, `GET /studio/renders/{id}/files/{name}` | MP4 render: plan (409 if the board changed, 422 with reasons if blocked), receive frames, encode, progress, files |

## Content Studio

```
storyboard (scenes, order, durations, text, bindings pinned to result versions)
   │  resolve bindings ──▶ stored results / findings / records   (missing → "Not measured yet", export blocked)
   ▼
scene templates: render(sceneData, t, format, ground) → SVG     (pure: same inputs, same frame)
   │
   ├─ preview: requestAnimationFrame drives t; <video> elements for your clips
   ├─ PNG / SVG / transparent overlay: one t, rasterised via OffscreenCanvas
   └─ MP4: every frame at 30 fps → encoder ─▶ mux with clip audio + voiceover ─▶ data/studio/exports/
```

**Bindings, not copies.** A scene stores references, e.g. `{"item": 14, "result": 203, "analyzer": "colour.kmeans_lab", "version": "1.0.0"}`. The server resolves them for each preview and export, returning the values plus their provenance. Caption tokens (`{coverage}`, `{hex.1}`, `{n}`) resolve through the same path. A linter flags any digits typed outside a token. A binding whose result has a newer version is *stale*; one whose result is gone is *broken*, and blocks export.

**What analyzers must keep for the studio.** Templates animate real intermediate data, so analyzers store it alongside their values:
- `colour.kmeans_lab` (M4): a label map at ≤ 160 px and the sampled pixel coordinates;
- `print.structure` (M6): the edge map and motif centroids and radii;
- `texture.glcm_fft` (M6): tile-wise metric grids.

Nothing in Studio recomputes a measurement.

**Templates** live in `frontend/src/studio/templates/`, one component per template. Each declares the bindings it needs, its supported formats and the time-functions for its entrances. Shared parts are the frame, provenance line and safe-zone guard. Fonts are bundled and embedded in the SVG, so rendering is identical offline. The provenance line is added by the frame, not by each template, so it can't be left out.

**As built in M5 (stills).**
- Backend: `experiments/` registry (E001), `storyboards` and `scenes` tables (migration `0004`), `services/studio.py` (templates, pinned bindings, resolver), `api/studio.py`. Every scene response is already resolved: `status` (ok / stale / missing / broken), `issues`, `tokens` (value, kind, source), `sources` and the `data` the template draws. "Update to the current measurements" re-pins the bindings.
- Frontend: `src/studio/` holds formats and safe-zone presets, the token filler and linter, the manifest, motion functions, text layout and `SceneSvg.tsx`, which renders a scene as a pure function of (scene, format, ground, safe zone, t). Templates (`templates/`) return their element boxes too, so the safe-zone guard checks layout rather than pixels.
- Export runs in the browser: the SVG is rendered with `react-dom/server`, the photographs and the bundled fonts are inlined as data URLs, and it is rasterised on a canvas at the exact format size. Overlays omit the ground layer. The bundle (fflate zip) holds `png/`, `overlay/`, `svg/`, `captions.txt`, `sources.json` and `sources.txt`. Stills are downloaded rather than stored under `data/studio/exports/`; MP4 exports (M10) will use that folder.
- Text you type is checked: an unknown `{token}` blocks export, and a digit typed outside a token is flagged. Scenes with a missing or broken source cannot be exported, alone or in a bundle; stale scenes can, with a note in the manifest.

**Video pipeline (as built in M10; decision taken).** The browser renders frames from the same SVG templates as the preview and the stills; ffmpeg on the local backend does the rest. The frame-transfer question was settled for PNG runs, not a WebCodecs stream: templates settle after their entrance, so most frames repeat.
- *Timeline* (server): 30 fps; frames = round(duration × 30); a dissolve or wipe overlaps the previous scene by min(12, half of either scene) frames; total = Σ frames − Σ overlaps. Outside 30–60 s the length meter says so.
- *Plan*: `POST /studio/renders` names the board version it was made from (409 if it changed), refuses scenes with missing or broken sources (422 with one reason per scene), and returns per-scene frame counts, start frames and whether the scene sits over a clip.
- *Frames*: the browser sends each distinct frame once with its run length (deduplicated by SVG markup); the backend checks its size and writes a numbered PNG sequence, hard-linking repeats. Scenes over a clip are sent as RGBA overlays without ground or scrim.
- *Encode* (ffmpeg): a lossless segment per scene (x264 qp 0); over clips the overlay is laid on the trimmed proxy, scaled to cover and cropped, the clip's last frame held if it runs short; audio is mixed to WAV (clip sound at each scene's start unless muted, 50 ms fades; voiceover at its offset and volume; silence if nothing); segments are joined with concat for cuts and xfade for dissolves and wipes (timebase reset after each join), a 2 px hairline rides each wipe, and the result is encoded once: H.264 CRF 18, yuv420p, AAC 192 kbit/s 48 kHz stereo, `+faststart`, no metadata. Per-scene MP4s, optional overlay PNG sequences, `sources.json`/`.txt` and `captions.txt` go in a bundle zip.
- *ffmpeg* comes from the `imageio-ffmpeg` wheel (H.264 and AAC included), so there is no system dependency; `WARDROBE_LAB_FFMPEG` overrides it. Media are probed by parsing `ffmpeg -i`, since the wheel carries no ffprobe.
- *Ingest*: an H.264 proxy (30 fps CFR, short side ≤ 1080 px), `audio.m4a`, a poster, and for photos an upright `photo.jpg` without EXIF. Every copy is written with `-map_metadata -1` (global and per stream), `-map_chapters -1` and bitexact flags; `had_location` records whether the original carried coordinates (QuickTime `©xyz`, Apple location keys or GPS EXIF). The same file uploaded twice is one record.

The MP4's frames are deterministic, but encoder bytes can differ between machines; the manifest records the inputs, not a file hash.

**Storage.** Your clips, photos and voiceover go in `data/studio/media/<sha256>/`: `original.*`, `proxy.mp4`, `poster.jpg`, `audio.m4a`, `photo.jpg`. Renders go in `data/studio/exports/<export_id>/`, and bundles are zips of an export folder. Everything is git-ignored, nothing is served except proxies, posters and exports, and no file leaves the machine.

## Browser engine (0.17)

The public web app (ROADMAP, "Public web app") runs the analysis in each visitor's own browser, so no photograph is uploaded anywhere. It does not reimplement anything: the server's own Python code (`backend/wardrobe_lab/analysis`, `styling` and `browser`) runs in the page on Pyodide, Python compiled to WebAssembly, with the same NumPy, OpenCV, scikit-learn, SciPy, Pillow, pydantic and PyYAML.

**Why the pixels match.** Measured from the same pixels, the browser and the server give the same masks and the same values: the libraries compute the same thing in WebAssembly as natively. Two differences in Pyodide's Pillow would change the pixels themselves, so `wardrobe_lab/browser/codecs.py` replaces them:

| Step | Server (Pillow) | Pyodide's Pillow | The browser engine uses |
|---|---|---|---|
| JPEG decoding | libjpeg-turbo | IJG libjpeg 9 (differs by one or two levels in places, which moves masks) | libjpeg-turbo's decoder compiled to WebAssembly (`@jsquash/jpeg`), as a Pillow decoder; Pillow still parses the file, EXIF orientation and ICC profile |
| Colour profiles | LittleCMS | none | LittleCMS compiled to WebAssembly (`lcms-wasm`), with `ImageCms.profileToProfile`'s settings (perceptual intent, 8-bit RGBA, no flags) through `normalise.ICC_TO_SRGB` |

On the server nothing changes: `normalise` uses Pillow's LittleCMS when it is there (`PIL.features`), and the hook only when it is not.

**Pieces.** `browser/bridge.py` mirrors the server's steps without a database: `prepare` (ingest: normalise, working PNG, thumbnail), `isolate` and `refine` (automatic and corrected masks and their files), `analyse` (every registered analyzer in order, with the owner's parameters), `piece`, `recommend` and `evaluate` (the rule engine and the explanations). Working images and masks travel as PNG files, as the server stores them. `browser/rpc.py` is the worker's one entry point: a function by name, JSON arguments, files beside the JSON. The per-specimen feature functions (`palette_of`, `aggregate_palette`, `texture_features`) moved from `services/similarity.py` to `analysis/features.py` for this, unchanged and still re-exported there. A test checks that the engine imports nothing from the API, services, storage or SQLAlchemy.

In the frontend, `src/engine/` holds the worker (`worker.ts`: Python runs off the page's thread), its client (`client.ts`: typed calls, start-up stages, refusals apart from crashes), the codecs (`codecs.ts`) and the start-up shared with the Node check (`core.ts`). `npm run engine` (`make engine`) puts the runtime in `frontend/public/engine/`, not committed: `scripts/fetch-pyodide.mjs` downloads the official Pyodide 314.0.8 release from GitHub once, checks its SHA-256 and extracts the runtime and the 13 packages the engine needs (about 47 MB, resolved from Pyodide's lock file); `scripts/build-engine.mjs` packages the engine's Python files (deterministic zip, its SHA-256 in `manifest.json`, checked by the worker before use). Everything is served by the site itself: no CDN, no request to anyone else.

**Parity check** (`make engine-parity`, in CI). `backend/scripts/engine_parity.py` writes 14 cases, all synthetic: the five fixture scenes as PNG (one with the owner's frame, one with the owner's *k*), baseline and progressive JPEG, greyscale JPEG, JPEG with a Display P3 profile and an EXIF rotation, PNG with transparency, PNG with a Display P3 profile, WebP, a 4:4:4 JPEG detail and a file that is no image; and the server's results for them (`browser/parity.py`: every step, images as hashes of their decoded pixels, timings left out, then the rule engine over the five pieces). The engine runs the same cases in Node (`npm run engine:parity`) and in Chromium through the app's worker (`scripts/engine-parity-browser.mjs`, which also blocks and lists any request leaving the machine). `src/engine/compare.ts` requires every value to be equal, with two allowances. NumPy's FFT adds in a different order on different processors (between native SIMD builds as much as between native and WebAssembly), which changes the texture analyzer's power profile by about 1e-15 relative. So floats count as equal when they agree to 12 significant digits. A value rounded to 6 decimals that lies on a rounding boundary can also come out one step apart in the 6th decimal (CI's runner gave 200488.6248 where this machine gave 200488.624799), which counts as equal too. Only raw chart data (the power profile, colour histograms, correction gains) is rounded to 6 decimals; reported measurements, rounded to 4 or 2, get no such allowance. Both are stated choices, not measured thresholds, and the check reports how many values needed each. At 0.17.0, on this machine: 52,825 values, 52,801 identical, 24 within 12 significant digits (largest relative difference 1.0e-14), none one step apart, none different; the same on the owner's eleven real crops, run locally and never committed.

**Limits.** The first visit downloads about 48 MB (cached by the browser afterwards). A photograph takes about 5 s in Chromium on a laptop (most of it the colour clustering), longer on a phone. CMYK JPEGs are refused with a reason. HEIC is not decoded (as on the server without the optional plug-in); phones send JPEG to the browser's file picker. The web app (0.18, below) runs the whole local API on this engine; the rules form comes in W3.

## The web app (0.18)

The public web app runs the **local API itself** in each visitor's browser, so the interface, the endpoints and every response are the local app's own, and each visitor's wardrobe stays on their device.

```
page (React, HashRouter) ──fetch /api/…, <img src="/api/…">──▶ service worker (public/api-sw.js)
      ▲                                                               │ postMessage + MessagePort
      │ reply on the port                                             ▼
engine worker (src/engine/worker.ts) ◀── relay (src/web/boot.tsx) ◀── page
  Pyodide: wardrobe_lab.main.create_app + SQLite, data folder /data on IndexedDB
```

- **The same app.** `wardrobe_lab/browser/server.py` creates the app with `create_app`, as `make dev` does, on the data folder `/data` (database migrated on start, as the server does; every automatic mask waits for review). `handle()` drives one request through ASGI and returns once the reply is sent; background tasks (isolation and measurement after an upload) then run to completion, as uvicorn runs them. FastAPI runs synchronous code on worker threads through `anyio.to_thread.run_sync`, and the browser has none: `start()` replaces that one function with one that runs the code in place after letting the event loop turn once, so a reply reaches the page before its background work starts. Nothing else in the backend changes for the browser.
- **Requests.** The service worker answers every request the page makes to `/api/…`, including image URLs in `<img>` and CSS masks, by passing it, with a `MessagePort` for the reply, to the page, which hands it to the engine worker. Requests that arrive while the engine starts wait for it. One tab at a time (Web Locks), so two tabs never write the same data.
- **Storage.** `/data` (the SQLite database and every file, as in `data/` locally) is Emscripten's IDBFS: loaded from the browser's IndexedDB when the engine starts, saved after any change once no request or background work is running. The page asks the browser to keep the storage (`navigator.storage.persist`). *Your data* downloads the folder as one zip (`server.backup`: the database copied with SQLite's backup API, and every file), restores one (`server.restore`: checked to be a Lab backup with no path outside its folder, then migrated by `create_app` if older) or erases everything.
- **Packages.** The runtime adds Pyodide's FastAPI, Starlette, SQLAlchemy and their dependencies, and five pure-Python wheels Pyodide does not ship (pydantic-settings, python-multipart, alembic, Mako, python-dotenv), pinned to the server's versions and checked against PyPI's SHA-256 (`scripts/engine-packages.mjs`). The engine zip is now the whole `wardrobe_lab` package. Pyodide's FastAPI, Starlette, SQLAlchemy and pydantic are older than the server's; the parity check below is what shows they answer the same.
- **The interface.** `vite --mode web` (`make dev-web`, `make build-web` into `frontend/dist-web`) sets `WEB` (`src/web/mode.ts`): the four steps, a piece's page, *Your rules*, *Your data* and *Methods*; the lab's other pages, the Studio link, the Findings link and the similarity neighbours are left out; words about where photographs are kept say "this browser". Start-up shows each stage (`src/web/boot.tsx`). The local app is unchanged.

**Checks** (`make web-parity`, in CI). `backend/scripts/api_parity.py` records the server's responses to 87 requests a visitor's guided steps make, from upload (five synthetic photographs) through review, a frame and a brush correction, records, an owner *k*, a detail photograph, Discover and a colour correction, rules, outfits and their evaluation, every image the steps show, to deleting a piece. `src/engine/api.parity.ts` replays them against the local API in the engine (Node) and compares, after `browser.parity.canon_response` in both (timestamps and timings out; PNG images by decoded pixels; JPEG thumbnails, which Pyodide's Pillow encodes with IJG libjpeg instead of libjpeg-turbo and nothing measures, by size; floats as in the engine check). At 0.18.0: 38,302 values, 38,295 identical, 7 floats within 12 significant digits, none different. `scripts/web-e2e.mjs` then uses the built web app in Chromium through its interface: it starts the app, switches the browser **offline**, uploads, describes, confirms and measures five pieces, opens Discover and Style (every image loaded), checks the web pages with axe, and, back online, reloads (the wardrobe is still there) and downloads a backup, deletes everything and restores it; it fails on any request to anywhere but the site.

## Testing

| Layer | Approach |
|---|---|
| Analyzers | `tests/fixtures/synthetic.py` generates images with known properties: flat colour patches in set proportions, spot grids with set counts and sizes, stripes with set periods, black/white vs grey/grey prints, items on plain backdrops with known masks. Each test asserts the analyzer recovers the known value within a stated tolerance. |
| Colour science | sRGB↔Lab against reference values; CIEDE2000 against the Sharma et al. 34 test pairs. |
| Determinism | Run each analyzer twice and assert identical JSON; `make reproduce-fixtures` in CI (see "Reproducibility"). |
| Accessibility | `make a11y`: axe-core (WCAG 2.1 A and AA rules) and a keyboard pass (everything reachable by Tab, no trap, a visible focus ring) on every page, in Chromium, on the synthetic collection. |
| Browser engine | `make engine-parity`: the server's results on 14 synthetic cases against the engine in Node and in Chromium (see "Browser engine"); `tests/test_browser_engine.py` checks the bridge against the API's stored results and that the codecs change no pixel. |
| Web app | `make web-parity`: the guided steps' 87 requests answered by the local API in the browser as by the server, then the built web app end to end in Chromium, offline (see "The web app"); `tests/test_browser_server.py` covers `browser.server` (replies before background work, backup, restore, erase, refusals). |
| Speed | `make bench`: a 12 MP JPEG through normalise, isolation and the three analyzers; fails at 10 s or more per photo. |
| API | FastAPI `TestClient` against a temporary data directory; assert bind host is `127.0.0.1`. |
| Rules engine | One test per rule type; golden tests for full rule sets on a fixture collection. |
| Frontend | Vitest + Testing Library: statement-kind labels present, figure captions present, export sizes exact. |
| Real photos | A small owner-approved, never-committed "calibration set" for manual checks; results noted in `EXPERIMENTS.md` without images. |

## Reproducibility

`make reproduce` (`python -m wardrobe_lab.cli reproduce`, `services/reproduce.py`) re-runs every stored step from the files it started from and compares, without writing anything:

| Step | Re-run from | Compared |
|---|---|---|
| normalise | the original upload | working-image pixels |
| isolation | the working image, the stored parameters, and for owner masks the stored rectangle, strokes and base mask | mask pixels and quality figures |
| grey card | the stored card image, rectangle and parameters | status, refusal reason and every value |
| correction | the working image and the card's gains | corrected-image pixels |
| each analyzer | working image (the stored corrected image, checked against its hash, for corrected results) + mask, the stored parameters (owner overrides included) and the stored upstream results | values, summary and artefact images |
| similarity, experiments | the collection's current results, when the snapshot's fingerprint still matches | every stored value |
| outfit runs | the run's rule set and the current results, when the fingerprint still matches | stats, ranks, scores and traces |

Comparison is exact by default (`--rtol`/`--atol` allow a float tolerance, and the report states it). A step stored by an older method version is *skipped*, not failed, since a version bump declares a changed output; snapshots made from results that have since been replaced are skipped too. `--all` checks every stored mask and result version, not only the current ones. A changed upstream value shows as a difference both where it was stored and in every snapshot computed from it. Exit status 1 if anything differs.

`make reproduce-fixtures` runs it on a collection built from scratch by `backend/scripts/seed_fixtures.py`: five synthetic product photos uploaded through the API, one owner-corrected mask, one owner-chosen k, records, similarity, Experiment 001 at a fixed reference date, outfits and a storyboard. CI runs this on every push.

### Remeasuring after a method change

`make remeasure` (`python -m wardrobe_lab.cli remeasure`, `services/remeasure.py`) brings stored data up to the current method versions without overwriting anything:

1. It finds every item whose current result of a registered analyzer, on its current mask, is from an older version.
2. It re-runs those analyzers and every analyzer that depends on them, in dependency order, keeping owner overrides. The new results become current. The old results stay stored, so Studio scenes pinned to them show *stale*.
3. It recomputes the similarity snapshot at default weights, and each experiment with the parameters (reference date) of its latest stored run.
4. It writes a before → after report to `data/reports/remeasure-<time>.md` and `.json`: each re-run result's summary values, the near-duplicate threshold (with its rule) and pairs, and every finding. "Before" is the latest stored snapshot of the same kind, whatever version made it.

`ARGS=--dry-run` only lists what is outdated; `ARGS="--item 3"` limits it to some items. Outfit recommendations are not stored ahead of time: they use the new results the next time Outfits opens. After `remeasure`, `make reproduce` checks the new results and skips the old ones. Uploads after a version bump are measured with the new version straight away; until `remeasure` runs, items still on the old version are left out of similarity and Experiment 001, with the reason shown.

`export-methods` writes JSON with the software versions, every method and its parameters, and for each storyboard (one episode) every scene's sources: result ids, versions, parameters and owner overrides, mask parameters and corrections, snapshot parameters, and the styling rules' text and hash.

## Continuous integration

`.github/workflows/ci.yml`, on pushes to `main` and on pull requests: backend lint, types and tests on Python 3.11 and 3.13; frontend lint, types, tests and build on the Node version in `frontend/.nvmrc`; `make reproduce-fixtures`, the method export, a check that the generated API types match the backend, and `make bench`; `make a11y`; the browser engine's parity check in Node and Chromium (`make engine-parity`, with the Pyodide release cached between runs); and the web app's API parity and end-to-end check (`make web-parity`). Only synthetic fixtures are used.

## Extension points

- New analyzer: add a module in `analysis/`, register it, add synthetic tests.
- New segmentation method: register as `segmentation.<name>`; owner selects per item or globally.
- New experiment: add `experiments/eNNN_<slug>/` on both sides and a section in `EXPERIMENTS.md`.
- New Studio template: add a component in `studio/templates/` using the shared frame, declare its bindings, add a snapshot test per format.
- Later storage (cloud, multi-user) goes behind `storage/files.py` and `storage/db.py`; no analyzer touches storage.
