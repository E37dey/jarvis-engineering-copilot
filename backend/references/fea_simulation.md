# Finite Element Analysis (FEA) — Principles & Practice Reference

How to set up, run, and *trust* a simulation. FEA approximates a continuum by
discrete elements solving `[K]{u} = {F}`. Garbage in → confident garbage out, so
the discipline is in BCs, meshing, and validation. Pairs with mechanical_design
(loads/theory), generative_design (verification), thermodynamics (thermal FEA).

## 1. Analysis types — pick the right one
| Type | Solves | Use for |
|------|--------|---------|
| Linear static | small deflection, linear-elastic, static load | most strength/stiffness checks |
| Nonlinear static | large deflection / contact / plasticity / hyperelastic | snap-fits, gaskets, crush, metal forming |
| Modal | natural frequencies & mode shapes | resonance avoidance, NVH |
| Harmonic / frequency response | steady vibration at frequencies | rotating machinery, mounts |
| Transient dynamic | time-varying load, impact | drop, crash (explicit) |
| Buckling (eigenvalue) | critical load factor | slender/thin compression members |
| Thermal (steady/transient) | temperature field | heat sinks, thermal stress (coupled) |
| Fatigue (post-processing) | life from stress/strain history | cyclic-loaded parts |
| CFD | fluid flow/heat | cooling, aero, ducts (separate solver) |

## 2. The workflow (and where errors hide)
1. **Idealize:** simplify geometry — defeature tiny fillets/holes/logos that don't
   affect load path (but KEEP stress-relevant fillets), use symmetry, reduce 3-D
   to shell (thin walls) or beam (slender) where valid. This is the biggest
   speed/accuracy lever.
2. **Material model:** E, ν, ρ minimum; yield/plastic curve for nonlinear; CTE/k
   for thermal. Use real, T-correct properties.
3. **Mesh:** element type + size (see §3).
4. **Boundary conditions** (the #1 source of wrong answers):
   - Constrain exactly the real DOF — no more (over-constraint = artificially
     stiff, fake stress), no less (rigid-body motion = solver fails / pivots).
   - Apply loads as they really act (pressure vs point — a point load gives a
     fake stress singularity); use remote loads/couplings for bolts/bearings.
   - Use symmetry BCs only when geometry **and** load **and** restraint are
     symmetric (modal symmetry misses anti-symmetric modes).
5. **Solve**, then **interpret**: check reactions = applied loads (equilibrium),
   look at deformed shape (does it move sensibly?), then stress.
6. **Verify & validate** (see §5).

## 3. Meshing
- **Element types:** tet (auto, complex solids — use 2nd-order/quadratic tets,
  never linear tets for stress — they're too stiff), hex/brick (accurate,
  efficient, harder to generate), shell (thin walls, t « other dims), beam
  (L » section). Quadratic (mid-side node) elements >> linear for bending/stress.
- **Mesh density:** fine where gradients are high (fillets, holes, contacts,
  load points), coarse elsewhere. Use local refinement / curvature-based sizing.
- **Quality:** watch aspect ratio, skew, Jacobian; avoid 1-element-through-
  thickness in bending.
- **Stress singularities:** sharp re-entrant corners and point loads give stress
  that **rises without bound as you refine** — never report peak stress at a
  sharp corner; add the real fillet or use a nominal/structural stress.

## 4. Convergence — the non-negotiable check
- **Mesh convergence study:** refine the mesh 2–3× in the region of interest;
  the result (peak stress / deflection) should change <~5% between refinements.
  If it keeps climbing → singularity or under-resolved feature.
- Report a *converged* quantity, not a one-mesh number.

## 5. Validation & sanity (don't trust a pretty plot)
- **Hand-calc first:** estimate with beam/stress formulas (mechanical_design ref)
  — FEA should land in the same ballpark; an order-of-magnitude miss = setup bug.
- Check **reaction forces** sum to applied loads; check **units** (the classic
  N/mm/MPa vs N/m/Pa mistake).
- Compare deflection to expectation; verify supports aren't carrying load they
  shouldn't.
- Apply the right **Factor of Safety** to *converged, non-singular* stress vs
  yield (ductile) or ultimate (brittle). Add fatigue check for cyclic loads.
- Remember linear static assumes small strain & no yielding — if stress > yield,
  the linear result is invalid where it matters → go nonlinear.

## 6. Rules of thumb
- "FEA is a hypothesis test, not an oracle." Predict the answer, then check it.
- Most failures trace to BCs and singularities, not the solver.
- Quadratic tets + mesh convergence + a hand-calc cross-check catches ~90% of
  mistakes.
- For weight/stiffness exploration use it qualitatively; for sign-off use
  converged stress + FoS + (if cyclic) fatigue + physical test on critical parts.
