# The Wardrobe Lab

*A computational study of personal style.*

The Wardrobe Lab is a fashion technology platform that applies computer vision, data analysis and plain, readable styling rules to a real wardrobe. It also runs an original TikTok series: each episode is one **experiment** on the author's own clothes, with methods anyone can repeat.

> **Status:** Phase 1 built (M1–M11). Photographs are uploaded, catalogued, isolated from their backdrop and colour-measured automatically (dominant colours, HEX codes, shares). Prints are measured too: edges, motifs (count, density, size), contrast, GLCM texture, entropy and frequency content, with a Print Intensity Index across the collection. Specimens are compared pairwise (palette Earth Mover's Distance in ΔE00 plus texture distance, configurable weights): a clustered similarity matrix, a map, nearest neighbours, near-duplicate flags and side-by-side comparisons. The Studio turns those measurements into TikTok and Instagram stills (title card, specimen cards, animated colour extraction and pattern analysis, garment comparison, collection insight, closing card) in 9:16, 4:5 and 1:1, exported as PNG, transparent overlay, SVG or a bundle with a sources file. Experiment 001 is answered on the Findings page: ten findings (print share, collection palette, palette concentration, ground-colour spread, redundancy, distinctiveness, Print Intensity Index, print-family mix, escalation with a permutation test, wear rate), each with its formula, *n*, statement kind and the pieces behind it, and an Obsession Profile of five percentiles against seeded null references, never one score. The Studio adds a collection insight card per finding. Outfits come from readable styling rules (YAML, editable with a live preview): every combination of two to four pieces is filtered and scored, and each outfit is labelled *styling opinion* with a "Why" trace of the rules and the measured values behind it; worn and rejected verdicts are recorded apart. The Studio adds an outfit card, from the rules or your own choice. Storyboards put scenes in order with durations, cuts, dissolves and wipes, a 30–60 s length meter and a live preview of the whole board; your own clips and photos sit under the templates (location and all other metadata removed from every copy), with trims and a voiceover recorded in the browser or uploaded. The default Experiment 001 storyboard is built from current data, with *your footage here* placeholders that block export until filled. Boards export as MP4 (whole board and each scene, H.264 30 fps with AAC), transparent overlay frame sequences and a bundle with sources and captions; ffmpeg comes bundled, nothing to install. Every stored analysis can be re-run from the originals and compared (`make reproduce`); after a method change, `make remeasure` re-runs what is outdated, keeps the old results and reports every value and finding before → after. Methods and each episode's sources export as JSON, and CI checks lint, types, tests, reproduction on synthetic fixtures, speed and accessibility on every push. Phase 2 (better measurement) is under way: M12 fixed the high-frequency texture measure (plain items no longer score highest), made entropy and homogeneity steadier under JPEG re-saves, and gave near-duplicates a fallback for small collections. M13 adds photo sessions: photograph an 18 % grey card in each session's light, and every photograph in it is colour-corrected before measuring, with each result saying whether it was corrected or measured as photographed. M14 lets a specimen have several photographs (front, back, close detail), each isolated and measured on its own, with the palette pooled over the full views and print and texture read from the detail. 0.15 puts Experiment 001 into one guided workflow (Upload → Analyse → Discover → Style); everything above stays under *The lab (advanced)*. Plan and progress: [`ROADMAP.md`](ROADMAP.md).

## Experiment 001: Can you quantify an obsession?

The first experiment studies an animal-print collection. Each garment or accessory is photographed, separated from its background and measured:

- **Colour:** dominant colours, HEX codes and colour distribution, from K-means clustering in CIELAB space.
- **Print structure:** print density, contrast and visual complexity, from edge, blob, entropy and texture measures.
- **Similarity:** how close each piece is to every other piece, and which pieces are near-duplicates.
- **Collection findings:** what the collection looks like as a whole, and how concentrated it is.
- **Outfits:** combinations proposed by configurable styling rules, each one showing the rules that produced it.
- **Content Studio:** stills, transparent overlays and 30–60 s Reels for TikTok and Instagram, built only from stored analysis results, with the source of every number shipped alongside.

The full question and its metrics are in [`EXPERIMENTS.md`](EXPERIMENTS.md).

## Three kinds of statement

The Lab keeps three kinds of statement apart, in the data, the API and the interface:

| Kind | Source | Example | Shown as |
|---|---|---|---|
| **Measured** | Computed from pixels by a versioned, deterministic method | "34.2 % of garment pixels fall in cluster #3B2A20" | Monospace figures with a method reference |
| **Recorded** | Entered by the owner | "Purchased March 2024", "Print family: leopard" | Labelled *recorded* |
| **Opinion** | Produced by the styling rules | "Pair with the oxblood loafers" | Labelled *styling opinion*, with the rules that fired |

No number in the Lab is invented. If a measurement cannot be taken (for example, the background could not be removed), the Lab says so and shows no value.

## Privacy

Photographs stay on the machine that runs the Lab:

- The backend listens on `127.0.0.1` only.
- Originals, masks, derived images and the SQLite database live in `data/`, which git ignores. The repository holds code and methods only, never photographs or results.
- Location data (GPS) and other EXIF metadata are stripped from every derived image and export. The original upload is kept byte for byte, for reproducibility, and is never served to the browser or exported. From it the Lab reads only the day a photograph was taken (to suggest photo sessions), never the time or place.
- The Lab makes no network calls at runtime. Fonts are bundled.
- The Lab is not deployed anywhere: it runs only on your own machine. The one exception you can choose is `make preview`: a temporary link to the synthetic sample collection, read-only, never your photographs.

## Stack

| Layer | Tools |
|---|---|
| Frontend | React, TypeScript, Tailwind CSS, D3.js (Vite) |
| Backend | Python 3.11+, FastAPI |
| Frontend tooling | Node.js 22.22+ |
| Image analysis | OpenCV, Pillow, NumPy, scikit-learn |
| Storage | SQLite (through SQLAlchemy), local file store |
| Tests | pytest, Vitest |

## Quick start

You need Python 3.11 or newer, Node.js 22.22 or newer (`frontend/.nvmrc`), git and make. ffmpeg comes with the Python packages.

```bash
git clone https://github.com/bmwelu12/wardrobe-lab.git
cd wardrobe-lab
make setup     # Python venv + pip install, npm install
make dev       # API on 127.0.0.1:8000, app on http://localhost:5173
```

If `python3` is older than 3.11, name a newer one: `make setup PYTHON=python3.13`.

**Running Experiment 001.** Open http://localhost:5173 and follow the four steps; no terminal is needed after `make dev`.

1. **Upload**: drop photographs of every garment, pair of shoes and accessory, then click what each one is and its animal print.
2. **Analyse**: for each piece, check the cut-out beside the photograph and click *Yes, confirm and measure*. If the cut-out is wrong (a busy room, an outfit you are wearing), click *No, choose a print section* and drag a rectangle over a typical patch of the print. The measurements then describe that section.
3. **Discover**: the findings in plain English, with visuals. Anything not yet supported (too few pieces, say) is hidden and explained under *Technical details*.
4. **Style**: pick a finding, the piece to build around and an outfit, then *Save outfit and download images* for the 9:16 images, captions and sources. *Open in the Studio* lets you fine-tune them.

**Your data is backed up before every migration.** When the API starts on a database whose schema is behind the code, it first copies `data/lab.sqlite3` to `data/backups/lab-before-migration-<time>.sqlite3` (SQLite's online backup), then migrates. Photographs are never touched by a migration.

**Isolating a garment.** Upload any photograph: a piece on a plain backdrop, or an outfit you are wearing. Automatic isolation runs, but nothing is measured until you confirm the mask. On the Specimen page (§ 2 Isolation) choose *Edit the selection*: frame the garment (F), click on it to include (I) and on skin, wall or other clothing to exclude (X), paint (B) or erase (E) exact pixels, zoom with the wheel and pan with the space bar, undo and redo with ⌘Z / ⇧⌘Z. Check the *Isolated* view, then *Confirm and save*. Measurement, comparison, findings and outfits then use that specimen; until then it is listed as "isolation not confirmed".

| Command | What it does |
|---|---|
| `make test` | pytest + vitest |
| `make lint` | ruff, mypy, eslint, tsc, prettier |
| `make reproduce` | re-run every stored analysis from your originals and compare; fails if anything differs (`ARGS="--all"` for every stored version) |
| `make reproduce-fixtures` | the same on a synthetic collection built from scratch (what CI runs) |
| `make remeasure` | after a method update: re-run outdated results (old ones kept) and save a before → after report in `data/reports/` (`ARGS=--dry-run` only lists) |
| `make export-methods` | `methods.json`: every method and its parameters, and each storyboard's exact sources |
| `make bench` | time one 12-megapixel photo through the whole analysis (limit 10 s) |
| `make a11y` | axe-core and keyboard checks on every page, in Chromium |
| `make preview` | a temporary public link to the Lab on **sample data**, read-only (see below) |

### Temporary preview link

`make preview` shows the Lab to someone else without sharing your wardrobe. It needs
[`cloudflared`](https://developers.cloudflare.com/cloudflare-one/connections/connect-networks/downloads/)
(on a Mac: `brew install cloudflared`), and no Cloudflare account.

- It starts a **separate** API on `127.0.0.1:8010` with its own data folder, `.preview-data`,
  seeded with the synthetic test collection. Your photographs in `data/` are never opened,
  and your normal `make dev` (ports 8000 and 5173) can keep running.
- That API is **read-only**: uploads, edits, deletes and renders are refused (403), and its
  `/docs` and `/openapi.json` are off. The script refuses to open the tunnel unless the API
  confirms it is read-only.
- Only the built app on `127.0.0.1:4173` goes through the tunnel; it forwards `/api` to the
  preview API. No environment variables, keys or other files are sent.
- It prints an address like `https://words-words.trycloudflare.com`, new every time. Anyone
  with it can view the sample collection while the tunnel runs.
- **To stop it, press Ctrl-C** in that terminal: the tunnel closes and both servers stop. The
  address stops working at once. `make clean` deletes `.preview-data`.

`PREVIEW_NO_TUNNEL=1 make preview` runs everything except the tunnel, to check it locally first.

## Documents

| File | Contents |
|---|---|
| [`REQUIREMENTS.md`](REQUIREMENTS.md) | What the MVP must do, and how each requirement is checked |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Modules, data model, analysis pipeline, API, extension points |
| [`DESIGN.md`](DESIGN.md) | Visual language: palette, type, layout, charts, exports |
| [`EXPERIMENTS.md`](EXPERIMENTS.md) | Experiment 001 in full, and the template for later experiments |
| [`ROADMAP.md`](ROADMAP.md) | Implementation plan and later phases |
| [`AGENTS.md`](AGENTS.md) | Rules for people and coding agents working in this folder |
