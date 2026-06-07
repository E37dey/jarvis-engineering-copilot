# Thermodynamics, Heat Transfer & Fluid Mechanics — Reference

Working relations for thermal/fluid problems in mechanical design (cooling,
HVAC, pumps, ducts, heat sinks, thermal stress). SI units. Verify property
values (ρ, μ, k, cp) at the relevant temperature.

## 1. Thermodynamics basics
- **1st law (energy):** ΔU = Q − W (closed); for open/steady flow:
  `q − w = Δh + Δke + Δpe`. Power `Ẇ = ṁ·w`.
- **Ideal gas:** `pV = mRT` (R_air = 287 J/kg·K); `cp − cv = R`, `γ = cp/cv`
  (air 1.4). `cp_air ≈ 1005`, `cv ≈ 718 J/kg·K`.
- **2nd law / efficiency:** Carnot `η = 1 − Tc/Th` (T in K) — ceiling for any heat
  engine; real cycles lower. COP_refrigerator = Qc/W, COP_heatpump = Qh/W.
- **Sensible heat:** `Q = m·cp·ΔT`. **Latent:** `Q = m·hfg` (phase change).

## 2. Heat transfer — three modes
- **Conduction (Fourier):** `q = −k·A·dT/dx`; 1-D wall `Q = k·A·ΔT/L`.
  Thermal resistance `R_cond = L/(kA)`. k (W/m·K): Cu 400, Al 205, steel 50,
  stainless 16, water 0.6, plastics 0.2–0.3, air 0.026, insulation 0.04.
- **Convection (Newton):** `Q = h·A·ΔT`; `R_conv = 1/(hA)`. h (W/m²·K): natural
  air 5–25, forced air 25–250, forced water 100–15 000, boiling/condensing
  2 500–100 000.
- **Radiation:** `Q = ε·σ·A·(T₁⁴ − T₂⁴)`, σ = 5.67e-8, ε emissivity (polished
  metal ~0.05, oxidized/painted ~0.8). Matters at high T or in vacuum.
- **Series resistance network:** `Q = ΔT_total / ΣR`. Add conduction + convection
  + contact resistances in series; fins/parallel paths in parallel.
- **Fins / heat sinks:** add surface area; effectiveness drops as fin gets long/
  thin (fin parameter `m = √(hP/kA)`); use high-k material (Al/Cu), maximize hA.
- **Lumped transient** (Biot `Bi = hL/k < 0.1`): `T(t) = T∞ + (T0−T∞)e^(−t/τ)`,
  `τ = ρVcp/(hA)`.
- **Dimensionless groups:** Nusselt `Nu = hL/k` (from correlations), Prandtl
  `Pr = μcp/k`, Rayleigh (natural convection), Reynolds (forced).

## 3. Fluid mechanics
- **Continuity:** `ṁ = ρAV = const`; incompressible `A₁V₁ = A₂V₂`.
- **Bernoulli (ideal, along streamline):**
  `p + ½ρV² + ρgz = const`. Add head loss for real flow.
- **Reynolds number** `Re = ρVD/μ = VD/ν`. Pipe: laminar Re<2300, turbulent
  >4000. ν_air≈1.5e-5, ν_water≈1.0e-6 m²/s.
- **Pipe head loss (Darcy–Weisbach):** `h_f = f·(L/D)·V²/(2g)`. Laminar
  `f = 64/Re`; turbulent from Moody chart / Colebrook (depends on Re &
  roughness ε/D). Minor losses `h_m = K·V²/(2g)` (elbows, valves, entries).
- **Pump:** head `H`, flow `Q`; hydraulic power `P = ρgQH`; shaft power = P/η.
  Operating point = pump curve ∩ system curve. Watch **NPSH** to avoid cavitation.
- **Drag:** `F_D = ½ρV²·Cd·A`. Cd: sphere ~0.47, streamlined ~0.04, flat plate
  ~1.2, cylinder ~1.0. Lift `F_L = ½ρV²·Cl·A`.
- **Compressible:** Mach `Ma = V/a`, `a = √(γRT)`. >0.3 compressibility matters;
  choked flow at Ma=1 in a throat.

## 4. Design intuition / rules of thumb
- Cooling priority: maximize **h·A·ΔT** — more area (fins), more flow (forced),
  bigger ΔT, high-k spreader. Identify the dominant resistance and attack it.
- Thermal interface: contact resistance is real — use TIM (paste/pad), flatness,
  pressure. 
- Thermal expansion mismatch → stress (`σ = EαΔT` if constrained): allow growth
  (slots, gaps) or match CTE (see materials ref).
- Size ducts/pipes for acceptable velocity (air ducts ~5–10 m/s, water pipes
  ~1–3 m/s) to balance pressure drop vs size/noise.
- Insulate where R must be high; minimize path length & use high-k where you
  want to dump heat.
