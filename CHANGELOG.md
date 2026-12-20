# Changelog

Analyzer versions are recorded here whenever an analyzer's output changes for the same input (AGENTS.md, rule 5).

## 0.3.0 — M3: background isolation

- `segmentation.grabcut` **v1.0.0** (see ARCHITECTURE.md): CIELAB backdrop model, automatic frame, GrabCut at 640 px with full-size edge refinement, cleanup, quality flags with warnings, explicit failure states. Fixed seed.
- Migration `0002`: `masks` table, one row per version with method, version, params, corrections, quality, input hash, duration, author.
- Isolation runs in the background after upload; mask, cutout (transparent PNG) and cutout thumbnail are stored per version, without metadata.
- API: `GET/POST /api/items/{id}/masks`, `POST …/masks/auto`, `PUT …/masks/current`, mask file routes, `POST /api/isolation/pending`. Items carry an `isolation` summary.
- Specimen page § 2 Isolation: outline / cutout / mask views, coverage and quality figures marked *measured*, warnings, correction tool (frame, keep/remove brush, undo, clear), version table. Archive plates show the cutout and flag failed or doubtful isolations.
- Known limit, flagged rather than hidden: light parts of an item that match the backdrop (e.g. zebra on cream) can be missed until corrected.

## 0.2.0 — M2: collection, upload, storage, records

- `normalise` **v1.0.0**: EXIF orientation, ICC → sRGB, alpha onto white, long side ≤ 1024 px (INTER_AREA, never upscaled; smaller images flagged `low_resolution`). Derived PNG/JPEG files carry no metadata.
- Upload of many files at once; SHA-256 deduplication; per-file rejection reasons (not an image, unsupported format, empty, over 50 MB, over 100 megapixels).
- SQLite schema (Alembic migration `0001`): `items` (file facts) and `item_records` (owner's record) in separate tables. Catalogue numbers are never reused.
- API: `POST/GET /api/items`, `GET/PATCH/DELETE /api/items/{id}`, `GET /api/items/{id}/files/{working|thumb}`, `GET /api/vocabulary`. Originals are never served.
- Archive page (upload, filters held in the URL, plates and index views) and specimen page (working image, editable record, provenance, two-step delete).
- Form fields use sibling labels: a `<select>` nested in its `<label>` gave browsers an accessible name made of every option.

## 0.1.0 — M1: skeleton and design system

- Backend: FastAPI app factory, `/api/health`, `/api/statement-kinds`; settings refuse any non-loopback host.
- Frontend: Vite + React + TypeScript + Tailwind + D3; design tokens; bundled fonts; primitives (Masthead, Nav, Rule, SectionHeading, Figure, DataTable, Finding, Footnote, StatementMarker, SpecimenPlate, Button, TextInput); D3 figures (PaletteStrip, StripPlot, Annotation); style sheet page at `/style`.
- API types generated from the OpenAPI schema (`make gen-api`).
- Design: `taupe` darkened from `#8C7B6B` to `#6E6054`. The original failed WCAG AA for text (3.6 : 1 on ivory); a token contrast test now guards every text pairing.
- No analyzers yet.
