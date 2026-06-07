# Welding & Joining — Engineering Reference

Process selection, joint design, weld symbols, defects, and design-for-welding.
Pairs with engineering_materials (weldability, HAZ), mechanical_design (joint
loading), engineering_drawing (weld symbols on drawings).

## 1. Welding processes
| Process | a.k.a. | Best for | Notes |
|---------|--------|----------|-------|
| GMAW (MIG) | wire feed | steel/Al, production, thick & thin | fast, easy, needs shielding gas; flux-core for outdoor |
| GTAW (TIG) | — | thin, Al/stainless/exotic, precision | highest quality, slow, skilled |
| SMAW (stick) | arc/MMA | field, structural steel, dirty conditions | portable, no gas, slag |
| SAW | submerged arc | thick plate, long straight welds | high deposition, automated |
| RSW | spot weld | sheet-metal assemblies, auto bodies | fast, no filler, lap joints |
| Laser / EB | — | precision, deep narrow welds, low distortion | costly, tight fit-up; EB in vacuum |
| Brazing | — | dissimilar metals, thin, leak-tight | filler melts <base, capillary, ~450 °C+ |
| Soldering | — | electronics, plumbing | <450 °C, low strength |

## 2. Joint & weld types
- **Joints:** butt, lap, tee, corner, edge.
- **Weld types:** fillet (most common, triangular at a tee/lap — sized by **leg**
  and **throat** = 0.707·leg), groove/butt (V, bevel, U, J — for full penetration
  in butt joints), plug/slot, spot/seam.
- **Full penetration** groove weld can develop the full base-metal strength; a
  fillet is sized by throat shear.

## 3. Weld strength (sizing)
- Fillet weld is checked in **shear on the throat**:
  allowable load `P = 0.707·leg·L·τ_allow`. Size leg to the load; min/max leg vs
  plate thickness per code (don't over-weld — distortion + cost).
- Loads: treat weld groups like bolt patterns (direct + moment-induced shear;
  vector-sum the worst-loaded point).
- **Fatigue:** welds are fatigue-weak — the toe is a stress concentration + has
  residual tensile stress + possible defects. Design weld details to code
  fatigue classes; grind/peen toes, avoid intermittent welds in fatigue, put
  welds in low-stress regions, avoid loading transverse fillet toes cyclically.

## 4. Metallurgy & distortion
- **HAZ (heat-affected zone):** base metal near the weld is re-heat-treated —
  can harden/embrittle (hardenable steels) or soften (work-hardened/aged Al,
  T6 → annealed). Control with preheat, heat input, post-weld heat treat (PWHT).
- **Weldability:** low-carbon steel excellent; high-carbon/alloy needs preheat
  (carbon equivalent CE > ~0.4 → preheat to avoid cracking). Al weldable (TIG/
  MIG, watch oxide & distortion). Stainless: watch sensitization (Cr-carbide,
  use low-C "L" grades) and higher distortion (low k, high CTE).
- **Distortion & residual stress:** welding shrinks on cooling → angular/
  longitudinal distortion + locked-in tensile residual stress. Mitigate:
  balanced/symmetric weld sequence, minimal weld size, fixturing, back-step,
  preheat, stress relief.
- **Defects:** porosity (gas/contamination), lack of fusion/penetration, slag
  inclusion, undercut, cracking (hot/cold/hydrogen). Inspect by visual, dye-
  penetrant, MT, UT, RT per criticality.

## 5. Weld symbols (ASME/AWS A2.4, on drawings)
- Reference line + arrow + tail. **Below the line = arrow side; above = other
  side.** Symbol shape encodes weld type (triangle = fillet, V/bevel = groove).
- Numbers: leg size to the left of the symbol; length & pitch to the right
  (e.g. `6` ◣ `50-100` = 6 mm fillet, 50 long, 100 pitch intermittent).
- Tail holds process/spec. Circle at the elbow = **weld all around**; flag =
  **field weld**. Contour/finish symbols for flush/convex.

## 6. Design-for-welding rules
- Provide torch/electrode **access**; avoid welds in tight corners.
- Prefer fillet (no edge prep) over full-penetration groove unless strength
  needs it; don't oversize fillets.
- Locate welds in low-stress, low-fatigue regions; avoid clustering welds (heat
  build-up/distortion) and intersecting welds.
- Design for fit-up (consistent gaps); allow for shrinkage in dimensions.
- Use symmetry to balance distortion; specify weld sequence for critical parts.
- For dissimilar metals / leak-tight / heat-sensitive parts consider **brazing**
  or **adhesive** instead. Adhesives: design for **shear/large area**, not
  peel/cleavage; surface prep dominates.
