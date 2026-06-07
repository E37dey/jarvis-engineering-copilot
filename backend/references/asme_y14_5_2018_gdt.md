# ASME Y14.5-2018 — GD&T Reference (distilled for the JARVIS CAD agent)

Authoritative summary of *Dimensioning and Tolerancing, ASME Y14.5-2018*
(revision of Y14.5-2009). Apply these rules whenever you create dimensioned
parts, make engineering drawings, or reason about fits, datums, and tolerances.
Units: millimeters unless otherwise specified (§4.2). All dims/tolerances apply
at 20 °C and in the free state unless noted (§4.1 m, n).

---

## 1. Fundamental rules (§4.1) — always hold
- Every feature must be fully toleranced; nothing is left to scaling or
  assumption. Dimensions must yield exactly one interpretation (§4.1 a–d).
- Define the part **without** specifying the manufacturing method (§4.1 e) —
  give the hole diameter, not "drill".
- Implied **90°** between center lines shown at right angles (§4.1 j). Implied
  **90° / 0° BASIC** when features are located by basic dims and geometric
  tolerances establish the relationship (§4.1 k, l).
- A dimension applies only at the drawing level where it is stated (§4.1 p).
- The as-designed value is **not** a manufacturing target unless noted (§4.1 q).
- Right-handed coordinate system unless otherwise specified (§4.1 r).

## 2. Limits of size — Rule #1, the Envelope Principle (§5.8.1)
- The surface of a regular feature of size **shall not violate the envelope of
  perfect form at MMC** (the true geometric form at maximum material). At MMC
  the part must have perfect form; form error is only allowed as the feature
  departs from MMC toward LMC, up to that departure.
- No default perfect-form requirement at LMC.
- **Exceptions to Rule #1 (§5.8.2):** stock items; the free-state modifier Ⓕ;
  when a straightness/flatness tolerance is applied to the feature of size;
  when the Independency symbol Ⓘ is used; when average diameter is specified.

## 3. Material condition & boundary modifiers (§5.9, Rule #2)
- **RFS / RMB is the default** (§5.9.1, Rule #2). MMC Ⓜ or LMC Ⓛ may be added to
  a geometric **tolerance value**; MMB Ⓜ or LMB Ⓛ may be added to a **datum
  feature reference** to override the RMB default.
- **CRITICAL — what can NOT take Ⓜ/Ⓛ (§5.9.1 NOTE):** circular runout, total
  runout, **orientation tolerances applied to a surface**, profile of a line,
  profile of a surface, circularity, and cylindricity **cannot** be modified to
  MMC or LMC. Ⓜ/Ⓛ are only meaningful on a tolerance that controls the
  **axis or center plane of a feature of size** (e.g. position, or orientation
  of a hole/pin axis). Putting Ⓜ on `⊥`/`∥`/`⌖`(profile) of a *surface* is
  invalid.
- **MMC** = feature contains the maximum material (smallest hole / largest
  shaft). **LMC** = least material (largest hole / smallest shaft) (§3.40–3.41).
- **Bonus tolerance:** at MMC, as the feature departs from MMC the positional/
  orientation tolerance grows by the amount of departure (§5.9.4). Zero-tol-at-
  MMC (§5.9.5) ties all available tolerance to size departure.
- **Virtual Condition (VC):** constant boundary = MMC ∓ geometric tol (internal:
  MMC − tol; external: MMC + tol) (§3.70, §5.12).

## 4. Datums & the Datum Reference Frame (Section 7)
- A datum is a theoretically exact point/axis/line/plane derived from the **true
  geometric counterpart** of a datum feature (§3.14, §7.5).
- **Order of precedence matters:** list datum features left→right in the FCF =
  primary, secondary, tertiary (§7.10). Precedence + material boundary changes
  the meaning — do not reorder casually.
- **Degrees of freedom constrained by a PRIMARY datum feature (§7.3, Fig 7-3):**
  - Planar (flat) → datum **plane**, constrains 3 DOF (1 translation + 2 rotation).
  - Width (2 parallel faces) → datum **center plane**, 3 DOF.
  - Spherical → datum **point**, 3 DOF (all translation).
  - Cylindrical → datum **axis**, 4 DOF (2 trans + 2 rot).
  - Conical → axis + point, 5 DOF.
  - A part has 6 DOF total (3 trans x,y,z; 3 rot u,v,w) (§7.2).
- A primary datum feature that is **planar cannot take MMB/LMB**; size datum
  features (cylinder/width) can (§7.11.3).
- Datum feature symbol: letter in a box on a leader ending in a (filled or open)
  triangle. Use A,B,C… excluding **I, O, Q** (§6.3.2). Never attach the datum
  triangle to a center line/axis.

## 5. Feature Control Frame composition (§6.4)
Left→right compartments:
1. one of the 12 geometric characteristic symbols;
2. tolerance value — prefix `Ø` for a diameter (cylindrical) zone, `SØ` for
   spherical; then optional material modifier Ⓜ/Ⓛ, then other modifiers
   (`Ⓟ` projected, `Ⓕ` free state, `Ⓣ` tangent plane, `Ⓤ` unequal profile, `△`
   dynamic profile);
3. datum references in precedence order, each optionally followed by Ⓜ/Ⓛ.
- Composite FCF: one symbol, two+ stacked segments — upper = pattern-locating
  (PLTZF, larger, locates the pattern), lower = feature-relating (FRTZF, tighter,
  controls feature-to-feature, only orientation constrained to repeated datums)
  (§6.4.4, §10.5.1, §11.6).

## 6. The 12 geometric characteristics (Fig 6-1) & their datum needs
| Type | Symbol | Datums? | Can use Ⓜ/Ⓛ? |
|------|--------|---------|--------------|
| Straightness | `—` | no | yes (only on a FOS / derived median line) |
| Flatness | `▱` | no | yes (only on a FOS / derived median plane) |
| Circularity | `○` | no | **no** |
| Cylindricity | `⌭` | no | **no** |
| Profile of a line | `⌒` | usually | **no** |
| Profile of a surface | `⌓` | usually | **no** |
| Angularity / Perpendicularity / Parallelism | `∠` `⊥` `∥` | **required** | only on a FOS **axis/center-plane**, NEVER on a surface |
| Position | `⌖` | usually | yes (this is the main user of Ⓜ/Ⓛ) |
| Circular runout | `↗` | required | **no** |
| Total runout | `↗↗` | required | **no** |
- Form (straightness, flatness, circularity, cylindricity) = **no datums**.
- Orientation & runout & profile-to-datum = **need datum(s)**; orientation
  controls only rotation (not location) (§9.3).
- **Removed in 2018:** concentricity and symmetry symbols are gone — control
  coaxial/symmetric features with **position** or **profile** instead (Foreword,
  App. D).

## 7. Profile — the preferred location control for surfaces (Section 11)
- Profile of a surface `⌓` defines a 3-D tolerance zone along the true profile;
  use it (with datum refs) to locate/orient/size surfaces. The 2018 standard
  **prefers profile over directly-toleranced location dims** for surfaces
  (directly toleranced location dims for surfaces are now only an alternative
  practice — Mandatory App. I).
- Default profile zone = uniform, **equal bilateral**, centered on true profile.
  Use the `Ⓤ` unequally-disposed symbol + a second value for unilateral/unequal.
- `△` dynamic profile modifier: refine **form** while letting **size** float.

## 8. Position & fasteners (Section 10, App. B)
- Position locates the axis/center-plane of a feature of size to a true position
  (basic dims) within a (usually `Ø`) zone; specify RFS/MMC/LMC (§10.3.1).
- **Floating fastener:** `T = H − F` (H = MMC clearance hole, F = MMC fastener).
- **Fixed fastener:** `T = (H − F)/2` per part (projected tol zone `Ⓟ`
  recommended for the threaded/press-fit part) (App. B, §10.4.1).
- Projected tolerance zone `Ⓟ` for threaded/press-fit holes so fastener tilt is
  controlled outside the part (§10.4.1).

## 9. Runout (Section 12)
- Circular `↗` / total `↗↗` runout controls surfaces of revolution **relative to
  a datum axis, RMB only** (§12.2). Circular = per circular element; total =
  whole surface (two coaxial cylinders / two parallel planes for a face).

## 10. Tolerance expression & dimensioning practice (§4, §5.3)
- mm: leading zero for <1 (`0.5`); no trailing zeros on whole numbers (`12` not
  `12.0`); for bilateral/limit tols the + and − values carry equal decimal
  places (§4.3.1, §5.3.1).
- Diameter symbol `Ø` precedes all diameter values; `R`, `SR`, `CR` for radius /
  spherical radius / controlled radius (§4.5.1–2, §6.3.7).
- Counterbore `⌴`, countersink `⌵`, depth `↧`, square `□`, `nX` for repeats.
- Basic dimension = boxed value (theoretically exact) (§3.26, §6.3.4).
- Reference dimension = in parentheses `(50)` (§3.28).

## 11. Symbol proportions (Nonmandatory App. C) — for drawing renderers
With `h` = text/letter height inside the frame:
- FCF / frame height = **2h**; datum letter box = 2h × 2h.
- Diameter `Ø`, position `⌖`, circularity `○` ≈ **1.5h** tall; flatness
  parallelogram = 2h wide × h tall; angularity 30°, cylindricity/parallelism leg
  60°. Datum triangle from a 60° apex, height ≈ h (may be filled or open).
- Material-modifier circles (Ⓜ Ⓛ Ⓟ Ⓕ Ⓣ Ⓤ Ⓘ) = 2h diameter.

---
### Quick compliance checklist (apply before emitting any FCF)
1. Does the characteristic legitimately take this **datum** arrangement?
   (form = none; orientation/runout/profile-to-datum = required.)
2. Is **Ⓜ/Ⓛ** only on a position / FOS-axis tolerance — **never** on a surface
   orientation, profile, circularity, cylindricity, or runout? (§5.9.1 NOTE)
3. Datum letters in true **precedence** order; no I/O/Q; planar primary has no
   MMB/LMB.
4. `Ø` prefix present iff the zone is cylindrical; basic dims boxed; location of
   surfaces preferably by **profile**, not ± location dims.
5. No concentricity/symmetry symbols (removed in 2018).
