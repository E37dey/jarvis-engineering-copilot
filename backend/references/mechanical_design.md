# Mechanical Design & Analysis — Engineering Reference

Working formulas and design rules for sizing parts, joints, and machine elements.
Symbols: σ stress (MPa=N/mm²), τ shear, E modulus, I second moment of area,
M moment, F force, FoS factor of safety.

## 1. Stress, strain, deflection (first principles)
- Axial: `σ = F/A`; strain `ε = σ/E`; extension `δ = FL/(AE)`.
- Direct shear: `τ = F/A`.
- Bending: `σ = M·c/I` (c = distance to extreme fiber); `σ_max = M/Z`,
  section modulus `Z = I/c`.
- Torsion (round shaft): `τ = T·r/J`, polar `J = πd⁴/32`; angle `θ = TL/(GJ)`,
  `G = E/[2(1+ν)]`.
- Thermal: free strain `ε = α·ΔT`; if constrained, stress `σ = E·α·ΔT`.
- Combine via von Mises for ductile yield check:
  `σ_vm = √(σ² + 3τ²) ≤ σy/FoS`.

## 2. Section properties (bending/torsion stiffness)
| Section | I (about neutral axis) | Z |
|---------|------------------------|---|
| Rectangle b×h | `b·h³/12` | `b·h²/6` |
| Solid circle d | `π d⁴/64` | `π d³/32` |
| Hollow tube (D,d) | `π(D⁴−d⁴)/64` | `π(D⁴−d⁴)/(32D)` |
> Material far from the neutral axis carries bending → I-beams, tubes, ribs.
> Stiffness scales with h³ in bending: doubling depth ⇒ 8× stiffer. Use this
> before adding material in bulk.

## 3. Beam bending (deflection & max moment)
| Case | M_max | δ_max |
|------|-------|-------|
| Cantilever, end load P, length L | `P·L` | `P·L³/(3EI)` |
| Cantilever, UDL w | `w·L²/2` | `w·L⁴/(8EI)` |
| Simply supported, center P | `P·L/4` | `P·L³/(48EI)` |
| Simply supported, UDL w | `w·L²/8` | `5w·L⁴/(384EI)` |
| Fixed-fixed, center P | `P·L/8` | `P·L³/(192EI)` |
- Design: keep σ_max = M_max/Z < σy/FoS **and** δ within limit (often deflection,
  not strength, governs stiff structures).

## 4. Columns / buckling
- Euler critical load `P_cr = π²EI/(K·L)²`. End factor K: pinned-pinned 1.0,
  fixed-free 2.0, fixed-pinned 0.7, fixed-fixed 0.5.
- Slenderness `λ = KL/r`, radius of gyration `r = √(I/A)`. Short columns yield;
  long columns buckle (use Johnson formula in the transition).

## 5. Fits & tolerances — ISO 286 (limits & fits)
- **Hole-basis** system is preferred (hole = H, vary the shaft). Tolerance grade
  IT01–IT18 sets the band width; letter sets position.
- Common fits (hole-basis):
  - **Clearance:** `H7/g6` (sliding/location), `H7/f7` (running), `H11/c11` (loose).
  - **Transition:** `H7/k6` (locational, light tap), `H7/n6` (tighter).
  - **Interference/press:** `H7/p6` (light press), `H7/s6` (force/shrink fit).
- `H7` is the default precision hole; pair with g6/h6/k6/p6 per function.
- General machining without callout → ISO 2768-m. Reserve tight ITs for bearings,
  seals, dowels, and mating bores.

## 6. Threaded fasteners & joints
- Coarse threads = general; fine = vibration/thin walls/fine adjust.
- **Preload** is the design goal: target ~75% of proof load; clamp force keeps
  joints from fatiguing — a properly preloaded bolt barely sees the cyclic load.
- Torque–tension (approx): `T = K·F·d`, K≈0.2 dry, ~0.15 lubed (huge scatter;
  use angle/stretch control for critical joints).
- Tap/thread depth ≥ 1×d in steel, ≥ 2×d in aluminum/plastic; use heat-set
  inserts or helicoils in soft/printed materials.
- Joint failure modes: bolt tension, thread strip (engagement length), shear of
  pattern, bearing/tear-out at hole (edge distance ≥ 1.5–2× hole dia), prying.
- Welds: size to throat shear; avoid loading weld toes in fatigue; full vs fillet.
- Adhesives: design for **shear**, not peel/cleavage; maximize bond area, thin
  uniform glue line; surface prep dominates strength.

## 7. Power transmission elements (sizing intuition)
- **Shafts:** size for combined bending+torsion + fatigue; keyways/steps are
  stress raisers → fillet them; check critical speed for long/fast shafts.
- **Gears:** ratio = teeth ratio; check bending (Lewis/AGMA) at tooth root and
  surface contact (pitting); align, lubricate, control backlash; module sets size.
- **Bearings:** rolling — select by dynamic load rating C and required L10 life
  `L10 = (C/P)^p · 10⁶ rev` (p=3 ball, 10/3 roller); plain/bushing — PV limit.
- **Springs:** rate `k = G·d⁴/(8·D³·N)` (helical comp.); design stress for fatigue.
- **Belts/chains:** wrap angle, tension, speed; chains for high torque/positive
  drive, belts for quiet/compliant.

## 8. Design process & GD&T linkage
1. Define loads (static, dynamic, thermal, worst case) and FoS from criticality.
2. Pick material (see materials ref) and candidate geometry.
3. Size by the governing mode (strength, deflection, buckling, fatigue, wear).
4. Apply **GD&T** (see ASME Y14.5 ref) to the *function*: datums on mating/
   locating features; position+MMC on fastener-pattern holes (bonus tol = free
   assembly margin); profile to locate/orient surfaces; tight ITs only where fit
   demands. Tolerance stack-up: worst-case (Σtol) for safety, RSS (√Σtol²) for
   realistic statistical assembly.
5. DFM pass (see manufacturing ref): draft, uniform walls, fillets, tool access.
6. Verify: hand calc → FEA for complex/critical → prototype/test.

## 9. Useful constants & conversions
g = 9.81 m/s². 1 MPa = 1 N/mm² = 145 psi. 1 ksi ≈ 6.895 MPa. Steel ρ≈7850 kg/m³,
Al≈2700, Ti≈4430. Steel E=200 GPa, Al=69, Ti=114. 1 N·m ≈ 8.85 in·lbf.
