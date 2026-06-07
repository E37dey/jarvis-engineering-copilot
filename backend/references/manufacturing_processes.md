# Manufacturing Processes — Engineering Reference

Process selection, capability, and Design-for-Manufacture (DFM) rules. Use to
choose a process, set realistic tolerances/finishes, and design parts that are
actually makable. "Capability" tolerances below are typical economic tolerances —
tighter is possible at rising cost.

## 1. Process families & when to use them
| Family | Processes | Best for | Typical qty | Material |
|--------|-----------|----------|-------------|----------|
| Machining (subtractive) | milling, turning, drilling, grinding, EDM | precise metal/plastic parts, prototypes→production | 1–10⁴ | metals, engineering plastics |
| Casting | sand, investment, die, gravity | complex metal shapes, near-net | 10²–10⁶ | Al, Fe, steel, Zn, Mg |
| Forming/Deformation | forging, rolling, extrusion, sheet bending, stamping, deep draw | high-strength parts, sheet/profile | 10³–10⁶ | ductile metals |
| Molding (polymer) | injection, blow, rotational, compression | high-volume plastic parts | 10⁴–10⁷ | thermoplastics, thermosets |
| Additive (AM) | FDM/FFF, SLA/DLP, SLS, MJF, DMLS/SLM, binder jet | complex geometry, low qty, lattices, no tooling | 1–10³ | polymers, metals |
| Joining | welding, brazing, soldering, adhesive, fastening | assemblies | any | most |

## 2. Achievable tolerance & surface finish (economic, typical)
| Process | Linear tol (mm) | Surface Ra (µm) |
|---------|-----------------|------------------|
| Sand casting | ±0.8–1.5 | 6.3–25 |
| Investment casting | ±0.1–0.5 | 1.6–3.2 |
| Die casting | ±0.05–0.2 | 0.8–1.6 |
| Forging | ±0.3–1.0 | 3.2–12.5 |
| Sheet bending | ±0.1–0.5 (angle ±1°) | as material |
| Milling/Turning | ±0.025–0.1 | 0.4–3.2 |
| Grinding | ±0.002–0.01 | 0.1–0.8 |
| EDM (wire/sinker) | ±0.005–0.02 | 0.2–1.6 |
| Injection molding | ±0.05–0.2 (±0.1 typ.) | 0.4–1.6 |
| FDM | ±0.2–0.5 (±0.5 typ.) | 6–25 (layer lines) |
| SLA/DLP | ±0.05–0.15 | 1–6 |
| SLS / MJF | ±0.1–0.3 | 6–15 |
| DMLS/SLM (metal AM) | ±0.1–0.3 (post-machine critical) | 5–20 as-built |
> Rule: ISO 2768-m "general tolerances" (linear ±0.1–0.3 mid-range, angular ±1°)
> covers most machined/molded parts; call out only the critical tighter ones.

## 3. DFM rules by process
**Machining (mill/turn)**
- Avoid deep narrow pockets: keep depth ≤ 4× tool dia; internal corners need a
  radius ≥ tool radius (no perfectly sharp internal corners).
- Standard drill diameters; blind-hole bottom is conical (118°), not flat.
- Min wall ≈ 0.5–0.8 mm metal, ≥1 mm plastic; thin walls chatter/distort.
- Add machining datums/clamping faces; tolerate one direction tightly, not all.
- Threads: prefer standard taps; chamfer thread entries; thread depth ≤ 3× dia.

**Casting / molding (draft is mandatory)**
- **Draft angle** 1–3° on all faces parallel to pull direction (≥0.5° die cast,
  1–2° injection, 3°+ sand).
- **Uniform wall thickness** — thick sections cause sink, voids, hot tears. Core
  out heavy sections; use ribs (rib thickness ≈ 0.5–0.6× wall) instead of bulk.
- Generous fillets at all junctions (radius ≈ 0.5× wall); avoid sharp internal
  corners (stress + filling). 
- Injection: gate into thick→thin; balance flow; bosses ≤ 2.5× wall, support
  with gussets; coring/side-actions add tooling cost.

**Sheet metal**
- Min bend radius ≥ material thickness (more for hard/thick); bend relief slots
  at the ends of partial bends.
- Hole/slot ≥ 1.5–2× thickness from a bend; min flange ≥ 4× thickness.
- Account for **bend allowance / K-factor** (~0.33–0.45) in flat patterns.

**Additive — FDM/FFF** (most relevant to JARVIS 3D-print workflow)
- Min wall ≈ 1.2 mm (3 perimeters @0.4 mm nozzle); avoid <0.8 mm.
- Overhang limit ~45° from vertical; design chamfers instead of horizontal
  overhangs; bridges ≤ ~10 mm unsupported.
- Anisotropy: layer-line (Z) strength is 30–60% of in-plane — orient so principal
  load is in-plane (XY); add fillets/gussets at re-entrant corners.
- Hole shrinkage: drilled/modeled holes print ~0.1–0.4 mm undersize; add
  clearance or model oversize. Elephant-foot: add 0.4–0.6 mm bottom chamfer.
- Fits (FDM): free/clearance ~0.4 mm gap; sliding ~0.25 mm; press ~0.1 mm.

**Additive — metal (DMLS/SLM)**
- Support overhangs <45°; design self-supporting angles; residual stress →
  stress-relieve before removing from plate; machine critical/sealing faces.

## 4. Post-processing & surface treatment
- **Heat treatment** (see materials ref): anneal (soften), normalize, quench +
  temper (harden steel), age/precipitation-harden (Al 6061-T6, 7075, Ti, PH steel).
- **Surface hardening:** carburizing, nitriding, induction — hard case, tough core.
- **Coatings:** anodize (Al, hard/decorative), black oxide, zinc/electroplate
  (corrosion), powder coat, passivation (stainless), PVD (tools).
- **Finishing:** bead/sand blast, tumbling, polishing, vibratory deburr.

## 5. Cost drivers (estimating intuition)
Tooling amortization (molds/dies dominate low-volume unit cost) · cycle time ·
machine class · tolerance tightness (each tightened tol class ↑ cost
non-linearly) · surface-finish spec · setups/fixturing · material removal volume
(machining) · support volume + post-processing (AM) · secondary ops.
> Cross-over heuristic: AM/machining win below ~10²–10³ parts; molding/casting/
> stamping win above, once tooling is amortized.
