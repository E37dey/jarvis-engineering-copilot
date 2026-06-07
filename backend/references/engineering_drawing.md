# Engineering Drawing & Drafting — Reference

How to produce a correct, readable technical drawing (ASME Y14 / ISO 128 family).
Pairs with the ASME Y14.5-2018 GD&T reference (dimensioning/tolerancing rules).

## 1. Projection & views
- **Third-angle projection** (ASME/US default): top view above front, right view
  to the right of front. **First-angle** (ISO/Europe): mirrored arrangement.
  Always show the projection symbol in the title block.
- Standard 6 views; show only those needed. Front view = most descriptive/most
  detail, fewest hidden lines, natural orientation.
- **Auxiliary views** for inclined faces (true shape). **Detail views** (scaled
  up) for small features. **Removed/rotated** views as needed.

## 2. Sections (cut to reveal interior)
- **Full, half, offset, broken-out, revolved, removed** sections.
- Section (hatch) lines at 45°, evenly spaced; different parts in an assembly get
  different hatch angles/spacing. Don't section ribs/webs/fasteners/shafts when
  cut lengthwise (they're shown un-hatched by convention).
- Cutting-plane line + arrows show where and which direction the view looks.

## 3. Line conventions (ASME Y14.2) — line "alphabet"
- **Visible** (object) — thick continuous.
- **Hidden** — thin dashed (omit when they clutter; prefer a section).
- **Center** — thin long-short-long; mark axes & circle centers.
- **Dimension/extension/leader** — thin continuous; gap from object on extension.
- **Phantom** — thin long-double-short (alt positions, adjacent parts).
- **Cutting plane** — thick dash; **Section/hatch** — thin.
- **Break** — long thin freehand / short thick zigzag.

## 4. Dimensioning practice (ASME Y14.5 §4)
- Dimension to **visible** outlines, in **true-profile** views; never to hidden
  lines. Place dims **outside** the view where practical; group & align them.
- First dim line ≥10 mm off the part, ≥6 mm between stacked dim lines; stagger
  numerals; avoid crossing dim/extension lines.
- One interpretation only; don't over-dimension (no redundant chains) and don't
  under-dimension. Choose chain / baseline / direct to control stack-up
  (baseline reduces accumulation; direct gives least tol between two features).
- `Ø` before all diameters, `R`/`SR`/`CR` for radii, `nX` for repeats, `□` square,
  `⌴` counterbore, `⌵` countersink, `↧` depth, `°`/`′`/`″` angles.
- **Basic** dimension = boxed (exact, used with GD&T). **Reference** = `(in parens)`.
- mm rules: leading zero `0.5`; no trailing zero on whole numbers `12`; bilateral
  tol values share decimal places.

## 5. Threads, holes, and standard callouts
- Metric thread: `M6×1` (dia × pitch); class e.g. `6g` (ext)/`6H` (int).
- Unified: `1/4-20 UNC-2A`. Tapped + clearance: state both on mating parts.
- Counterbore/countersink callout order: hole dia, then `⌴`/`⌵` dia & depth/angle.
- Hole charts/tables for many/varied holes; tag with letters and `nX`.

## 6. Surface texture (ASME Y14.36 / ISO 1302)
- Surface-finish symbol (check/tick) carries **Ra** (µm) and optional lay,
  waviness, machining-allowance. Typical: turned 1.6–3.2, ground 0.2–0.8,
  bearing/seal faces ≤0.4, as-cast/printed 6–25. Call out only critical faces.

## 7. Sheet, scale, title block
- Sheet sizes: ISO A0–A4 (A3 = 297×420), ANSI A–E. State **scale** (1:1, 2:1,
  1:2…); "DO NOT SCALE DRAWING".
- **Title block** (ASME Y14.1): part name & number, material, finish, scale,
  units, drawn/checked/approved, date, revision, projection symbol, tolerance
  block (general tolerances, e.g. ISO 2768-m, or .X/.XX/.XXX inch bands).
- **Revision table:** rev letter, description, date, approver.
- **General notes:** units, default tolerances, finish, break edges, deburr,
  heat-treat/coating, applicable standards.

## 8. Drawing checklist (before release)
1. Enough views/sections to fully define the part — no ambiguity, no hidden-line
   dimensioning. Correct projection symbol.
2. Every feature dimensioned once; functional datums chosen; GD&T applied to
   function (see Y14.5 ref) and standards-compliant (no Ⓜ on surfaces; no
   concentricity/symmetry symbols).
3. Tolerances realistic for the chosen process (see manufacturing ref); tight
   only where needed; stack-up checked.
4. Threads, holes, finishes, material, treatment all called out.
5. Title block complete; scale stated; notes present; revision logged.
