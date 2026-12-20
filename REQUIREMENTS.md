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

## 8. Exports

| ID | Requirement | Pri | Acceptance check |
|---|---|---|---|
| R8.1 | Export any figure as PNG at 1080×1920 (TikTok, 9:16) and 1080×1350 (Instagram, 4:5), plus SVG. | M | Files have the exact pixel size. |
| R8.2 | Export templates: Specimen Plate (one item), Palette Study, Print Index Ranking, Similarity Matrix, Collection Verdict, Outfit Card. | M | Each template exports. |
| R8.3 | Every export carries the figure title, data date, *n*, method note and kind of statement (measured / recorded / opinion). | M | Visual check; test on the SVG text nodes. |
| R8.4 | Text in exports stays inside the platform safe zone (no text in the bottom 20 % and right 12 % on 9:16). | S | Overlay guide in export preview. |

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

## Out of scope for the MVP

Automatic print-family classification, wearing photos (garments on a body), multiple users, cloud storage, a mobile app, and any purchase or affiliate features.
