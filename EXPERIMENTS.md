# Experiments

Each experiment is one question, answered with measurements that can be repeated. Each one is also an episode of the TikTok series.

## Template

Every experiment section uses these headings:

1. **Question** — one sentence.
2. **Hypotheses** — written before any data is analysed, so the result can contradict them.
3. **Specimens** — what is included and excluded, and how items are photographed.
4. **Measurements** — analyzers used, with versions.
5. **Metrics** — each defined by a formula, its kind (measured / recorded / opinion), and how to read it.
6. **Limitations** — what the method cannot tell you.
7. **Results** — filled in after running; dated, with analyzer versions and *n*.
8. **Episode notes** — which figures are exported and in what order.

---

## Experiment 001 — Can you quantify an obsession?

### Question

How concentrated, repetitive and distinctive is the owner's animal-print collection, measured from photographs?

"Obsession" is not measurable directly. The experiment turns it into three measurable properties: **concentration** (how narrow the palette and print types are), **redundancy** (how many pieces are near-copies of each other) and **escalation** (whether pieces have become bolder over time, if acquisition dates are recorded).

### Hypotheses (to be written by the owner before analysis)

Examples, to be replaced:

- H1: More than half of the collection's print pixels fall within three colour families (camel, espresso, black).
- H2: At least 20 % of pieces have a near-duplicate in the collection.
- H3: Pieces acquired more recently have a higher Print Intensity Index.

### Specimens

- **Included:** every garment, shoe, bag and accessory with an animal print, plus up to 15 solid "partner" pieces used for outfit rules (marked `print_family: none`; excluded from print metrics).
- **Photographing protocol:** flat lay or hanger, plain matte backdrop (ivory or grey), diffuse daylight or one consistent light, no flash, camera parallel to the item, whole item in frame with a margin, same camera for the whole set. Optional: an 18 % grey card in the first shot of each session for later colour correction.
- **One photo per item** for the MVP (front view). Recorded fields as in `REQUIREMENTS.md` R1.4–R1.5.

### Measurements

`normalise v1`, `segmentation.grabcut v1`, `colour.kmeans_lab v1`, `print.structure v1`, `texture.glcm_fft v1`, `features v1`, `similarity v1`, `experiment.e001 v1`. Definitions in `ARCHITECTURE.md`.

### Metrics

| Metric | Kind | Definition | Reading |
|---|---|---|---|
| **Print share** | recorded | Print pieces ÷ all catalogued pieces. Only meaningful if the owner catalogues the whole wardrobe; otherwise reported as a count. | Size of the obsession |
| **Collection palette** | measured | All print items' cluster colours, re-clustered in CIELAB (k by silhouette), weighted by pixel share × 1/item (each item counts equally). | What the collection "looks like" |
| **Palette concentration** | measured | Herfindahl–Hirschman index over collection palette shares, H = Σ sᵢ². Also reported as the effective number of colours 1/H. | 1/H near 1 → one colour story; high → varied |
| **Ground-colour spread** | measured | Median pairwise ΔE₀₀ between the items' ground colours. | Low → the same base again and again |
| **Redundancy rate** | measured | Share of items whose nearest neighbour's similarity exceeds the near-duplicate threshold (default chosen from the similarity distribution: Q3 + 1.5 × IQR, fixed and stated per run). | How many pieces are "another one of those" |
| **Distinctiveness** | measured | Per item: 1 − similarity to its nearest neighbour. | The most and least unique pieces |
| **Print Intensity Index** | measured | Mean of z-scores (within the print pieces) of edge density, motif density, RMS contrast, L* entropy, GLCM contrast and high-frequency energy (RMS L*, texture v1.1): the M6 index with equal weights. Weights shown and configurable on the Archive. | Boldness ranking |
| **Print-family mix** | recorded | Counts and shares by recorded print family; Shannon diversity of families. | Leopard loyalty vs range |
| **Escalation** | measured × recorded | Spearman correlation between acquisition date (recorded) and Print Intensity Index (measured), with a permutation p-value (10,000 permutations, seed 42). Shown only if ≥ 10 items have dates. | Is the obsession getting louder? |
| **Wear rate** | recorded | Times worn ÷ months owned, if recorded. | Love vs hoarding |
| **Obsession Profile** | summary | Not a single score. A five-axis figure (palette concentration, ground sameness, redundancy, escalation, family loyalty), each as a percentile against a simple, seeded null reference, oriented so higher means narrower or more repetitive than chance. | The episode's verdict figure |

There is deliberately **no single "obsession score"**: combining unlike quantities into one number would hide the method. The Obsession Profile shows the axes side by side.

#### Implementation notes (`experiment.e001` v1.0.0)

- **Intensity axis → escalation.** The Print Intensity Index is z-scored within the collection, so the collection's mean index is 0 by construction and has no meaningful null. The profile's intensity axis is therefore *escalation*: the percentile of Spearman ρ among the 10,000 permutations with shuffled acquisition dates. It needs 10 dated pieces.
- **Null references** (1,000 draws each, seed 42, mid-rank percentiles):
  - palette concentration: H for random shares over the same k colours (flat Dirichlet);
  - ground sameness: median ground ΔE₀₀ when each piece's ground is drawn at random from all the collection's colours (reported as 100 − percentile, so higher = closer grounds);
  - redundancy: the rate at the same threshold when textures are re-paired at random with other pieces' palettes;
  - family loyalty: Shannon H when every piece's family is drawn uniformly from the nine print families (100 − percentile).
- **Wear rate** uses months = days ÷ 30.4375, up to a reference date (today by default) that is part of the run's fingerprint.
- **Print share** is shown only once at least one piece has a recorded print family; unrecorded pieces are counted as print in the measured findings and listed.
- **Near-duplicate threshold:** the Tukey fence can exceed 1 on a small collection (seen at 1.2–2.0 with 7–8 test pieces), so no piece could be flagged. Since e001 v1.1 (similarity v1.1) the 95th percentile of the pair similarities is used then, and the finding states which rule applied. That flags the most alike pairs of this collection whatever they are, so read it together with the redundancy curve, which shows the rate at every threshold from 0.50 to 1.00.

### Limitations

- Colour depends on lighting and camera; without a grey card, absolute colours are approximate and only comparisons within one consistent photo session are strong.
- One photo per item: folds, shadows and the angle affect the print metrics.
- Physical scale is not known from a photo; motif size is relative.
- GrabCut can fail on items whose colour matches the backdrop (e.g. camel on beige); such items are flagged and corrected by hand.
- Print family is recorded by the owner, not detected.
- The near-duplicate threshold is a choice; the result is shown at the chosen threshold and as a curve over thresholds.

### Results

*Not yet run.*

### Episode notes (draft)

1. Cold open: the whole collection as a grid of specimen plates.
2. Fig. 1 — Collection palette (measured).
3. Fig. 2 — Palette concentration: effective number of colours.
4. Fig. 3 — Similarity matrix with near-duplicates outlined.
5. Fig. 4 — Print Intensity ranking: boldest to quietest.
6. Fig. 5 — Escalation over time (if dates exist).
7. Verdict — Obsession Profile.
8. Coda — three outfits from the rules (*styling opinion*).

---

## Ideas for later experiments

| ID | Question | New measurement needed |
|---|---|---|
| 002 | Do I have a colour signature across my whole wardrobe? | Whole-wardrobe catalogue; colour-harmony analysis |
| 003 | What is my most versatile piece? | Outfit graph: count valid outfits per item under the rules |
| 004 | Does what I wear match what I buy? | Wear log (recorded) vs collection (measured) |
| 005 | Is "quiet luxury" measurable? | Logo detection, texture subtlety metrics |
| 006 | How does lighting change the colour of a garment? | Grey-card correction; repeated shots under controlled lights |
