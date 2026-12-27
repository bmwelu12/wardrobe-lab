# Changelog

Analyzer versions are recorded here whenever an analyzer's output changes for the same input (AGENTS.md, rule 5).

## 0.18.0 — The web app runs in the browser (W2)

No method version changed. The local app is unchanged; this adds the public web app's build (ROADMAP, "Public web app", W2). Not deployed anywhere yet.

- **The whole local API in the browser.** The web app (`make dev-web`, `make build-web`) runs the Lab's own API, database and files in the visitor's browser on the 0.17 engine. A service worker answers the interface's requests, so Upload, Analyse, Discover and Style, a piece's page, the rules editor and the methods work exactly as in the local app, from the same code. Photographs are measured in the browser and never uploaded: the site has no server that could receive them.
- **Each visitor's wardrobe stays in their browser,** saved to its own storage after every change. *Your data* explains where it is, downloads a backup (one zip with every photograph, measurement, record and rule), restores one and deletes everything. The Lab opens in one tab at a time.
- **Web pages:** start-up shows each stage (about 48 MB the first time, then from the cache); navigation is the four steps plus *Your rules*, *Your data* and *Methods*; the Studio, Findings and similarity links are left out; the interface says "this browser" where the local app says "this machine".
- **Checks** (`make web-parity`, in CI): 87 requests of the guided steps answered by the web app's API as by the server (38,302 values; 38,295 identical, 7 floats equal to 12 significant digits, none different); and the built web app in Chromium, through its interface, offline from start-up to Style (five pieces uploaded, described, confirmed and measured; Discover and Style with every image loaded), then a reload that keeps the wardrobe and a backup restored after deleting everything, with no request to anywhere but the site; axe on the web app's own pages.
- Internal: `wardrobe_lab.browser.server`; the engine loads FastAPI, SQLAlchemy and five pinned PyPI wheels (SHA-256 checked) and packages the whole `wardrobe_lab`; `browser.parity.canon_response` makes API responses comparable.

## 0.17.0 — The engine in the browser (W1)

No method version changed: the server measures exactly as before. Nothing in the interface changes yet; this is the first step of the public web app (ROADMAP, "Public web app").

- **The analysis runs in a browser.** The server's own Python code for isolation, colour, print and texture measurement, the styling rules and the outfit explanations runs in the page on Pyodide (Python in WebAssembly), in a worker. Photographs are read and measured in the browser; nothing is uploaded.
- **Same pixels, same results.** Pyodide's image library decodes JPEG differently from the server's and cannot convert colour profiles, which changed masks and colours slightly. The browser engine decodes JPEG with libjpeg-turbo and converts profiles with LittleCMS, both compiled to WebAssembly, so it measures the server's pixels.
- **Parity check** (`make engine-parity`, in CI): 14 synthetic cases through every step, in Node and in Chromium, against the server: 52,825 values, 52,801 identical, 24 floats equal to 12 significant digits (NumPy's FFT adds in a different order on different processors; largest relative difference 1.0e-14), none different. Raw chart data rounded to 6 decimals may also differ by one step in the 6th decimal when a value lies on a rounding boundary (seen on CI's runner); reported measurements get no such allowance. No request leaves the machine during the check.
- `make engine` puts the runtime in `frontend/public/engine/` (the official Pyodide 314.0.8 release, downloaded once from GitHub and checked by SHA-256; about 47 MB; not committed).
- Internal: the per-specimen feature functions moved from `services/similarity.py` to `analysis/features.py` (unchanged, still importable from the old place). `normalise` converts colour profiles through a hook when Pillow has no LittleCMS; on the server it still uses Pillow's.

## 0.16.2 — Outfit explanations, wearable outfits, styling separate from the design

Method versions: outfit engine 1.0.0 → 1.1.0 (garment roles, `complete_outfit`, `when`, and scores over the preferences that apply). No analyzer, `features`, `similarity` or `e001` version changed; the Experiment 001 print-share chart's rows no longer carry colours (its counts are unchanged). The default styling rules change (see below).

- **Explanations per outfit.** Every outfit is explained from its own pieces: one sentence for each rule it passed, naming its garments, prints and measured colours ("The black trousers create a visual break between the leopard jacket and the zebra heels."; "Layer the red knit sweater over the leopard dress so the dress shows below it like a skirt."). Before, every outfit that passed the same rules showed the same generic rule descriptions. The same sentences appear in Style, on the Outfits page, in Studio outfit scenes and their exported cards and manifests (`explanation` in `GET /outfits`, `POST /outfits/evaluate` and outfit scenes). Thresholds and values stay under *Technical details*.
- **Styling separate from the design.** The default `oxblood-accent` preference scored outfits against the site's own oxblood (#6B1E24) and, at its ΔE 20 limit, also matched the dark browns of leopard prints, so outfits were credited with, and told about, an oxblood accent they did not have. It is removed: no default rule refers to the site's palette, and a test checks that no design colour appears in the analysis, styling or experiment code. Colour matching between garments is unchanged, whatever colours they are. Experiment 001's print-share chart now picks its display colours in the interface instead of receiving them as data.
- **Complete, wearable outfits.** An outfit is a dress or jumpsuit, or a top with a bottom; a jacket or coat is never the top. One bottom per outfit (never trousers, jeans, a skirt or shorts together), one jacket or coat, one knit and one other top; knitwear can go over a shirt or a dress; a dress never goes with a shirt or a bottom. Roles come from the words of the recorded category; a garment whose category names none leaves the completeness check not applying rather than guessing. This replaces 0.16's "skirts and shorts go with anything".
- **Print mixing.** Only printed garments count towards the one statement print; printed shoes, bags and accessories may join a printed garment when they share a colour with it (closest colours within ΔE 12); never more than two prints. New preference `a-plain-break` (two-print outfits only): a plain garment between the prints.
- **Style** shows at least one single-print and one mixed-print outfit with the chosen piece when the recommendations have both.
- Default rules you never edited, including ones updated to 0.16.0 or 0.16.1, follow the new default automatically; rules you edited are left as they are.

## 0.16.1 — Colour names, plain styling words, more outfit rules

No method version changed. The default styling rules change (see below).

- **Colour names instead of codes.** Every swatch in Discover and in its downloaded images is labelled with a colour name, such as *Saddle brown* for #4C382B: the nearest of the CSS named colours (CIEDE2000), the same rule the colour analysis already reports. Names are approximate; the HEX code shows when you hover over a swatch, and the method is under *Technical details*.
- **Plain words in Style.** Styling rules have a plain description and an optional `technical` text. The default rules no longer show ΔE or SD where you read them (for example, "A plain piece in a colour close to the print's background."); the thresholds and every measured value are under *Technical details*, closed by default, for each suggested outfit and for your own combination.
- **New rules:** never two pairs of trousers (trousers, pants or jeans), never two pairs of shorts, never shorts with sneakers. A new filter, `category_word`, matches whole words of a category, so *denim shorts* counts as shorts and *denim jacket* as a jacket (the jacket rule uses it too). Shorts still go with trousers and skirts with anything.
- Default rules you never edited, including ones already updated to 0.16.0, follow the new default automatically; rules you edited are left as they are, and the new rules can be added in the Rules editor.

## 0.16.0 — Discover in swatches and percentages

Method versions: no analyzer, `features`, `similarity` or `e001` version changed. Migration `0011` adds the `colour_roles` table (the database is backed up automatically first). The default styling rules change (see below).

- **Discover shows four findings,** each as actual extracted swatches with percentages, each downloadable as its own 4:5 image (*Download image*):
  - **My colour palette.** The colours of every measured piece, grouped across the collection. Each piece counts equally, however large it is in its photograph; colours come only from inside the confirmed cut-out, so backgrounds, skin and hair are left out. A swatch is the colour as it was extracted, labelled with its HEX code, not a colour name. The page says plainly that colour share is not how often anything is worn.
  - **Base & accent colours.** A piece's base colour is its single largest colour; every other colour in it is an accent. The same colour groups as the palette, split into a Base and an Accent palette with their shares and the pieces behind each swatch. *Correct a classification* switches any colour of any piece between base and accent (`PUT /guide/colour-roles/{item}`); corrections are kept per piece and colour, and those that no longer match a measured colour are reported and ignored.
  - **My animal prints.** The share of printed pieces in each recorded family, each piece counted once, with a square crop of each piece's print as the swatch (`GET /guide/swatch/{item}`: the largest square inside the confirmed cut-out). *Fawn* joins the print families.
  - **My shorts.** Every piece whose category contains "shorts", with its crop, colours and print, their colours together (from three measured pairs) and their prints. *Shorts* joins the category suggestions.
- The method (clustering, seed, chosen *k*, weighting, the base/accent rule) is under *Technical details*, closed by default.
- **Removed:** the closest-pair, outlier and recurring-base highlights; wear frequency on the Findings page (still recorded and computed, no longer shown); every TikTok reference in the interface (the 9:16 safe-zone preset is now *Vertical video*).
- **Style** chooses among the four findings; *Save outfit and download images* saves the outfit scene only.
- **Styling rules.** New rule `one-jacket`: never two jackets in one outfit. Shorts and skirts now go with anything (a skirt is no longer kept apart from trousers or a dress). Rules you never edited follow the new default automatically (as a new rule-set version); rules you edited are left as they are.

## 0.15.1 — Replace or delete a piece

No method version changed.

- **Replace photograph** and **Delete piece** on every piece in the Upload and Analyse steps, each asking you to confirm first. Replacing keeps the name, type, print and catalogue number; the old photograph and what was measured on it are removed, and the new one is cut out automatically for you to check. The full Specimen page keeps its own delete. Images refresh at once after a replacement.
- **Fixed.** Deleting a photograph or a piece while the background run was still isolating or measuring it stopped that run, so the pieces after it (a replacement photograph among them) were never cut out. The run now skips what was deleted, removes anything it wrote for it, and carries on.

## 0.15.0 — A guided workflow for Experiment 001

Method versions: `segmentation.interactive` 1.0.0 → 1.1.0 (adds the `area` operation; masks from the other operations are unchanged). No analyzer, `features`, `similarity` or `e001` version changed.

- **Four steps.** The app opens on Experiment 001: Upload → Analyse → Discover → Style, each a single page, with where each step stands on the front page. Every earlier page (archive, specimens, findings, similarity, outfits, Studio, sessions, methods) is still there under *The lab (advanced)*. The archive moved to `/archive`, the style sheet to `/style-sheet`.
- **Upload.** Drop photographs, then say what each piece is (clothing, shoes, bag, accessory, optional name and category) and its animal print, with one click each.
- **Analyse.** Each piece shows its photograph beside the automatic cut-out: confirm it to measure colour, print and texture in one go, or draw a rectangle over a typical patch of the print instead (`segmentation.interactive` 1.1 `area`). Progress updates while it measures.
- **Discover.** The most common print, the palette, the closest pair, the outlier and the recurring base colour, in plain sentences with visuals, from `GET /guide/discover`. Findings that cannot be supported yet are hidden and listed with their reason under *Technical details*, with the formulas and links to the full findings. Pieces measured from a print section are named.
- **Style.** Choose a finding, the piece to build around, and one of the suggested outfits or your own combination (checked against your styling rules). *Save outfit and download images* saves a storyboard (the finding and the outfit, captions in plain words with every number filled in from the stored result) and downloads the 9:16 PNGs, transparent overlays, SVGs, captions and sources. *Open in the Studio* fine-tunes it.
- **Fixed.** Leaving a text field to click a button no longer loses the click (saves are queued, not blocking). The Studio opens a storyboard given in its address (`/studio?board=<id>`).

## 0.14.0 — M14: several photographs per specimen

Method versions: `features` 1.2.0 → 2.0.0 for a collection in which any specimen has more than one photograph; a collection of single-photograph specimens keeps 1.2.0, because its features are identical, so its fingerprints, snapshots and findings stay as they are. No analyzer version changed. `similarity` (1.2.0) and `e001` (1.2.0) are unchanged; they record the features version they read, and recompute when it changes. The `remeasure` report lists both features versions.

- **Photographs.** A specimen has a front, back or detail photograph, or several; one is primary. Add one from the Specimen page (`POST /items/{id}/photos`), record or change its kind, make another primary, or remove one with what was measured on it (`PATCH`/`DELETE /photos/{id}`; the last photograph stays). A file already in the collection, as any photograph of any specimen, is refused as a duplicate.
- **Per photograph.** Isolation, the garment editor, review and confirmation, grey-card correction and every analyzer run on each photograph separately; item routes take `?photo=<id>` (none: the primary). Sessions now hold photographs, so a back taken another day can sit in another session.
- **The aggregate.** Palette from the full views (front and back), each weighted by its isolated area; print structure and texture from the detail photograph, else the front. Colours of different photographs within 5 ΔE₀₀ are pooled; this reuses the shared-colour distance rather than adding a threshold. Similarity, the Print Intensity Index and Experiment 001 read the aggregate. A chosen photograph that is unconfirmed or unmeasured makes the specimen wait and says which, rather than falling back to another view. The Specimen page names the photographs the aggregate used and shows the pooled palette.
- **Review across photographs.** A specimen's review state is that of its photograph most in need of you; the archive counts it in the review backlog when any photograph needs review.
- **Specimen page.** A photo strip (thumbnail, kind, primary, review state per photograph), the aggregate, and sections 2–4 for the selected photograph (`?photo=` in the address).
- **Studio.** A single-specimen scene can show any photograph of its specimen ("Photograph shown"), pinned to that photograph's results.
- **Migration 0010** (`photos`; `photo_id` on masks, results and corrections; `source_photo_id` on cards). Every item's photograph becomes its primary photo, kind front, with the item's id as its own and its files where they are, so every stored result stays valid and `make reproduce` gives identical answers. The database is backed up to `data/backups/` first, as for any migration.
- Tests: migration identity; pooled palette against hand-computed shares and centres; a detail photo changes texture and leaves the palette identical; a back photo pooled by area; per-photograph review and editing; photograph API; Specimen page strip, aggregate and per-photo requests; archive backlog; Studio photograph choice.

## 0.13.1 — Experiment 001 fixes after a visual review

Method versions changed: new `segmentation.interactive` 1.0.0; `colour.kmeans_lab` 1.0.0 → 1.1.0; `features` and `similarity` 1.1.0 → 1.2.0; `e001` 1.1.0 → 1.2.0. Run `make remeasure` once your masks are confirmed: colour results from 1.0.0 are kept, re-run under 1.1.0 (automatic k gives the same palette; an owner's k may now keep more colours), and the report shows before → after. Similarity and findings are recomputed under the new versions the next time they are opened.

- **Garment isolation.** New Specimen page editor and method `segmentation.interactive` 1.0.0: frame, include and exclude clicks (an exclude click removes the connected similar-coloured region), exact brush and eraser with a size, reset, undo/redo, zoom and pan, and selection / original / mask / isolated views, with a live preview computed by the API (nothing stored until saved). Each saved edit is a new mask version holding its operations, so it is reproducible; originals and earlier versions are kept.
- **Review states and confirmation.** Awaiting isolation, Needs review, Manually corrected, Confirmed, Reanalysis required, Analysis complete. Only a confirmed mask is measured, and only confirmed, measured specimens count in similarity, Experiment 001 and outfits. A new mask version starts unconfirmed; confirming queues analysis and marks collection results outdated until recomputed. The archive shows each specimen's state and how many still need review. Migration 0009 adds `masks.confirmed_at`; existing masks start unconfirmed ("Needs review"), so the five existing specimens are left out until reviewed.
- **Backup before migrating.** The API copies the database to `data/backups/` before applying any migration to a database with data.
- **Outfits HTTP 500 fixed.** Root cause: pages that open together (Outfits, the masthead, Findings) each asked for the same not-yet-stored result at the same moment; the second insert hit a UNIQUE constraint (`styling_rule_sets.version`, `collection_snapshots.fingerprint`, `outfit_runs.fingerprint`) and the request failed. Reproduced against a running server (6 of 9 concurrent requests failed). Collection computations now run one at a time per process, and a lost insert returns the stored row. The empty Outfits page explains what is missing (pool size by type, prints, partners, excluded pieces with their remedy) and never fills the page with invented outfits.
- **Findings status.** The masthead never received a findings version, so it always read "Findings not yet computed". New `GET /experiments/{id}/status` (not computed / computing / complete / outdated / incomplete / failed, with counts) is the one source the masthead reads, refreshed on navigation and after every change.
- **The owner's k is no longer undone.** `colour.kmeans_lab` 1.1.0: when you set k, only colours under ΔE₀₀ 3 merge. In 1.0.0 the "no gap" merge also applied and folded a soft-edged two-tone print back into one colour, which overstates palette concentration. Found on a real leopard-fur photo (dark rosettes and tan ground, ΔE₀₀ 34 apart, merged to one). The automatic k still merges such prints; this limit is documented, and the palette shows the merge.
- **Review state and method versions.** A specimen whose results are from an older method version reads "Reanalysis required" (with `make remeasure`), because collection results leave it out; it read "Analysis complete" before.
- **Editor details.** Previews reuse the computed state of the operations already applied (a brush stroke now previews in milliseconds, a click in about a second, against about 5 s). An exclude click on skin no longer removes a garment of a similar colour around it. Compare shows an unmeasured texture value as "not measured", where it would have crashed. A Studio footage placeholder reads "Waiting for your footage", not "Waiting for analysis".
- **Missing values are no longer zeros.** `features` 1.2: a texture value the analyzer could not measure (no 32 px square fits inside a narrow garment) stays missing; v1.1 used 0, which reads as a perfectly plain garment. The scaler uses measured values; the texture distance is pro-rated over the features both specimens have. The Print Intensity Index then skips such a piece, and `e001` 1.2 names it, and withholds the finding when fewer than 3 pieces are complete, where v1.1 would have raised an error. Its reading now states the camera-distance limit of edge and motif density; the similarity labels say "at photo scale".

## 0.13.0 — M13: photo sessions and grey-card colour correction

New method: `colour.correction` 1.0.0. No existing analyzer version changed: photographs in no session, or in a session without an accepted card, measure exactly as before.

- Photo sessions (Sessions page, `/api/sessions`): you group photographs taken in the same light. The capture date (day only) is read from each original's EXIF and suggests groups; older uploads are read on first visit.
- Grey card: mark an 18 % grey card in one of the session's photographs, or in a separate photo of the card. It is checked for size, clipping, darkness, uniformity and evenness, and refused with the reason if it fails; a refused card leaves the previous one in use. Each attempt is a new card version.
- `colour.correction` 1.0.0: per-channel gains in linear RGB make the card neutral, and an exposure scale brings it to L* 50. Every photograph in the session gets a corrected working image; colour, print and texture are measured on it, and isolation stays on the uncorrected image, so masks do not change. Tests: neutral patches within ΔE00 1.41 under a warm tungsten cast and 1.35 under cool shade (threshold 2); coloured median 7.7 → 0.28 and 6.3 → 0.24 (threshold 3).
- Every result's provenance has a `basis`: *colour-corrected (session, card version, card photo)* or *as photographed*, shown in the Specimen page method lines. Similarity and Experiment 001 return a `basis` summary and say when a collection mixes the two. Specimen provenance shows the capture date and session.
- `make reproduce` re-runs each accepted card's check and re-applies its gains pixel by pixel; `export-methods` and the Methods page list `colour.correction` with its parameters and limitations.
- Migration 0008 (`photo_sessions`, `session_cards`, `item_corrections`; new item and result columns). It keeps `items` on AUTOINCREMENT and puts back SQLite's counter of the largest id ever used after rebuilding the table, so catalogue numbers are still never reused, also after the last item was deleted (`tests/test_migration_data.py` upgrades a database with data from 0007).

## 0.12.0 — M12: method fixes from Phase 1

Method versions changed: `texture.glcm_fft` 1.0.0 → 1.1.0, `features` and `similarity` 1.0.0 → 1.1.0, `e001` 1.0.0 → 1.1.0. Run `make remeasure` to bring stored results up to date. Old results are kept, and the report shows every value and finding before → after.

- `texture.glcm_fft` 1.1.0:
  - New `fft.high_freq_rms`: high-frequency energy as RMS L* above 0.1 cycles/px, weighted by the patch's AC power (Parseval, window-corrected). It replaces the share in the Print Intensity Index, similarity features and Studio pattern scenes (new `{hf_energy}` token). Plain items now score lowest: the plain fixture 0.98 against 8–11 for prints, where under v1.0 it had the highest share, 0.97. The share stays, labelled as reference; styling rules may name either (`high_freq_rms`, `high_freq_share`).
  - `fft.ac_rms` stored.
  - Mask-aware Gaussian denoise (σ = 1 px, new parameter `denoise_sigma_px`) before GLCM and entropy. Moves under a JPEG re-save at quality 75–95: entropy ≤ 0.15 bits (was up to 0.70), homogeneity ≤ 0.05 (was up to 0.085). GLCM contrast values are about half what they were.
- `similarity` 1.1.0:
  - When the near-duplicate fence Q3 + 1.5 × IQR is 1 or more, the 95th percentile of the pair similarities is the threshold. The API returns `auto_rule`, `auto_rule_text`, `fence` and `p95`, plus `threshold_rule` on neighbours, compare and Studio comparison scenes, and the pages say which rule was used.
  - Specimens with results from an older analyzer version are left out with a reason, until remeasured.
- `e001` 1.1.0: the redundancy finding states its threshold rule and uses the fallback.
- `make remeasure` (`cli remeasure`, `--dry-run`, `--item`): re-runs outdated results in dependency order, keeps the old ones, recomputes the snapshots, and saves a before → after report in `data/reports/`. CI runs `remeasure` then `reproduce` on the fixtures.

## 0.11.0 — M11: reproducibility and polish

No analyzer, similarity, experiment or styling output changed.

- `make reproduce` (`python -m wardrobe_lab.cli reproduce`, also `wardrobe-lab-cli`): re-runs normalise, isolation (owner corrections included), every analyzer, similarity and experiment snapshots and outfit runs from the stored inputs and compares, exactly unless `--rtol`/`--atol` is given; read-only; skips steps stored by an older method version; `--all`, `--item`, `--json`; exit 1 on any difference (ARCHITECTURE.md, "Reproducibility").
- `make export-methods`: software versions, every method and its parameters, and per storyboard every scene's sources with their parameters, owner overrides, mask corrections and styling rules.
- `backend/scripts/seed_fixtures.py` and `make reproduce-fixtures`: a synthetic collection built from scratch and reproduced.
- `make bench`: a 12 MP photo through the whole analysis; 3.9 s for the slowest fixture on a 4-core x86-64 container (limit 10 s).
- `make a11y`: axe-core (WCAG 2.1 A/AA) and keyboard checks on all 11 pages. Fixed on the way: statement markers now read their description as text (a `span` may not carry `aria-label`); the similarity matrix is a group of buttons rather than an image hiding them; archive plates are named by their visible text; footnote back-links are underlined and named.
- CI (`.github/workflows/ci.yml`): backend on Python 3.11 and 3.13, frontend lint/tests/build, reproduce on fixtures, method export, API types up to date, bench, accessibility.
- Quick start: Node.js 22.22+ is required (jsdom 31) and pinned (`frontend/.nvmrc`, `engines`); `make setup PYTHON=…` picks the Python. Verified on a fresh clone.
- Studio: grouped comparison sources now carry their result ids.
- Removed a leftover "Print structure · not measured yet" placeholder from the specimen page.

## 0.10.0 — M10: storyboard and video

Studio video; no analyzer, similarity, experiment or styling output changed.

- Storyboards: transitions (`cut`, `dissolve`, `wipe`), durations in 0.1 s steps, a server-computed timeline at 30 fps (overlaps of up to 12 frames) with a note outside 30–60 s, a board version raised by every change, duplicate, and the default Experiment 001 board (eight scenes: your footage, title, your footage, specimen, colour, pattern, outfit, closing) from current data.
- Your footage: clips, photos and audio uploaded to `data/studio/media/<sha256>/`; served copies only (H.264 proxy, AAC audio, poster, upright photo) with all metadata and location removed; `had_location` recorded. Template-over-clip scenes with trims and mute; a *Your footage* template with a placeholder that blocks export; a ▷ *Your footage* marker. Voiceover with offset and volume, recorded in the browser or uploaded.
- Export: MP4 of the whole board or one scene, each scene as its own MP4, transparent overlay PNG sequences, and a bundle zip with `sources.json`, `sources.txt` and `captions.txt`. Frames are drawn in the browser from the same templates and encoded by ffmpeg (ARCHITECTURE.md, "Video pipeline").
- ffmpeg is bundled through `imageio-ffmpeg` (new dependency); `WARDROBE_LAB_FFMPEG` overrides it.
- Migration `0007`: `studio_media`, `studio_exports`; new columns on `storyboards` and `scenes`.
- API: `POST /api/studio/storyboards/default`, `POST /api/studio/storyboards/{id}/duplicate`, `/api/studio/media…`, `/api/studio/renders…`.
- Editor: drag and Alt+↑/↓ reorder (focus kept), transition and clip fields, length meter, whole-board preview with play and scrub, media panel.

## 0.9.0 — M9: outfit recommendations

New styling method (statement kind: opinion); no analyzer, similarity or experiment output changed.

- `styling.rules` engine **v1.0.0** (ARCHITECTURE.md, "Styling rules engine"):
  - four tested check types (`count`, `colour_distance`, `metric_difference`, `combination`), picked and parameterised in YAML; the YAML cannot run code;
  - validation with the YAML line of every mistake;
  - candidates: every combination of 2–4 pieces; constraints filter (checks that can only get worse prune larger candidates, and are counted), preferences score (passed weight ÷ total weight);
  - a trace per outfit: every rule's outcome and the measured and recorded values it used.
- Default `styling_rules.yaml`: features a print; one statement print unless prints are tonal; one shoe and one bag; a garment and no competing garments; preferences tonal-print-pairing (every print pair within ΔE00 12 and ≥ 1 SD apart in print intensity), echo-the-ground and oxblood-accent.
- Migration `0006`: `styling_rule_sets` (every saved version, one active), `outfit_runs` and `outfit_recommendations` (opinion, reused by a fingerprint of rules, engine version, records and result ids), `outfit_feedback` (recorded, history kept).
- API: `GET/PUT /api/styling/rules`, `GET /api/styling/rules/default`, `POST /api/styling/rules/preview`, `GET /api/outfits`, `POST /api/outfits/evaluate`, `POST /api/outfits/feedback`. Methods lists `styling.rules` (stage: styling, marked opinion).
- Outfits page (`/outfits`): outfits marked *styling opinion*, the reasons in words, a "Why" table of every rule, worn / rejected / clear (recorded; never changes a score), the combinations each constraint removed, and pieces not in the pool.
- Rules editor (`/outfits/rules`): the YAML with a live preview, errors that jump to their line, save as a new version, load the default. Saving the text of an earlier version makes it active again.
- Studio: outfit application template (the pieces, the rules that fired with their scores, the score); pick a recommendation or your own pieces (*your choice*, scored by the same rules, with a warning when they would reject it). The starting board adds the top outfit. A new statement marker, ◇ *Your choice*.

## 0.8.0 — M8: Experiment 001 findings

New experiment method; no analyzer and no similarity output changed.

- Experiment plug-ins: `ExperimentDef` gains `version`, `required_analyzers`, `collect` and `compute`; `services/experiments.run` stores each run as a collection snapshot (kind `experiment`) keyed by a fingerprint of inputs, records, parameters and reference date.
- `experiment.e001` **v1.0.0** (EXPERIMENTS.md, ARCHITECTURE.md): ten findings and the Obsession Profile, with seeded null references (1,000 draws) and a 10,000-permutation test for escalation (seed 42).
- API: `GET /api/experiments` and `GET /api/experiments/{id}/findings`. Methods lists `experiment.e001` (stage: experiment); run counts now separate similarity and experiment snapshots.
- Findings page (`/findings`): Fig. 1 Obsession Profile, then one section per finding with value, formula, *n*, statement kinds, labelled statistics, a figure with a data table, and links to the pieces behind it.
- Studio: collection insight template (one finding: value, percentile against chance, chart, formula); the starting board adds one per available finding. The provenance line now labels recorded findings *Recorded* (and escalation *Measured × recorded*), and the masthead names the experiment, not the finding.
- Known: on small collections the M7 near-duplicate rule (Q3 + 1.5 × IQR) can exceed 1, so nothing is flagged; both the Similarity and Findings pages show the threshold, and the redundancy curve shows every threshold.

## 0.7.0 — M7: similarity

New collection-level methods; no per-item analyzer changed.

- `features` **v1.0.0** and `similarity` **v1.0.0** (ARCHITECTURE.md):
  - palette EMD in ΔE00 and Euclidean distance over eight z-scored texture features, each scaled by its collection maximum and combined with weights (0.6 and 0.4 by default);
  - shared colours (flows within 5 ΔE00);
  - near-duplicates above Q3 + 1.5 × IQR or an owner threshold;
  - average-linkage order and a principal-coordinates map.
- Migration `0005`: `collection_snapshots`, keyed by a fingerprint of method versions, weights and input result ids, and reused while unchanged.
- API: `GET /api/similarity`, `GET /api/items/{id}/neighbours` and `GET /api/similarity/compare`. Methods lists `similarity` (stage: collection) with its snapshot count.
- Similarity page:
  - Fig. 1: the clustered matrix, with near-duplicates outlined in oxblood; a cell opens the comparison.
  - Fig. 2: the map.
  - The near-duplicate list, with the threshold rule stated.
  - Editable weights and threshold, kept in the browser.
- Compare page: both specimens, the similarity broken down term by term, the palette flow as ribbons, shared colours, and the texture features with z-scores.
- Specimen page § 5 shows the five nearest neighbours.
- Studio:
  - Garment comparison template for 2 to 4 specimens: photographs and palettes, the palette flow for two, and distances, shared colours and rank.
  - Scenes pin a similarity snapshot.
  - The starting board compares the first specimen with its nearest neighbour.
- SciPy is now a declared dependency (it was already installed with scikit-learn).

## 0.6.0 — M6: print structure and complexity

New analyzers; `colour.kmeans_lab` is unchanged.

- `print.structure` **v1.0.0** (ARCHITECTURE.md), which requires the colour result:
  - print layer (pixels not in the ground colour) and motifs as its connected pieces: count, density per 10,000 px, median size and IQR;
  - edge density from Canny with fixed thresholds (changed from the planned per-item median rule, so items are comparable);
  - RMS and Michelson contrast of L*, and ΔE₀₀ between ground and darkest print colour;
  - edge map, print layer and motif positions stored.
- `texture.glcm_fft` **v1.0.0**:
  - GLCM statistics in NumPy (32 levels, distances 1 and 4, four directions, masked pairs);
  - L* entropy;
  - FFT on the largest square inside the item (changed from a masked patch, whose outline polluted the spectrum): high-frequency share, dominant period with prominence, spectrum image.
- Dependent analyzers: input result ids are part of the reuse key, so setting k re-measures the print and resetting it reuses the earlier result.
- API: `GET /api/items/{id}/print`, and `GET /api/collection/print` (Print Intensity Index with `weights=metric:w`). Items carry a print summary.
- Specimen page § 4 Print:
  - Fig. 3: edges, print layer or motifs over the cutout, with the analysed patch marked.
  - Fig. 4: the patch, its power spectrum and the radial profile.
  - Fig. 5: this specimen against the collection, as strip plots.
  - A table of every measurement with its method.
- Specimens index: the Print Intensity Index, with its formula, editable weights (kept in the browser) and the ranking. No index below 3 specimens.
- Studio:
  - Pattern-analysis template: the edge map wipes in, motifs ring in, then a magnified loupe on the analysed patch and the measurements.
  - Specimen cards gain a print line.
  - The starting board includes a pattern scene.
  - The provenance line and manifest list the print results.

## 0.5.0 — M5: Content Studio I (stills)

No analyzer output changed.

- Experiments registry with Experiment 001. Migration `0004`: `storyboards` and `scenes`.
- Scenes pin their sources (specimen, mask version, colour result, archive counts) and are resolved on every read:
  - `stale` when a newer mask or result exists, with an action to update;
  - `missing` before analysis, and `broken` when a source is deleted; both block export.
- API under `/api/studio`: templates, storyboards (format, ground, safe zones per format), scenes (add, reorder, edit text, entrance and duration, update bindings, delete).
- Studio page:
  - Board settings: three formats (1080 × 1920, 1080 × 1350, 1080 × 1080) and ivory or espresso grounds.
  - Safe-area presets (TikTok, Reels, feed, square), approximate and editable, with preview guides. Elements outside the safe area are flagged.
  - Scene list with reordering, a preview with play and scrub, and text fields with value insertion and the typed-number check.
- Templates: title card, specimen card (cutout, palette strip, colour rows, coverage, k, pixels, owner's note marked as opinion), colour extraction (the stored sample pixels move from where they were measured into a strip drawn at the exact shares), closing card. A provenance line is in every frame.
- Export: PNG, transparent overlay PNG and SVG per scene, with fonts and photographs embedded; a bundle with every scene, captions, `sources.json` and `sources.txt`.

## 0.4.0 — M4: colour analysis

- Colour science: exact sRGB ↔ CIELAB (D65) and CIEDE2000, tested against all 34 Sharma et al. pairs; fixed colour-name table (CSS Color 4, 139 names).
- `colour.kmeans_lab` **v1.0.0** (ARCHITECTURE.md):
  - K-means in CIELAB on the eroded mask; k by silhouette, taking the largest k within 5 % of the best, or set by you.
  - Clusters merged when closer than ΔE₀₀ 3 or when there is no gap between them.
  - Reports HEX, sRGB, Lab, share and nearest name per colour; silhouette scores, merges, histogram, sample pixels and a label map are stored too.
- Analyzer registry and pipeline service. Migration `0003`: `analysis_results`. Results are reused when nothing changed. Analysis runs after upload and after every mask change, and your chosen k is kept through mask changes.
- API: `GET/POST /api/items/{id}/colour`, result files, `GET /api/methods`, `POST /api/analysis/pending`. Items carry a colour summary.
- Specimen page § 3 Colour:
  - Fig. 1 palette strip and Fig. 2 a*–b* plot, both with a data table.
  - How k was chosen, the merges, and a control to set k.
  - A warning when the colours were measured on a mask that has isolation warnings.
- Archive plates show the measured palette. A Methods page lists every method.
- The masthead now states real counts (specimens, colour-measured). It previously said "No specimens analysed" whatever the archive held.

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
