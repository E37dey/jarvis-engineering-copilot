# Kinematics & Machine Mechanisms — Reference

Motion, linkages, and machine elements that create/transmit motion. Pairs with
mechanical_design (forces/sizing of the same elements) and FEA/dynamics.

## 1. Mobility (degrees of freedom of a mechanism)
- **Gruebler / Kutzbach (planar):** `M = 3(n − 1) − 2·j₁ − j₂`
  where n = links (incl. ground), j₁ = lower pairs (pin/slider, 1 DOF each),
  j₂ = higher pairs (cam/gear contact, 2 DOF). M=1 → single input drives a
  defined motion (most machines). M=0 → structure. M<0 → over-constrained.
- Spatial version: `M = 6(n−1) − Σ(6−fᵢ)`.
- A **4-bar linkage** (n=4, j₁=4) → M=1: the canonical mechanism.

## 2. Four-bar linkages & Grashof
- **Grashof condition:** if `s + l ≤ p + q` (shortest+longest ≤ other two), at
  least one link fully rotates (crank). Type depends on which link is ground:
  crank-rocker, double-crank (drag-link), double-rocker.
- Non-Grashof → all links only rock (no full rotation).
- **Transmission angle** (between coupler and output link) should stay ~40–140°
  (ideally near 90°) for good force transmission; near 0/180° = toggle/lock
  (high force, used in clamps/presses; bad for smooth drive).
- **Slider-crank** = 4-bar with a slider (engines, pumps, presses).
- **Dead/toggle positions:** mechanisms lock or change branch — use deliberately
  (toggle clamp) or design around.

## 3. Cams
- Convert rotation → prescribed translation/oscillation via a profile + follower.
- **Motion programs** (rise-dwell-fall): choose to control velocity/accel/jerk.
  Avoid constant-velocity (infinite accel at ends → shock); prefer **cycloidal**
  (zero accel at ends, smooth) or modified trapezoidal for high speed; simple
  harmonic is a middle ground.
- Pressure angle < ~30° (translating follower) for low side thrust; bigger base
  circle lowers pressure angle. Roller followers reduce wear.

## 4. Gears
- **Spur** (parallel shafts, simple, noisy at speed), **helical** (parallel/
  crossed, quiet, axial thrust), **bevel** (intersecting shafts), **worm** (high
  ratio, right-angle, can self-lock, low efficiency), **rack & pinion** (rotary↔
  linear), **planetary** (compact high ratio, coaxial).
- **Ratio** = N_out/N_in (teeth) = ω_in/ω_out; torque scales inversely with speed
  (× efficiency). **Module m** (mm) sets tooth size: pitch dia `d = m·N`; mating
  gears share module & pressure angle (commonly 20°).
- **Gear trains:** simple train ratio = product of (driven/driver). Planetary:
  use the `(ω_sun − ω_carrier)/(ω_ring − ω_carrier) = −N_ring/N_sun` relation.
- **Backlash** needed for lubrication/thermal but hurts positioning; preload/anti-
  backlash gears for precision.
- Check tooth **bending** (root) and **surface contact/pitting** (AGMA/Lewis) —
  see mechanical_design; align and lubricate.

## 5. Other motion elements
- **Belts/pulleys:** ratio by pulley dia; timing belts = no slip/sync; V-belts =
  friction, some slip, compliant/quiet.
- **Chains/sprockets:** positive drive, high torque, needs lubrication/tension.
- **Lead/ball screws:** rotary→linear; lead = travel/rev; ball screw efficient &
  backdrivable, ACME cheaper/can self-lock. Linear speed = rpm × lead.
- **Linkage vs cam vs gear:** linkage for simple repeatable paths/force; cam for
  arbitrary precise timed motion; gears for continuous ratio/torque.

## 6. Kinematic analysis essentials
- **Position → velocity → acceleration** by differentiation (graphical, vector
  loop, or instant-center methods). Accel matters: inertial force `F = ma`,
  torque `T = Iα` size the actuator and stress the parts at speed.
- **Instant center of rotation** locates velocity directions; useful for linkage
  analysis and to find toggle points.
- **Balancing** rotating/reciprocating masses reduces vibration (engines,
  high-speed cams) — add counterweights; check critical speeds.

## 7. Design rules of thumb
- Aim for mechanism M=1 (one motor, defined motion); avoid accidental
  over-constraint (binding) — use exact-constraint thinking.
- Keep transmission/pressure angles healthy (away from toggle) for smooth force.
- Smooth the motion program (cycloidal) at speed to kill jerk/shock/noise.
- Minimize backlash where positioning matters; allow it where thermal/lube needs.
- Account for inertia at speed — static sizing is not enough for fast machines.
