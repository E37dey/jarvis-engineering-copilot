# Engineering Materials — Selection & Properties Reference

Materials science + selection logic for mechanical design. Use to pick a
material, predict behavior, and reason about failure. Property values are typical
room-temperature ranges (verify a datasheet for design-critical work).

## 1. Property glossary (what the numbers mean)
- **E (Young's modulus, GPa):** stiffness — elastic stress/strain slope. Sets
  deflection; independent of strength. Steel ≈ 200, Al ≈ 69, Ti ≈ 110.
- **σy (yield strength, MPa):** onset of permanent deformation — the usual design
  limit. **σu (ultimate):** max stress before fracture.
- **Elongation %:** ductility. **Hardness** (HB/HRC/HV): wear/scratch resistance,
  ≈ proportional to σu in steels (σu ≈ 3.45·HB MPa).
- **Toughness / Kıc (MPa·√m):** resistance to crack propagation. **Fatigue/
  endurance limit:** stress survivable for ~10⁶–10⁷ cycles (steels ~0.5·σu;
  Al has NO true endurance limit → finite life).
- **ρ (density):** drives weight. **Specific strength = σy/ρ** and **specific
  stiffness = E/ρ** are the real metrics for lightweight design.
- **CTE (×10⁻⁶/K):** thermal expansion → fit/clearance & thermal stress.
- **Poisson ν** ≈ 0.3 metals, ~0.35–0.4 polymers.

## 2. Metals — the workhorses
| Material | E (GPa) | σy (MPa) | ρ (g/cc) | Notes / use |
|----------|---------|----------|----------|-------------|
| Low-carbon steel (1018) | 200 | 250–350 | 7.87 | cheap, weldable, formable; brackets, frames |
| Medium-carbon (1045) | 200 | 310–530 | 7.85 | heat-treatable; shafts, gears |
| Alloy steel (4140/4340) | 205 | 650–1500 (Q&T) | 7.85 | high strength + toughness; shafts, tooling |
| Stainless 304 (austenitic) | 193 | 215 | 8.0 | corrosion, non-magnetic, not heat-treatable |
| Stainless 316 | 193 | 240 | 8.0 | marine/chemical (Mo) |
| Stainless 17-4 PH | 196 | 1100 (H900) | 7.8 | precipitation-hardened, strong+corrosion |
| Aluminum 6061-T6 | 69 | 276 | 2.70 | general structural, weldable, anodizes |
| Aluminum 7075-T6 | 71 | 503 | 2.81 | aerospace, high-strength, poor weld/corrosion |
| Titanium Ti-6Al-4V | 114 | 880 | 4.43 | best specific strength, biocompatible, costly |
| Cast iron (gray) | 100–140 | — (brittle, σu 150–400) | 7.2 | damping, compression, machinable; housings |
| Brass / Bronze | ~100 | 100–400 | 8.4 | bearings, fittings, low friction |

**Heat treatment of steel (critical):** anneal=soft/ductile; normalize=refine
grain; **quench**=hard+brittle (martensite); **temper**=trade hardness for
toughness. Hardenability needs carbon (≥~0.3%) and alloying. Al & PH steels use
**precipitation/age hardening** (solution treat → quench → age).

## 3. Polymers
| Polymer | Type | σy (MPa) | Tmax (°C) | Notes |
|---------|------|----------|-----------|-------|
| PLA | thermoplastic | 50–60 | ~55 | stiff, brittle, easy FDM, biodegradable, low heat |
| PETG | thermoplastic | 45–55 | ~70 | tough, chemical-resistant, good FDM |
| ABS | thermoplastic | 40–45 | ~95 | tough, higher heat, warps in FDM, acetone-smooth |
| Nylon (PA) | thermoplastic | 50–80 | ~120 | tough, wear/fatigue, hygroscopic; gears, living hinges |
| Polycarbonate (PC) | thermoplastic | 60 | ~120 | impact king, transparent |
| POM/Acetal | thermoplastic | 60–70 | ~100 | low friction, dimensional stability; gears, bushings |
| PEEK | high-perf TP | 90–100 | ~250 | extreme temp/chemical/strength; costly |
| Epoxy / Polyester | thermoset | — | varies | matrices, adhesives, potting (no remelt) |
- Thermoplastics remelt (recyclable, weldable); thermosets cure permanently.
- Glass/carbon **fiber fill** raises stiffness/strength & lowers CTE & creep.
- Polymers **creep** under sustained load and are viscoelastic & T-dependent —
  derate vs metals; UV/chemical aging matters.

## 4. Composites (fiber-reinforced)
- CFRP: very high specific stiffness/strength, anisotropic (ply layup defines
  properties), low CTE, costly, brittle failure, no yielding. GFRP: cheaper,
  lower stiffness. Design by laminate (0/±45/90), watch interlaminar shear and
  free edges; joints are the weak point (bolted ↓ strength, bonded preferred).

## 5. Selection logic (Ashby method, condensed)
1. **Translate** design need → function, objective (min mass/cost), constraint
   (stiffness, strength, T, corrosion), free variable (geometry).
2. **Material indices** — choose to maximize:
   - Stiff, light tie (axial): `E/ρ`. Stiff light beam (bending): `E^½/ρ`.
     Stiff light panel/plate: `E^⅓/ρ`.
   - Strong light tie: `σy/ρ`. Strong light beam: `σy^⅔/ρ`.
   - Spring / max elastic energy: `σy²/E`.
3. **Screen** on hard constraints (T limit, corrosion, electrical, FDA, cost),
   then **rank** by index. (This is why Ti/CFRP win in aerospace, Al in general
   light structure, steel where stiffness-per-cost rules.)

## 6. Failure modes — design against the right one
- **Yield/overload** (ductile): keep σ_max < σy / FoS.
- **Fracture** (brittle / flawed): K < Kıc; cast iron, ceramics, cold steel,
  CFRP fail with little warning → higher FoS, avoid stress concentrations.
- **Fatigue** (cyclic): the #1 cause of mechanical failure. Driven by stress
  range + concentrations (sharp corners, holes, threads, weld toes). Mitigate:
  generous fillets, smooth finish, residual compressive surface (shot peen),
  avoid notches. Al/most non-ferrous have no endurance limit → design for finite
  life. Steel endurance limit ≈ 0.5·σu (knock down for surface/size/load).
- **Buckling** (slender compression): Euler `P_cr = π²EI/(KL)²` — stiffness &
  geometry, not strength, govern; columns/thin walls.
- **Creep** (high T or polymers under load): time-dependent deformation; derate.
- **Wear / corrosion / galling:** material pair, hardness, lubrication, coatings;
  galvanic corrosion when dissimilar metals contact in an electrolyte.
- **Stress concentration factor Kt:** local σ = Kt·σ_nominal at holes/fillets/
  notches (Kt ~2–3 typical) — always fillet re-entrant corners.

## 7. Quick design defaults
- Factor of Safety: ductile static 1.5–2; brittle/uncertain 2.5–4; fatigue/
  life-critical higher. Use yield for ductile, ultimate for brittle.
- Match CTE in constrained assemblies or allow expansion (slots, gaps).
- Avoid dissimilar-metal galvanic couples (e.g. Al + stainless) without isolation.
