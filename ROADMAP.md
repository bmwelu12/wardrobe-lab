# Roadmap

> **Status:** Phase 1 below is the proposed implementation plan, **waiting for review**. No application code will be written until it is approved.

## Phase 0 — Foundations (this document set)

AGENTS, README, REQUIREMENTS, DESIGN, ARCHITECTURE, ROADMAP, EXPERIMENTS. ✔

## Phase 1 — MVP for Experiment 001 (proposed implementation plan)

Each milestone ends with passing tests and something visible. They are in build order; each depends on the one before.

### M1 — Skeleton and design system
- Monorepo layout (`backend/`, `frontend/`, `Makefile`), `pyproject.toml` (FastAPI, SQLAlchemy, Alembic, OpenCV-headless, Pillow, NumPy, scikit-learn, PyYAML, pytest, ruff, mypy), Vite + React + TS + Tailwind + D3 + Vitest.
- `.gitignore` for `data/`; API bound to `127.0.0.1`; health route; OpenAPI → TS client generation.
- Design tokens in Tailwind, bundled fonts, primitives: Masthead, Nav, Rule, Figure, Table, Annotation, Finding, StatementMarker, Button, Input.
- A static "style sheet" page showing every primitive, for design review before any feature work.
- **Checkpoint:** design review of the style sheet page.

### M2 — Collection: upload, storage, records
- Upload (multi-file), SHA-256 dedupe, EXIF orientation + stripping, normalised working copy (1024 px long side, sRGB).
- SQLite schema + Alembic migration; items and recorded fields CRUD; delete removes files.
- Archive page (catalogue list, filters by type/category/print family) and Specimen page (photo, recorded fields).
- Tests: storage round-trip, hash check, EXIF GPS removed, API CRUD, localhost bind.

### M3 — Background isolation
- `segmentation.grabcut v1` with border model, auto rectangle, cleanup, quality flags, failure states.
- Mask overlay on the Specimen page; correction tool (rectangle + foreground/background brush) → new mask version.
- Synthetic fixtures with known masks; IoU ≥ 0.95 test.
- **Checkpoint:** try on 5–10 of your real photos to tune the photographing protocol before you shoot the whole collection.

### M4 — Colour analysis
- Colour science module (sRGB↔Lab, CIEDE2000 with the Sharma test pairs), colour-name table.
- `colour.kmeans_lab v1`: silhouette k, merging, shares, HEX, histogram.
- Pipeline service with the analyzer registry, provenance and result caching.
- Figures: palette strip, a*–b* plot, palette table. Methods page (first version).
- Tests: known-proportion fixtures, determinism.

### M5 — Print structure and complexity
- `print.structure v1` (edge density, motif density/size, contrast) and `texture.glcm_fft v1` (GLCM, entropy, FFT).
- Specimen page "Print" section with annotated figures; collection strip plots per metric; Print Intensity Index with editable weights.
- Tests: spot grids, stripes, flat/noise ordering, GLCM hand-computed cases.

### M6 — Similarity
- `features v1`, `similarity v1` (EMD palette + texture distance, configurable weights), collection snapshots.
- Similarity matrix (clustered order), nearest neighbours, near-duplicate flags, side-by-side compare, PCA map.
- Tests: self-vs-cropped-self ranks first; weights change results as expected.

### M7 — Experiment 001 findings
- Experiment plug-in system and `e001_obsession`: every metric in `EXPERIMENTS.md`, null references, permutation test for escalation.
- Findings page: one section per metric with formula, *n*, statement kind, linked items; Obsession Profile figure.
- Tests: each metric on a fixture collection with hand-computed answers.

### M8 — Outfit recommendations
- Rule types, YAML loader with validation, default `styling_rules.yaml`, candidate generation (2–4 items, pruned by constraints), scoring and traces.
- Outfits page: outfit cards marked *styling opinion* with "Why" traces; rules editor with live preview; worn/rejected feedback (recorded).
- Tests: one per rule type, golden test for the default rule set.

### M9 — Editorial exports
- Shared export frame with provenance footer; six templates; 9:16, 4:5, 1:1, SVG; ivory and espresso grounds; safe-zone overlay.
- Tests: exact pixel sizes, provenance text present, opinion marker on outfit cards.

### M10 — Reproducibility and polish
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
