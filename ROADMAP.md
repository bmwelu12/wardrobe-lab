# Roadmap

> **Status:** Phase 1 approved on 2026-12-20. M1–M10 and the Content Studio plan approved. M11 built, awaiting review: Phase 1 complete.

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

### M11 — Reproducibility and polish ✔ *(awaiting review)*
- `make reproduce` (re-run all analyses, diff against stored results), `cli export-methods` (JSON of all methods and parameters for each episode).
- CI on GitHub Actions: lint, type-check, tests, reproduce on synthetic fixtures (no real photos ever in CI).
- Accessibility pass (axe, keyboard), performance check (< 10 s per photo), README quick start verified on a clean machine.

## Phase 2 — Better measurement
- Grey-card colour correction per photo session.
- Optional local learned segmenter (stored model file, no download at runtime) alongside GrabCut.
- Multiple photos per item (front, back, detail), with per-item aggregation.
- Print-family suggestion by nearest neighbours over owner-labelled items, always shown as a suggestion, never as a measurement.

## Phase 3 — More experiments
Experiments 002–006 in `EXPERIMENTS.md`; whole-wardrobe catalogue; wear log; outfit graph.

## Phase 4 — Beyond one laptop
Optional encrypted backup, multi-device sync, sharing selected exports by link. Only after a separate privacy review.
