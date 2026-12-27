# Roadmap

> **Status:** Phase 1 approved on 2026-12-20. M1–M11 and the Content Studio plan approved: Phase 1 complete. Phase 2 plan (M12–M16) approved on 2026-12-21. M12 and M13 approved on 2026-12-21; 0.13.1 fixes merged on 2026-12-22; M14 approved and merged on 2026-12-22. 0.15.0 (guided workflow) merged on 2026-12-23; 0.15.1 (replace or delete a piece) built, awaiting your review.

## Phase 0 — Foundations (this document set)

AGENTS, README, REQUIREMENTS, DESIGN, ARCHITECTURE, ROADMAP, EXPERIMENTS. ✔

## Phase 1 — MVP for Experiment 001 (proposed implementation plan)

Each milestone ends with passing tests and something visible. They are in build order; each depends on the one before.

### M1 — Skeleton and design system ✔
- Monorepo layout (`backend/`, `frontend/`, `Makefile`), `pyproject.toml` (FastAPI, SQLAlchemy, Alembic, OpenCV-headless, Pillow, NumPy, scikit-learn, PyYAML, pytest, ruff, mypy), Vite + React + TS + Tailwind + D3 + Vitest.
- `.gitignore` for `data/`; API bound to `127.0.0.1`; health route; OpenAPI → TS client generation.
- Design tokens in Tailwind, bundled fonts, primitives: Masthead, Nav, Rule, Figure, Table, Annotation, Finding, StatementMarker, Button, Input.
- A static "style sheet" page showing every primitive, for design review before any feature work.
- **Checkpoint:** design review of the style sheet page.

### M2 — Collection: upload, storage, records ✔
- Upload (multi-file), SHA-256 dedupe, EXIF orientation + stripping, normalised working copy (1024 px long side, sRGB).
- SQLite schema + Alembic migration; items and recorded fields CRUD; delete removes files.
- Archive page (catalogue list, filters by type/category/print family) and Specimen page (photo, recorded fields).
- Tests: storage round-trip, hash check, EXIF GPS removed, API CRUD, localhost bind.

### M3 — Background isolation ✔
- `segmentation.grabcut v1` with border model, auto rectangle, cleanup, quality flags, failure states.
- Mask overlay on the Specimen page; correction tool (rectangle + foreground/background brush) → new mask version.
- Synthetic fixtures with known masks; IoU ≥ 0.95 test.
- **Checkpoint:** try on 5–10 of your real photos to tune the photographing protocol before you shoot the whole collection.

### M4 — Colour analysis ✔
- Colour science module (sRGB↔Lab, CIEDE2000 with the Sharma test pairs), colour-name table.
- `colour.kmeans_lab v1`: silhouette k, merging, shares, HEX, histogram; also stores the low-res label map and sampled pixel positions the Studio animation needs.
- Pipeline service with the analyzer registry, provenance and result caching.
- Figures: palette strip, a*–b* plot, palette table. Methods page (first version).
- Tests: known-proportion fixtures, determinism.

### M5 — Content Studio I: stills ✔
- Studio nav section; scene frame with provenance line; safe-zone presets and overlay; ivory and espresso grounds; three formats.
- Binding resolver (scenes come back resolved from `/api/studio/…`), pinned versions, stale/broken states, caption tokens and the typed-number linter.
- Templates with data available by then: experiment title card, specimen card (isolation, palette), colour extraction (static and animated, previewed in the browser), closing card.
- Export: PNG, SVG, transparent PNG overlay, zip bundle with `sources.json`/`sources.txt`.
- Tests: exact sizes, alpha in overlays, the linter, the manifest covering every token, blocked export on missing data, the safe-zone guard.
- **Checkpoint:** you make the first real Experiment 001 stills (title, specimen cards, colour extraction) from your own collection.

### M6 — Print structure and complexity ✔
- `print.structure v1` (edge density, motif density/size, contrast) and `texture.glcm_fft v1` (GLCM, entropy, FFT), storing edge maps, motif positions and tile grids.
- Specimen page "Print" section with annotated figures; collection strip plots per metric; Print Intensity Index with editable weights.
- Studio: pattern-analysis template (magnified sections, measured overlays); print measurements on specimen cards.
- Tests: spot grids, stripes, flat/noise ordering, GLCM hand-computed cases.

### M7 — Similarity ✔
- `features v1`, `similarity v1` (EMD palette + texture distance, configurable weights), collection snapshots.
- Similarity matrix (clustered order), nearest neighbours, near-duplicate flags, side-by-side compare, PCA map.
- Studio: garment comparison template.
- Tests: self-vs-cropped-self ranks first; weights change results as expected.

### M8 — Experiment 001 findings ✔
- Experiment plug-in system and `e001_obsession`: every metric in `EXPERIMENTS.md`, null references, permutation test for escalation.
- Findings page: one section per metric with formula, *n*, statement kind, linked items; Obsession Profile figure.
- Studio: collection insight template, one per finding.
- Tests: each metric on a fixture collection with hand-computed answers.

### M9 — Outfit recommendations ✔
- Rule types, YAML loader with validation, default `styling_rules.yaml`, candidate generation (2–4 items, pruned by constraints), scoring and traces.
- Outfits page: outfit cards marked *styling opinion* with "Why" traces; rules editor with live preview; worn/rejected feedback (recorded).
- Studio: outfit application template (reasoning trace, manual override marked *your choice*).
- Tests: one per rule type, golden test for the default rule set.

### M10 — Content Studio II: storyboard and video ✔
- Storyboard editor: scene list with drag and keyboard reorder, durations, text, entrance/transition choice, length meter (30–60 s), saved and duplicable boards.
- Your media: upload clips and photos (metadata and location stripped, H.264 proxies via local ffmpeg), trim, template-over-clip scenes; voiceover by in-browser recording or upload.
- Live preview with play, pause and scrub.
- Default Experiment 001 storyboard (eight scenes) built from current data, with *your footage here* placeholders.
- Export: MP4 per scene and full sequence, overlay frame sequences, bundle with captions text.
- Tests: ffmpeg-probed size/fps/duration, location metadata removed from fixture MOV, export blocked with placeholders, keyboard reorder, default board from a fixture collection.
- **Checkpoint:** you cut the Experiment 001 Reel end to end.

### M11 — Reproducibility and polish ✔
- `make reproduce` (re-run all analyses, diff against stored results), `cli export-methods` (JSON of all methods and parameters for each episode).
- CI on GitHub Actions: lint, type-check, tests, reproduce on synthetic fixtures (no real photos ever in CI).
- Accessibility pass (axe, keyboard), performance check (< 10 s per photo), README quick start verified on a clean machine.

## Phase 2 — Better measurement (proposed implementation plan)

Goal: measurements you can trust on real photographs, and the fixes Phase 1 found. Same rules as Phase 1: build order, passing tests and something visible at the end of each milestone, and your approval between milestones.

**How changed methods are handled.** Any change to a method's output is a version bump. Stored results are never overwritten: `make reproduce` skips (does not fail) results from an older version, a new `make remeasure` re-runs them as new versions, and its report shows every finding's value before and after. Studio scenes pinned to the old results show *stale* until you update them, as now.

### M12 — Method fixes from Phase 1 ✔
- `texture.glcm_fft v1.1`: high-frequency energy weighted by total AC power, so plain items stop scoring highest (ARCHITECTURE.md, "Known limitation"). A light, stated denoise before L* entropy and GLCM homogeneity, so a JPEG re-save moves them less.
- `similarity v1.1`, near-duplicate threshold: on small collections the Tukey fence (Q3 + 1.5 × IQR) can exceed 1, so nothing is ever flagged. Proposal: when the fence is ≥ 1, fall back to the 95th percentile of pair similarities, and say which rule was used wherever the threshold appears.
- `make remeasure` (CLI `remeasure`): re-runs outdated steps in dependency order, keeps the old versions, and writes a before → after report of results and findings.
- Tests: plain items rank below prints on high-frequency energy; a JPEG re-save stays within a stated distance; the near-duplicate in a 5-item fixture is flagged; `remeasure` then `reproduce` passes on the seeded collection.
- **Checkpoint:** the before/after report on your own collection.

### M13 — Photo sessions and grey-card colour correction ✔
- Photo sessions: you group photos into sessions (same light, same day). Capture dates read from the original at upload can suggest the grouping; a date only, never a time or place.
- Grey card: in one photo per session you draw a rectangle round the card. The card patch is checked for clipping and evenness, and refused with a reason if it fails.
- `colour.correction v1`: per-channel gains in linear RGB that make the card neutral, plus an exposure scale to the card's nominal lightness. Applied to every photo in the session as a corrected working image; the uncorrected one is kept, and isolation still runs on the uncorrected image, so masks don't change.
- Colour, print and texture run on the corrected image when one exists. Every result says *colour-corrected (session, card photo)* or *as photographed*; findings and similarity say when a collection mixes the two.
- Tests: synthetic colour casts (warm tungsten, cool shade) on reference patches. After correction the neutral patches land within ΔE00 2 of neutral and the coloured patches move closer to their true values (thresholds fixed before the test is written); clipped and uneven cards refused; correction covered by `make reproduce`.
- **Checkpoint:** you photograph one session with a grey card; we compare palettes before and after.

### Fixes after the visual review (0.13.1) ✔
- Garment isolation editor (`segmentation.interactive`), review states, measurement of confirmed masks only, backup before migrations.
- Outfits HTTP 500 (concurrent first computations), editorial empty state.
- One findings status for the whole app (`/experiments/{id}/status`).
- Audit: missing texture values no longer read as zero (features/similarity 1.2, e001 1.2); camera-distance limit documented and labelled.
- M14 resumes after this; its migration becomes 0010.

### M14 — Several photos per item ✔
- Data model: a `photos` table (front, back, detail; one primary). The migration makes each item's existing photograph its primary photo with the same files and results, so `make reproduce` gives identical answers on Phase 1 data.
- Add photos to a specimen; isolation, correction and analysis run per photo.
- `features v2`, per-item aggregation with a stated rule: colour shares from the full views (front and back), weighted by mask area; print structure and texture from the detail photo when there is one, otherwise the front. Similarity and Experiment 001 use the aggregates (version bumps, shown in the `remeasure` report).
- Specimen page: a photo strip, sections per photo, and an aggregate that names the photos it used. Studio specimen cards let you pick the photo.
- Tests: migration identity; aggregation against hand-computed values; a detail photo changes texture but not palette shares.
- **Checkpoint:** back and detail photos for three pieces.
- Built (0.14.0): migration 0010; per-photo isolation, confirmation, correction and analysis behind `?photo=`; `features` 2.0.0 (1.2.0, unchanged, for single-photograph collections); photo strip, per-photo sections and the aggregate on the Specimen page; specimen-level review in the archive; sessions hold photographs; Studio single-specimen scenes choose their photograph. The pooling distance reuses the shared-colour distance (5 ΔE₀₀) rather than adding a threshold.

### Guided workflow for Experiment 001 (0.15.0) ✔
- One path, Upload → Analyse → Discover → Style, for producing the first video without the terminal or the technical pages; everything else stays under *The lab (advanced)*.
- Analyse offers a rectangular print section when automatic isolation fails (`segmentation.interactive` 1.1 `area`), and one button confirms and measures.
- Discover: five headline findings in plain English from `GET /guide/discover`, read from the Experiment 001 snapshot; unsupported ones hidden with their reasons in *Technical details*.
- Style: an outfit around a finding, saved as a storyboard and exported in one click.
- Not a new milestone: no new measurement, and M15–M16 are unchanged.

### Discover refinement (0.16.0) ✔
- Four findings in swatches and percentages, each exportable: colour palette (each piece counts equally), base & accent colours with owner corrections, animal prints counted by piece with print crops, and shorts.
- Wear frequency and TikTok references removed from the interface; method details hidden by default.
- Styling: never two jackets; shorts and skirts go with anything.

### M15 — Optional learned segmenter
- Since 0.13.1 the editor already speaks the prompt language of promptable segmenters: a frame and include/exclude points. M15 adds a local model as an optional *assistant* behind the same operations, so the editor, the stored operations and the manual workflow do not change.
- Candidates, from the investigation in 0.13.1 (not benchmarked yet; the cloud session could not download weights): **MobileSAM** (Apache-2.0 code and weights; about 40 MB; image encoder light enough for a laptop CPU; exported to ONNX by the community) and **SAM 2.1 tiny/small** (Apache-2.0; about 150–180 MB; PyTorch, ONNX exports exist; better edges, heavier). Both are promptable by box and points. Clothing-parsing models (e.g. SegFormer trained on ATR/LIP) would label garments without clicks, but their training data carry research-only licences: check before use. No option needs a network call at runtime.
- `segmentation.<model> v1` on ONNX Runtime (CPU), as an optional install (`pip install -e "backend[segmenter]"`). `make model` downloads one pinned model file once, checks its SHA-256 and stores it under `data/models/`. Nothing downloads at runtime, and the Lab works fully without it.
- Model choice at the start of the milestone, after a licence check: a small U²-Net-family model (a few MB) or a larger, more accurate one (about 170 MB). Chosen on IoU against the synthetic fixtures and your calibration set, within the 10 s per photo budget.
- Per item: run either method, compare the two masks side by side (IoU between them, quality warnings), and pick one. The mask records its method, and the correction tool works on either.
- Determinism: fixed thread count; `make reproduce` covers it, with a stated tolerance if the runtime is not bit-exact across machines.
- Tests: the contract with a tiny stand-in ONNX model generated in the tests (no download in CI); fixture IoU when the real model is installed (skipped in CI, with the reason shown).
- **Checkpoint:** your hardest photos (low contrast, busy backdrop) through both methods.

### M16 — Print-family suggestions
- Nearest neighbours over the specimens whose print family you recorded (k = 5, on the similarity matrix), giving vote shares. Shown only once every family has at least three labelled examples, with leave-one-out accuracy next to every suggestion.
- A new statement kind, *suggestion*. It never fills a field: accepting one records your choice (recorded, not measured), noting that it was suggested.
- Tests: synthetic families; leave-one-out accuracy against a hand count; no suggestion below the thresholds; accepting stores a recorded value.
- **Checkpoint:** suggestions for your unlabelled pieces.

**Order.** M12 comes first: it is small, uses the M11 tooling, and fixes known problems before more measurement is added on top. M13 comes before M14 because correction works per photo and per session. M15 stands alone and could move earlier. M16 comes last because it gains from every earlier improvement.

**Decisions for you before the milestone that needs them:**
1. M12: is the 95th-percentile fallback for near-duplicates acceptable? **Yes (2026-12-21).**
2. M13: which card you have or will buy (an 18 % grey card, or a white-balance card), and whether capture dates may be stored to suggest sessions. **An 18 % grey card; capture dates (day only) may be stored (2026-12-21).**
3. M15: small and fast (MobileSAM) or larger and more accurate (SAM 2.1 small) model, once licences and speed on your Mac are checked.

## Public web app (W1–W4)

A public website where anyone can photograph their own wardrobe, analyse it and add their own styling rules. Decided 2026-12-26: each visitor's photographs, measurements and rules stay in their own browser (no accounts, no server holding anyone's photographs); the first version is the guided four steps plus a rules editor (Studio video, sessions, similarity maps and the advanced lab stay in the local app); rules are written in a simple form, with the YAML editor under *Advanced*. The local app and its data are unchanged.

### W1 — The engine in the browser (0.17.0) ✔
- The server's own analysis and styling code runs in the page (Pyodide), with libjpeg-turbo and LittleCMS compiled to WebAssembly so that the pixels measured are the server's. A worker keeps the page responsive.
- Parity check in CI, in Node and Chromium: 14 synthetic cases (every way a phone or browser encodes a photograph, an owner frame, an owner *k*, a failed isolation, a refused file, outfits and their explanations) give the server's results. No request leaves the machine.

### W2 — Storage and the guided steps (0.18.0) ✔
- The local API itself (`create_app`, its SQLite database and files) runs in the visitor's browser on the W1 engine; a service worker answers the interface's `/api/…` requests, so the four steps work unchanged and every response comes from the same code. (Planned as a second data interface; running the API itself gave the same results with far less new code.)
- The wardrobe is kept in the browser's own storage (IndexedDB), saved after every change; *Your data* downloads a backup, restores one and deletes everything. One tab at a time.
- Checks in CI: the guided steps' 87 requests answered as by the server (Node), and the built web app end to end in Chromium, offline from start-up to Style, keeping the wardrobe across a reload and through a backup.

### W3 — Rules in plain words
- A form for the common rules ("never shorts with sneakers", "one jacket", "a colour I like" with a colour picker), saved as the same YAML rules; the YAML editor under *Advanced*. Everyone starts from the default rules; a visitor's rules stay in their browser.

### W4 — Public build
- A static site (no server code), the runtime served from the site itself, a short privacy page, and a check that blocks the network once the page has loaded and runs the four steps (nothing is uploaded). Phone check. Hosting chosen with you before anything is deployed (the repository is private: GitHub Pages needs a paid plan or a separate public repository; Netlify and Cloudflare Pages are alternatives).

## Phase 3 — More experiments
Experiments 002–006 in `EXPERIMENTS.md`; whole-wardrobe catalogue; wear log; outfit graph.

## Phase 4 — Beyond one laptop
Optional encrypted backup, multi-device sync, sharing selected exports by link. Only after a separate privacy review.
