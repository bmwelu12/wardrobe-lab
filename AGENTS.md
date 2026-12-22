# AGENTS.md

Rules for anyone, human or coding agent, who changes code in this repository. Read `README.md`, `ARCHITECTURE.md` and `DESIGN.md` before writing code.

## Hard rules

1. **No fabricated results.** Every number shown as *measured* must come from an analyzer that ran on the actual image. Never hard-code, mock or estimate a measurement in application code. Test fixtures may use synthetic images; they must never appear in the app as real data.
2. **Keep the three kinds of statement apart.** *Measured*, *recorded* and *opinion* values have separate types in Python and TypeScript, separate database columns or tables, and separate visual treatments (see `DESIGN.md`). A styling recommendation must never be presented as a measurement.
3. **Photographs are private.** Never commit anything under `data/`. Never add a network call to the runtime: no CDN fonts, no analytics, no remote models, no telemetry. The API binds to `127.0.0.1`. Strip EXIF from every derived image and export.
4. **Reproducibility.** Analyzers are deterministic: fixed seeds (`random_state`), no reliance on dictionary or file-system order, images normalised (see `ARCHITECTURE.md`, "Normalisation") before measurement. A change to an analyzer's output requires a version bump.
5. **Version every method.** Each analyzer has a `name`, a semantic `version` and a `params` dict. Stored results record all three plus a hash of the input image. If you change what an analyzer outputs for the same input, bump its version and note why in `CHANGELOG.md` (created with the code).
6. **Fail visibly.** If a step fails (segmentation produces an empty mask, too few pixels for clustering), store the failure with its reason and show it. Never substitute a default value.

## Working conventions

- **Python** (`backend/`): 3.11+, type hints everywhere, `ruff` for lint and format, `mypy --strict` on `wardrobe_lab/analysis/`. Pure functions in `analysis/`; I/O lives in `storage/` and `api/`.
- **TypeScript** (`frontend/`): `strict: true`. API types are generated from the FastAPI OpenAPI schema (`npm run gen:api`); do not hand-write them.
- **Styling**: Tailwind with the tokens in `tailwind.config.ts`. Do not add colours, radii, shadows or gradients outside `DESIGN.md`. Corners are square.
- **Charts**: D3 for all visualisations. Every chart has a figure number, a caption, units and a method note.
- **Tests**: every analyzer has tests on synthetic images with known answers (see `ARCHITECTURE.md`, "Testing"). Every API route has a test. The styling rules engine has unit tests for each rule.
- **New experiments** go in `backend/wardrobe_lab/experiments/<id>_<slug>/` and `frontend/src/experiments/<id>_<slug>/`, and get a section in `EXPERIMENTS.md`. Do not add experiment-specific logic to shared modules.

## Commands

```bash
make setup      # install
make dev        # run API + app
make test       # all tests
make lint       # ruff, mypy, eslint, tsc
make reproduce  # re-run analysis on all originals; fails if any stored result differs
make reproduce-fixtures  # the same on a synthetic collection built from scratch (CI)
make remeasure  # after a version bump: re-run outdated results, keep old ones, report before → after
make export-methods      # methods.json: every method, and each episode's exact sources
make bench      # time one 12 MP photo (limit 10 s)
make a11y       # axe-core and keyboard checks on every page
```

## Before you open a pull request

- `make lint` and `make test` pass.
- No file under `data/` is staged (`git status`).
- If an analyzer's output changed: version bumped, `CHANGELOG.md` updated, `make remeasure` then `make reproduce` run.
- If the UI changed: checked against `DESIGN.md`, with a screenshot in the PR, and `make a11y` passes.
