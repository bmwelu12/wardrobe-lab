# Requirements

Scope: the MVP, which runs Experiment 001 ("Can you quantify an obsession?"). Each requirement has an ID and an acceptance check. **M** = must have for the MVP, **S** = should have, **L** = later.

## 1. Collection and upload

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R1.1 | Upload one or many photographs (JPEG, PNG, HEIC if Pillow can read it, WebP) by drag-and-drop or file picker. | M | Upload 20 files at once; all are stored and listed. |
| R1.2 | Store the original unchanged, plus a normalised working copy (see `ARCHITECTURE.md`). | M | SHA-256 of the stored original equals that of the uploaded file. |
| R1.3 | Reject duplicates by content hash and say so. | S | Uploading the same file twice yields one item and a notice. |
| R1.4 | Categorise each item: **type** (garment / accessory / shoe / bag), **category** (e.g. coat, dress, scarf), **print family** (leopard, cheetah, jaguar, zebra, tiger, snake, giraffe, cow, other, none), free-text **name** and **notes**. These are *recorded* fields. | M | Fields save, filter and appear on the item page labelled *recorded*. |
| R1.5 | Optional recorded fields: acquisition date, price, brand, times worn. | S | Fields save; any chart that uses them is labelled *recorded data*. |
| R1.6 | Edit and delete items. Deleting removes the original, the derived files and the results. | M | After deletion no file for that item remains in `data/`. |
| R1.7 | Read EXIF orientation and correct it; strip all EXIF from derived files. | M | A rotated phone photo displays upright; derived files carry no GPS tags. |

## 2. Background isolation

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R2.1 | Separate the item from its background automatically and produce a binary mask. | M | On the synthetic test set, mask IoU ≥ 0.95. On real photos on a plain background, the owner accepts the mask for ≥ 80 % of items without correction. |
| R2.2 | Show the mask overlaid on the photo, with its coverage (share of the frame) and a quality flag. | M | Item page shows overlay and figures. |
| R2.3 | Let the owner correct a mask: redraw the bounding box, mark "definitely item" / "definitely background" strokes, and re-run. | M | A corrected mask is stored as a new mask version; analysis re-runs on it. |
| R2.4 | Refuse to analyse when the mask is empty, covers < 2 % or > 98 % of the frame, and show why. | M | Test with a blank image produces a stored failure, not numbers. |

## 3. Colour analysis

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R3.1 | Extract dominant colours by K-means clustering of the item's pixels (mask only) in CIELAB. | M | Synthetic image of 3 flat colours in known proportions returns those 3 colours within ΔE₀₀ < 2 and proportions within ±1 %. |
| R3.2 | Report for each cluster: HEX, sRGB, CIELAB, share of item pixels, and a colour name from a fixed, documented list. | M | All fields present in the API response and the UI. |
| R3.3 | Choose *k* automatically (silhouette score on a fixed sample, *k* = 2…8) with a manual override; record which. | M | Stored result records `k`, `k_method`. |
| R3.4 | Merge clusters closer than ΔE₀₀ = 3, and record the merge. | S | Two near-identical synthetic colours come back as one cluster. |
| R3.5 | Show the colour distribution as a proportional bar and a position plot in CIELAB a*–b*. | M | Both charts render with captions and units. |
| R3.6 | Same input, same parameters → identical output (fixed seed). | M | Running twice yields byte-identical result JSON. |

## 4. Print structure

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R4.1 | **Print density**: (a) edge density (Canny edge pixels ÷ item pixels) and (b) motif density (connected components of the print layer per 10,000 item pixels at normalised scale). | M | Synthetic spot grids with 25, 100 and 400 spots return motif counts within ±3 %; plain image returns edge density ≈ 0. |
| R4.2 | **Contrast**: RMS contrast of L*, Michelson contrast between the 5th and 95th L* percentiles, and ΔE₀₀ between the ground colour and the darkest print colour. | M | A black/white synthetic print scores higher than a grey/grey one on all three. |
| R4.3 | **Visual complexity**: Shannon entropy of L*, mean GLCM contrast and homogeneity (4 directions, distance 1 and 4), and the share of spectral energy above a fixed spatial frequency (FFT). | M | Ordering on synthetic textures (flat < stripes < noise) holds for every metric. |
| R4.4 | Measure the print **scale**: dominant motif size (median component area, in pixels at normalised scale) and dominant spatial period (FFT peak). | S | Synthetic spots of two sizes are told apart. |
| R4.5 | Combine the metrics into one documented **Print Intensity Index** (z-scores within the collection, equal weights by default, weights configurable and shown). | S | Index is recomputed when weights change; the formula is printed under the chart. |

## 5. Similarity

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R5.1 | Compute a feature vector per item: colour (CIELAB histogram over the mask + cluster palette), texture (GLCM, entropy, edge density) and print scale. | M | Vectors stored with their analyzer versions. |
| R5.2 | Compute pairwise similarity: palette distance (Earth Mover's Distance over cluster colours, weighted by share) and texture distance (Euclidean on standardised features), combined with configurable weights. | M | An item compared with a slightly cropped copy of itself scores higher than with any other item. |
| R5.3 | Show a similarity matrix (ordered by hierarchical clustering) and, per item, its 5 nearest neighbours. | M | Both render; clicking a cell opens the two items side by side. |
| R5.4 | Flag near-duplicates above a configurable threshold. | M | Threshold change updates flags. |
| R5.5 | 2-D map of the collection (PCA; t-SNE later) with the method and seed stated. | S | Map renders and is reproducible. |

## 6. Collection findings

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R6.1 | Collection overview: item counts by type, category and print family (recorded); aggregate palette (measured); distributions of every print metric (measured). | M | Overview page renders with all figures. |
| R6.2 | Experiment 001 metrics as defined in `EXPERIMENTS.md` (palette concentration, redundancy, spread). | M | Each metric shows its value, formula and inputs. |
| R6.3 | Each finding links to the items behind it. | M | Clicking a bar filters the collection. |
| R6.4 | A "Methods" page listing every analyzer, version, parameters and the date of the last run. | M | Page lists all analyzers in use. |

## 7. Outfit recommendations

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R7.1 | Recommend combinations of 2–4 items using rules stored in a readable file (`styling_rules.yaml`), editable in the UI. | M | Changing a rule changes the recommendations. |
| R7.2 | Each recommendation lists the rules that fired, their scores and the measured inputs they used. | M | Every recommendation has a "Why" section. |
| R7.3 | Recommendations are labelled *styling opinion* everywhere, including exports. | M | Visual check; test asserts the label in the rendered component. |
| R7.4 | Non-print items (neutrals) can be added to make outfits complete. | M | A collection with neutrals produces mixed outfits. |
| R7.5 | Owner can mark a recommendation "worn" / "rejected". This is recorded data and never feeds back into measurements. | S | Feedback saved separately. |

## 8. Content Studio and exports

A section of the app (nav: **Studio**) that turns an experiment's real results into stills and short videos for TikTok and Instagram. It replaces the plain "Exports" page planned earlier.

**The rule above all others:** every number, swatch, outline, overlay and ranking in Studio output is read from a stored analysis result, finding or record at render time. Studio never invents, rounds into a different claim, or fills in a value. Where the data does not exist yet, the scene says so ("Not measured yet") and can't be exported until the data exists or the scene is removed.

### 8a. Truthfulness

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R8.1 | Each data-bearing scene is bound to stored results by reference: item ID, mask version, analyzer + version, finding ID. It does not hold copies of the values. | M | Test: changing a stored result changes the rendered text; deleting it blocks export. |
| R8.2 | Bindings are pinned to the versions current when the scene was made. A newer result marks the scene *stale* with "Update to v2" rather than changing silently. | M | Test: re-analysing an item flags dependent scenes. |
| R8.3 | Measured values enter captions only through inserted value tokens (e.g. `{coverage}`, `{hex.1}`). A typed number in free text is flagged ("this number is not linked to a measurement"). | M | Test on the caption linter. |
| R8.4 | Every frame carries its statement kind. Measured, recorded, styling opinion and the owner's own words are marked as in the app. Outfit scenes are always *styling opinion*; a manual override is *your choice*. | M | Snapshot test on each template's footer. |
| R8.5 | Each export bundle includes `sources.json` and `sources.txt`: every value shown, with its source (result ID, analyzer, version, params hash, date). | M | Test: every token in the storyboard appears in the manifest. |
| R8.6 | Pattern overlays and magnified crops show only what an analyzer measured (edge map, motif detections, tile metrics), on the real working image. A crop chosen by hand is labelled *chosen by you*. | M | Template review; test that an overlay needs a result to render. |

### 8b. Templates

Every template exists in all three formats and both grounds (ivory, espresso). Each animation is a pure function of time, so preview and export show the same frames.

| ID | Template | Data it reads (milestone that produces it) | Pri |
|---|---|---|---|
| R8.7 | Experiment title card: number, title, question, subtle entrance | Experiment definition (now) | M |
| R8.8 | Garment specimen card: isolated photo, catalogue number, category, palette, key measurements, annotations | Record, mask (M3); palette (M4); print metrics (M5) | M |
| R8.9 | Colour extraction, animated: photo → sampled pixels gather into clusters → swatches with HEX and % → consolidated collection palette | `colour.kmeans_lab` result and its low-res label map (M4) | M |
| R8.10 | Pattern analysis: magnified sections, density / contrast / complexity overlays | `print.structure`, `texture.glcm_fft` results and edge / motif maps (M5) | M |
| R8.11 | Garment comparison: two or more items side by side, distances and shared colours | Similarity (M6) | M |
| R8.12 | Collection insight: one finding with *n*, formula note and figure | Experiment 001 findings (M7) | M |
| R8.13 | Outfit application: the outfit, the rules that fired, and the score trace; manual overrides | Outfit recommendations (M8) | M |
| R8.14 | Closing card: sign-off, series name, next experiment teaser (owner's words) | none | M |

### 8c. Storyboard and video

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R8.15 | A storyboard is an ordered list of scenes. You can drag to reorder (keyboard alternative), set duration (0.5–15 s, 0.1 s steps), edit text, and choose an entrance animation and a transition from a small fixed set. | M | UI tests including keyboard reorder. |
| R8.16 | A scene can be a template, your own video clip (trim in/out) or photo, or a template laid over your clip on the espresso ground. | M | E2E: upload a clip, trim it, overlay a title. |
| R8.17 | Optional voiceover: record in the browser or upload an audio file, place it on the timeline, adjust its volume. Clip audio can be muted. | S | E2E with a generated test tone. |
| R8.18 | Live preview with play/pause/scrub at 30 fps, a total-length meter, and a warning outside 30–60 s. | M | UI test of the meter; manual playback check. |
| R8.19 | The default Experiment 001 storyboard, in order: opening hook, collection intro, data collection, computational analysis, colour extraction, pattern findings, outfit application, closing title card. Hook and data collection start as *your footage here* placeholders. Placeholders and scenes without data block export until replaced or removed. | M | Test: default board built from a fixture collection; export blocked with a list of reasons. |
| R8.20 | Storyboards are saved and versioned; duplicate a board to try another cut. | S | API test. |

### 8d. Export

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R8.21 | Formats 1080×1920 (9:16), 1080×1350 (4:5), 1080×1080 (1:1). | M | Exact pixel sizes. |
| R8.22 | PNG of any scene (still frame at a chosen time); SVG of static templates. | M | Size test. |
| R8.23 | MP4 (H.264, 30 fps, AAC audio) of one scene or the whole storyboard. | M | ffprobe test: size, fps, duration ±1 frame. |
| R8.24 | Transparent PNG overlays (text, annotations, swatches without the ground) for compositing in CapCut, optionally as a numbered frame sequence per animated scene. | M | Test: alpha channel present and background pixels fully transparent. |
| R8.25 | Downloadable bundle (zip): chosen PNGs, MP4s, overlays, `sources.json`/`sources.txt`, captions text. | M | Test of the zip contents. |
| R8.26 | Safe zones: per-platform presets (TikTok, Reels, Feed 4:5, Square), shown as an overlay in preview. Text and data outside the safe zone are flagged before export. Preset margins are editable, because platform interfaces change. | M | Test: a text box crossing the zone raises a warning. |

### 8e. Privacy

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R8.27 | Your clips, photos and voiceovers stay in `data/studio/`, on this machine only. | M | Same tests as N2. |
| R8.28 | Metadata, including phone GPS/location atoms in MOV/MP4, is stripped from every stored proxy and every export. Originals are kept but never served. | M | Test: location metadata present in the source fixture and absent from the proxy and the export. |

## 9. Non-functional

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| N1 | Runs locally on macOS and Linux with one setup command. | M | `make setup && make dev` on a clean machine. |
| N2 | No runtime network access; API bound to localhost. | M | Test asserts bind address; app works offline. |
| N3 | Full analysis of one 12-megapixel photo in < 10 s on a laptop CPU. | S | Timed in `make bench`. |
| N4 | Analysis results reproducible: `make reproduce` passes after a fresh clone + data restore. | M | CI runs it on the synthetic fixture set. |
| N5 | Test coverage ≥ 85 % for `analysis/` and the rules engine. | S | Coverage report. |
| N6 | Accessible: keyboard navigation, text contrast ≥ 4.5:1, charts have text alternatives (data tables). | M | Axe check on main pages. |
| N7 | Experiments are plug-ins; adding one does not change shared modules. | M | Code review against `ARCHITECTURE.md`. |

## 10. Phase 2: better measurement

Proposed with the Phase 2 plan in `ROADMAP.md` (M12–M16). **M** = must have for Phase 2, **S** = should have.

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| P1 | A method change never overwrites a stored result: it is a version bump, `make remeasure` writes new versions, and its report shows each finding before and after. | M | `remeasure` then `reproduce` on the seeded collection; the report lists every changed value. |
| P2 | Plain items no longer score highest on high-frequency energy. | M | Texture fixture ordering test. |
| P3 | The near-duplicate threshold is always ≤ 1 and the UI names the rule used. | M | 5-item fixture flags its known pair. |
| P4 | Grey-card correction makes the card neutral and is refused for a clipped or uneven card; every colour result says whether it was corrected. | M | Synthetic-cast tests; API and UI labels. ✔ M13 |
| P5 | Isolation masks do not change when correction is turned on. | M | Mask identical before and after. |
| P6 | Several photos per item, with an aggregation rule that is stated and tested; Phase 1 data migrates unchanged. | M | Migration identity via `make reproduce`; hand-computed aggregates. |
| P7 | A learned segmenter is optional, downloaded once with a checked hash, never at runtime, and the Lab works without it. | M | CI without the model passes; a test asserts no network access during analysis. |
| P8 | Print-family suggestions are marked *suggestion*, show leave-one-out accuracy, and never fill a field without your action. | M | API and UI tests. |
| P9 | Every Phase 2 method appears on the Methods page and in `export-methods`, with its parameters and limitations. | M | Tests on both. |

## Out of scope for the MVP

Automatic print-family classification, wearing photos (garments on a body), multiple users, cloud storage, a mobile app, and any purchase or affiliate features. In the Studio: posting directly to TikTok or Instagram, a music library (licensing), automatic speech-to-text captions (possible later with a local model), and free-form motion design. Animations come from a fixed, tested set.
