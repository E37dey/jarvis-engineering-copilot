# JARVIS Engineering Knowledge Library — Index

A reference library giving JARVIS the working knowledge of a PhD-level mechanical
& materials engineer. These are distilled, decision-oriented references (rules +
selection logic + the *why*), not exhaustive textbooks. The CAD agent injects the
GD&T reference into its prompt; the conversational assistant can consult any of
these on demand.

| File | Domain | Use it for |
|------|--------|-----------|
| `asme_y14_5_2018_gdt.md` | GD&T (ASME Y14.5-2018) | datums, feature control frames, MMC/LMC/RMB, position/profile/runout, Rule #1 & #2, symbol proportions |
| `manufacturing_processes.md` | Manufacturing & DFM | process selection, achievable tolerance/finish, draft/wall/fillet rules, machining/casting/molding/sheet-metal/AM DFM, post-processing, cost drivers |
| `engineering_materials.md` | Materials science | metal/polymer/composite properties, heat treatment, Ashby selection indices, failure modes (fatigue/fracture/creep/buckling), FoS defaults |
| `mechanical_design.md` | Mechanical analysis | stress/bending/torsion/deflection formulas, section properties, buckling, ISO 286 fits, fasteners/joints, gears/bearings/springs, design process, stack-up |
| `engineering_drawing.md` | Drafting | projection, views, sections, line conventions, dimensioning practice, threads/holes, surface texture, title block, drawing checklist |
| `generative_design.md` | Generative design & topology optimization | SIMP/density method, volfrac/penalization/filter, load-case setup, lattices (gyroid/TPMS), manufacturing constraints, verification FEA, when to use — powers the `generate_design` tool |
| `thermodynamics_heat_fluid.md` | Thermo, heat transfer & fluids | 1st/2nd law, conduction/convection/radiation, resistance networks, fins, Bernoulli/Reynolds/pipe loss, pumps, drag, thermal stress, cooling sizing |
| `fea_simulation.md` | Finite element analysis | analysis types, idealization, meshing (quadratic tets/shells/beams), boundary conditions, mesh convergence, singularities, validation vs hand-calc |
| `welding_joining.md` | Welding & joining | MIG/TIG/stick/spot/laser, joint & weld types, fillet/groove sizing, HAZ/distortion/defects, weld symbols (AWS A2.4), brazing/soldering/adhesives |
| `hydraulics_pneumatics.md` | Fluid power | Pascal/cylinder force & speed, pumps/valves/actuators, circuits (meter-in/out, regen, relief), sizing, hydraulics vs pneumatics trade-off |
| `tolerance_stackup.md` | Tolerance stack-up | dimension loops, worst-case vs RSS vs Monte Carlo, GD&T bonus/datum-shift/VC contributions, design levers, pitfalls |
| `kinematics_mechanisms.md` | Kinematics & mechanisms | mobility (Gruebler), four-bar/Grashof/transmission angle, cams (motion programs), gears/trains/ratios, screws/belts/chains, inertia & balancing |

## Coverage map (the engineer's mental model)
- **Define** — loads, requirements, factor of safety  → mechanical_design
- **Material** — properties, selection, treatment, failure → engineering_materials
- **Geometry/size** — formulas, fits, machine elements → mechanical_design
- **Tolerance/communicate** — GD&T, drafting → asme_y14_5_2018_gdt + engineering_drawing
- **Make** — process choice, DFM, finishing, cost → manufacturing_processes
- **Optimize/lightweight** — topology optimization, lattices, load-following structures → generative_design
- **Thermal/flow** — cooling, heat sinks, thermal stress, pumps, ducts, drag → thermodynamics_heat_fluid
- **Simulate** — FEA setup, meshing, BCs, convergence, validation → fea_simulation
- **Join** — welding, brazing, soldering, adhesives, weld symbols → welding_joining
- **Actuate (fluid power)** — cylinders, valves, circuits, sizing → hydraulics_pneumatics
- **Guarantee fit** — tolerance stack-up (WC / RSS / Monte Carlo) → tolerance_stackup
- **Create motion** — linkages, cams, gears, mechanisms → kinematics_mechanisms

## Sources
Distilled from ASME Y14.5-2018, ASME Y14.1/Y14.2/Y14.3/Y14.36, ISO 286 (limits &
fits), ISO 2768 (general tolerances), and standard mechanical / materials
engineering practice. Verify safety-critical values against primary datasheets
and current standards.
