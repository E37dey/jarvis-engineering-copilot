# Tolerance Stack-Up Analysis — Reference

How individual tolerances accumulate across an assembly and how to guarantee fit/
function. Pairs with the ASME Y14.5 GD&T reference (where the tolerances come
from) and mechanical_design (fits). The goal: predict the gap/interference at the
worst (or statistically likely) combination and assign tolerances that make the
assembly work without over-tightening (cost).

## 1. Define the loop
- A **stack** is a 1-D chain of dimensions from a start face to an end feature
  (the "gap" or critical clearance). Assign each contributor a **+** (increases
  the gap) or **−** (closes it) sign as you traverse the loop.
- Nominal gap = Σ(±nominal). Each contributor adds variation = its tolerance.
- Pick ONE direction/axis per stack; do separate stacks for each axis.

## 2. The three analysis methods
**(a) Worst-Case (WC) — arithmetic**
- `Gap_tol = Σ |tᵢ|` (sum of all the half-tolerances / bilateral tols).
- Guarantees 100% of assemblies fit even at all-extremes. **Conservative** →
  forces tight (expensive) component tolerances, especially with many parts.
- Use for: safety-critical, few parts, no inspection/sorting, must-never-fail.

**(b) Statistical RSS (Root-Sum-Square)**
- `Gap_tol = √(Σ tᵢ²)` (assuming each tol = ±3σ, normal, independent, centered).
- Much tighter prediction than WC because extremes rarely coincide → allows
  looser/cheaper component tolerances. Small fraction (~0.27% at ±3σ) may fall
  out — acceptable for most high-volume assembly.
- Adjust with a **safety factor** (e.g. 1.5) or use the correct Cp/Cpk and σ if
  processes aren't centered/±3σ.

**(c) Monte Carlo / simulation**
- Sample each dimension from its real distribution (incl. skew, drift, GD&T
  bonus), assemble thousands of virtual parts, read the gap distribution. Best
  for non-linear stacks, GD&T with bonus tolerance, and realistic (non-normal)
  process data.

> Rule of thumb: WC for ≤3–4 critical contributors or no-fail joints; RSS/MC for
> many contributors or high volume. WC tol grows linearly with N; RSS grows with √N
> — the difference explodes as parts add up.

## 3. GD&T contributions to a stack
- **Size tolerance:** ± the limits of size.
- **Position tolerance:** the zone (radial = tol/2 each side) adds to the stack;
  at MMC, **bonus tolerance** (departure from MMC) *adds* available position tol
  → in WC use the worst (MMC, no bonus); in MC model the bonus.
- **Datum shift:** when a datum feature of size is referenced at MMB, the part can
  shift within the clearance — adds to the stack; include it.
- **Orientation/profile:** the zone width contributes where it affects the loop
  direction.
- **Virtual Condition (VC)** boundaries (MMC ± geo tol) are what actually mate —
  for assembly/clearance stacks, stack VCs, not just sizes.
- Convert all GD&T to equal-bilateral (`±`) equivalents about a mean before
  summing.

## 4. Workflow
1. Identify the **critical gap/clearance** (the requirement: e.g. ≥0.1 mm
   clearance, or press fit, or flush ±0.2).
2. Build the dimension **loop** start→end; assign +/− signs.
3. List each contributor's nominal + tolerance (size, position, datum shift,
   VC, even form where relevant); convert to ± about a mean.
4. Compute nominal gap; compute variation by **WC** and **RSS** (and MC if
   complex).
5. Compare to the requirement. If it fails: loosen where cheap, tighten the
   few high-leverage contributors, reduce part count in the loop, change the
   datum scheme, or add adjustment/shims.
6. Document assumptions (±3σ? centered? independent?).

## 5. Design levers (cheaper than tightening tolerances)
- **Fewer parts in the loop** — each part adds variation; integrate features.
- **Better datum scheme** — locate critical features from the same datum
  (baseline) to avoid accumulation through a chain.
- **Direct dimensioning** of the critical relationship (least tol between the two
  features that matter) instead of a chain.
- **Use position@MMC** on fastener patterns to harvest bonus tolerance (free
  assembly margin).
- **Adjustment**: slots, shims, set screws, compliant features absorb stack-up.
- **Tighten only the high-leverage contributors** (sensitivity = ∂gap/∂dim;
  in a simple 1-D stack each is ±1, but angles/levers amplify — a tol on a short
  arm rotated into a long one is magnified).

## 6. Pitfalls
- Forgetting **datum shift** and **bonus tolerance** (under- or over-estimates).
- Mixing axes in one stack.
- Assuming RSS validity when processes aren't ±3σ/centered/independent (drift,
  shared tooling, temperature correlate dimensions).
- Stacking nominal sizes instead of **mating boundaries (VC)** for clearance.
- Ignoring temperature (CTE × ΔT × length) in precision/large or multi-material
  assemblies.
