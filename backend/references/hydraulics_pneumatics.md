# Hydraulics & Pneumatics (Fluid Power) — Reference

Sizing and circuit design for fluid-power actuators and systems. Hydraulics =
incompressible oil, high force/precision; pneumatics = compressible air, fast/
clean/lower force. Pairs with fluid mechanics (flow/losses) and mechanical_design
(loads). Common units: pressure bar/MPa/psi, flow L/min, force N.

## 1. Fundamentals
- **Pascal's law:** pressure acts equally in all directions; `F = p·A`.
- **Cylinder force:** extend `F = p·A_bore`, retract `F = p·(A_bore − A_rod)`
  (rod side has less area → less force, faster). `A = πd²/4`.
- **Cylinder speed:** `v = Q/A` (flow ÷ piston area). Retract is faster (smaller
  annulus area) for the same flow.
- **Flow continuity:** `Q = A·v`; `Q (L/min) = A(cm²)·v(cm/s)·0.06`.
- **Hydraulic power:** `P (kW) = p(bar)·Q(L/min)/600`. Pump shaft power = that ÷ η.
- **Air consumption (pneumatic):** scales with cylinder volume × cycles ×
  (abs pressure ratio); size compressor for peak demand + margin.

## 2. Components
- **Pumps (hydraulic):** gear (cheap, robust, fixed disp.), vane, piston
  (high pressure, variable displacement, efficient). Displacement (cc/rev) ×
  rpm = flow.
- **Compressor (pneumatic):** piston/screw; with receiver tank, dryer, FRL
  (filter-regulator-lubricator) at point of use.
- **Actuators:** cylinders (single/double-acting), rotary actuators, hydraulic
  motors. Rodless cylinders for long stroke.
- **Valves:** directional (e.g. 4/3, 4/2 — ways/positions) to route flow;
  pressure-relief (sets max system pressure — safety, always present in
  hydraulics), pressure-reducing, check (one-way), flow-control (meter speed),
  proportional/servo (precise electronic control).
- **Accumulator (hydraulic):** stores energy / absorbs shock / holds pressure.

## 3. Circuit design basics
- **Meter-in vs meter-out** flow control: meter-out (restrict exhaust) controls
  overrunning loads better; meter-in for resistive loads.
- **Relief valve** sets system pressure ceiling (hydraulics) — mandatory safety.
  Pneumatics regulate supply pressure.
- **Regen circuit** routes rod-side oil back to bore side for faster extend at
  lower force.
- Sequence/pressure-sequence valves for ordered actuation; pilot-operated checks
  to hold loads safely.

## 4. Sizing workflow
1. **Force needed** → choose bore from `A = F/p` at working pressure (hydraulics
   typically 70–250 bar; pneumatics 6–10 bar → much bigger bore for same force).
2. **Stroke** from motion; pick rod size for buckling (long stroke = stop-tube /
   bigger rod; Euler buckling of the rod governs).
3. **Speed** → required flow `Q = A·v`; size pump/compressor + valve Cv and line
   bore for that flow at acceptable pressure drop.
4. **Pressure drop**: size hoses/valves so losses (∝ Q², see fluid ref) stay
   small; oversize return lines (low pressure).
5. **Power & heat:** P = pQ; inefficiency becomes heat → size reservoir/cooler
   (hydraulics run hot; keep oil ~40–60 °C).

## 5. Hydraulics vs pneumatics — choose
| | Hydraulics | Pneumatics |
|--|-----------|------------|
| Force | very high (oil ~200 bar) | modest (air ~7 bar) |
| Precision/stiffness | high (incompressible) | low (springy, compressible) |
| Speed | moderate | fast |
| Cleanliness | leaks oil | clean, exhaust to air |
| Energy efficiency | better at high force | lossy (compression heat) |
| Cost/complexity | higher (pump, cooler, filtration) | lower, simple |
| Use | presses, heavy machinery, precise high-force | clamps, simple actuation, automation, food/clean |

## 6. Design & safety rules of thumb
- Always include a relief valve (hydraulic) / pressure regulator + relief (pneu).
- Account for **rod-side area** when computing retract force/speed (common error).
- Cleanliness is everything in hydraulics — filtration & contamination control
  drive reliability.
- Pneumatic cylinders are **not stiff** — don't use for precise positioning under
  varying load without external stops/feedback.
- Check rod **buckling** for long-stroke cylinders; mind side loads (use guides).
- Provide a way to safely **hold and release** loads (pilot checks, brakes) — a
  burst hose should not drop the load.
