# Generative Design & Topology Optimization — Engineering Reference

Theory + practical rules for computationally generated, load-following structures.
JARVIS implements this via `generate_design` (SIMP topology optimization in
`topopt.py`, optional gyroid-lattice infill). Use this reference to set up a sound
problem, choose parameters, and interpret/finish the result. Ties to:
mechanical_design (loads/stress), manufacturing_processes (DFM/AM), and
engineering_materials (material choice, anisotropy, fatigue).

## 1. What it is — and what it is NOT
- **Topology optimization (TO):** given a design space, supports, loads, and a
  material budget, an algorithm distributes material to optimize an objective
  (usually minimum compliance = maximum stiffness) subject to a volume
  constraint. Output = an organic, load-path-following shape.
- **"Generative design" (industry term):** TO + automation — often explores
  *many* candidate solutions across load cases, materials, and manufacturing
  methods, then ranks them. CAD-vendor "generative design" ≈ multi-outcome TO.
- **NOT** parametric/sizing optimization (tuning a few dimensions) and NOT
  shape/morphing optimization (moving a fixed boundary). TO changes the
  *topology* — number of holes/members can change.

## 2. When to use it (and when not to)
Use when: weight is critical (aerospace, motorsport, robotics arms), load paths
are non-obvious, you have real boundary conditions, and you can manufacture
organic shapes (metal/polymer AM, or casting). Strong with AM because complex
geometry is "free".
Avoid / prefer conventional design when: loads are uncertain or change,
geometry must be machinable/moldable with simple tooling, the part is
manufacturing-constrained more than mass-constrained, or a standard
beam/rib/gusset already meets the target. TO results almost always need
interpretation + re-CAD for production.

## 3. The math (condensed)
- **Density method (SIMP)** — the workhorse, used by `topopt.py`. Each element
  gets a density variable xₑ ∈ [0,1]. Stiffness is penalized:
  `E(xₑ) = Emin + xₑ^p · (E0 − Emin)`, penalization **p = 3** typical. p>1 pushes
  densities toward 0/1 (discourages "gray" intermediate material).
  - Objective: minimize compliance `c = Uᵀ K U` (= maximize stiffness).
  - Constraint: `Σ xₑ vₑ ≤ volfrac · V` (keep only the allowed material fraction).
  - Solve FE `K U = F`, compute sensitivities `∂c/∂xₑ`, update densities
    (Optimality Criteria or MMA), repeat to convergence.
- **Density/sensitivity filter (radius rmin):** mandatory — without it you get
  mesh-dependent results and *checkerboarding*. rmin ≳ 1.5–3× element size sets
  the minimum feature size and ensures a manufacturable, mesh-independent shape.
- **Other methods:** BESO/ESO (discrete add/remove), **level-set** (smooth
  evolving boundary, clean surfaces), **homogenization** (lattice/microstructure).
  SIMP is the most general and robust default.

## 4. Problem setup — the inputs that decide everything
1. **Design vs non-design space:** mark regions that MUST stay (bolt bosses,
   bearing seats, mating faces) as solid/keep-out; optimize the rest.
2. **Supports (fixed DOF):** where the part is anchored. In `generate_design`,
   `fixed_face` (e.g. x0).
3. **Loads:** magnitude, direction, location, and **all load cases** (a part
   optimized for one load can be weak in another). `load_face` + `load_direction`.
   Include the worst real combination; add gravity/preload if relevant.
4. **Objective + constraint:** min compliance @ a target `material_fraction`
   (volfrac). Lower volfrac = lighter & more skeletal; 0.15 very light, 0.3
   default, 0.5 conservative.
5. **Manufacturing constraints (critical):** overhang/self-support angle for AM,
   min member size (= filter radius), symmetry, extrusion/casting draw direction.
   Bake these in *before* optimizing — retrofitting is painful.

## 5. Parameter cheat-sheet (for `generate_design` / SIMP)
| Param | Meaning | Typical | Effect |
|-------|---------|---------|--------|
| `material_fraction` (volfrac) | fraction kept | 0.15–0.5 (0.3) | lower → lighter, more slender members, more flexible |
| penalization p | gray-material penalty | 3 | higher → crisper 0/1 but can trap local minima |
| filter radius rmin | min feature size | 1.5–3× elem | larger → thicker members, smoother, more printable |
| resolution (mesh) | element count | as compute allows | finer → more detail but slower (cost ∝ DOF) |
| iterations | OC/MMA steps | 30–100 | until density change < tol |
| `lattice_infill` | gyroid inside envelope | on/off | trades solid for tunable-stiffness lattice |

## 6. Lattices & infill (JARVIS gyroid)
- **TPMS lattices** (gyroid, Schwarz-P, diamond) and strut lattices give
  tunable stiffness/density, energy absorption, large surface area (heat
  exchange, bone-ingrowth implants). Relative density ↔ relative stiffness via
  Gibson–Ashby `E*/Es ≈ C·(ρ*/ρs)ⁿ` (n≈1 stretch-dominated, n≈2 bending-dominated).
- Gyroid: smooth, self-supporting (great for AM), no stress-concentrating nodes,
  isotropic-ish. Use to infill a TO envelope for further weight saving or to make
  a functional graded part (dense where stressed, light elsewhere).
- Pure lattice ≠ optimal load path; **TO for the macro shape + lattice for
  infill** is often the best combo.

## 7. Failure & validation — TO results lie if unchecked
- TO default optimizes **stiffness (compliance), not strength**. The result can
  still have stress concentrations, thin members that **buckle**, or poor
  **fatigue** life. ALWAYS:
  1. Re-mesh the interpreted/smoothed geometry and run a **verification FEA**
     (stress, not just displacement) at the real load cases + FoS.
  2. Check **buckling** of slender members (Euler) and **fatigue** at
     re-entrant/organic junctions (add fillets — TO produces sharp valleys).
  3. Confirm manufacturability (AM supports, min wall, anisotropy: orient so
     principal load is in-plane — see manufacturing/materials refs).
- Single-load-case TO is brittle to off-axis loads — verify robustness.

## 8. Workflow (recommended)
1. Define design space, keep-out regions, supports, **all** load cases, FoS.
2. Pick material (AM-printable? metal vs polymer — see materials ref).
3. Run TO at a target volfrac with manufacturing constraints + filter radius.
   (Sweep volfrac 0.2/0.3/0.4 to see the mass–stiffness trade.)
4. Optionally gyroid-infill the envelope for further mass reduction.
5. **Interpret → re-CAD** into a clean, filleted, manufacturable B-rep (raw TO
   mesh is rarely production-ready).
6. **Verification FEA** (stress + buckling + fatigue) at FoS; iterate.
7. DFM check + print/manufacture + physical test.

## 9. Quick rules of thumb
- Stiffness-driven, weight-critical, AM/casting-friendly → TO is a strong fit.
- Lower volfrac saves mass but invites buckling/fatigue — verify, don't trust the
  pretty shape.
- Always fillet TO junctions and run a stress (not just compliance) check.
- Symmetry constraints give cleaner, more trustworthy, easier-to-inspect parts.
- TO sets the *load path*; you still own materials, joints, tolerances (GD&T),
  and the verification.
