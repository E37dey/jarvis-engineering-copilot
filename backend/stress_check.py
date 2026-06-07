"""
stress_check.py — Analytic (hand-calc) mechanical stress & safety-factor engine.

This is the first NUMERIC structural capability in JARVIS: given a load, a
material, and a cross-section, it computes the actual stress, deflection, and
safety factor against yield — the everyday "will it hold?" check an engineer
does before committing to full FEA. Closed-form mechanics-of-materials formulas
(Roark/Shigley), no solver, no dependencies beyond `math` + materials.py.

Conventions (consistent throughout):
  forces  N         lengths   mm        torque  N*mm
  stress  MPa (= N/mm^2)       E        MPa     deflection  mm

Scope: axial, cantilever bending (end load), simply-supported bending (center
load), torsion of round/tubular shafts, and Euler column buckling. Sections:
solid rectangle, solid circle, round tube. This covers the large majority of
quick design checks; non-standard sections / combined loading / dynamic loads
are out of scope (use FEA).
"""

import math
from materials import get_material, FDM_Z_KNOCKDOWN


# ── Section properties ──────────────────────────────────────────────────────
def section_properties(section, *, width_mm=None, height_mm=None,
                       diameter_mm=None, inner_diameter_mm=None):
    """Return {A, I, c, J} for the section (mm^2 / mm^4 / mm / mm^4).
    I and c are for bending about the strong/centroidal axis; for a rectangle,
    bending is assumed about the horizontal axis (load along `height_mm`).
    J (polar) is only defined for round sections; None otherwise.
    Raises ValueError on missing/invalid dimensions."""
    s = (section or "").lower()
    if s in ("rect", "rectangle", "rectangular", "box"):
        if not (width_mm and height_mm):
            raise ValueError("rectangle needs width_mm and height_mm")
        b, h = float(width_mm), float(height_mm)
        A = b * h
        I = b * h ** 3 / 12.0
        c = h / 2.0
        return {"A": A, "I": I, "c": c, "J": None}
    if s in ("circle", "round", "rod", "cylinder", "solid"):
        if not diameter_mm:
            raise ValueError("circle needs diameter_mm")
        d = float(diameter_mm)
        A = math.pi * d ** 2 / 4.0
        I = math.pi * d ** 4 / 64.0
        J = math.pi * d ** 4 / 32.0
        return {"A": A, "I": I, "c": d / 2.0, "J": J}
    if s in ("tube", "pipe", "hollow"):
        if not (diameter_mm and inner_diameter_mm):
            raise ValueError("tube needs diameter_mm (outer) and inner_diameter_mm")
        D, d = float(diameter_mm), float(inner_diameter_mm)
        if d >= D:
            raise ValueError("inner_diameter_mm must be smaller than diameter_mm")
        A = math.pi * (D ** 2 - d ** 2) / 4.0
        I = math.pi * (D ** 4 - d ** 4) / 64.0
        J = math.pi * (D ** 4 - d ** 4) / 32.0
        return {"A": A, "I": I, "c": D / 2.0, "J": J}
    raise ValueError(f"unknown section '{section}' (use rect / circle / tube)")


# ── Verdict policy (tunable) ────────────────────────────────────────────────
def _verdict(fos):
    """Map a safety factor to a verdict. Static-ductile rule of thumb: >=2 is
    comfortable, 1.5-2 acceptable-but-thin, <1.5 risky, <1 fails."""
    if fos is None:
        return "UNKNOWN"
    if fos >= 2.0:
        return "PASS"
    if fos >= 1.5:
        return "MARGINAL"
    if fos >= 1.0:
        return "RISKY"
    return "FAIL"


def _allowable(mat, printed):
    """Allowable (yield) stress in MPa, with optional FDM along-layer knockdown."""
    sy = mat.sy
    note = ""
    if printed and mat.fdm:
        sy = sy * FDM_Z_KNOCKDOWN
        note = (f"FDM knockdown applied: using {FDM_Z_KNOCKDOWN:.0%} of bulk yield "
                f"({mat.sy}->{sy:.0f} MPa) for layer-direction loading.")
    return sy, note


# ── Main entry ──────────────────────────────────────────────────────────────
def analyze(analysis, material, section="rect", *, force_n=None, torque_nmm=None,
            length_mm=None, width_mm=None, height_mm=None, diameter_mm=None,
            inner_diameter_mm=None, end_condition_K=1.0, printed=False):
    """Run one structural check and return a structured report.

    analysis: 'axial' | 'bending_cantilever' | 'bending_simply_supported'
              | 'torsion' | 'buckling'
    Returns a dict with applied stress, safety factor, deflection (where
    applicable), a PASS/MARGINAL/RISKY/FAIL verdict, and a recommendation.
    On bad input returns {'ok': False, 'error': ...} (never raises)."""
    try:
        mat = get_material(material)
        if mat is None:
            return {"ok": False, "error": f"unknown material '{material}'"}
        props = section_properties(section, width_mm=width_mm, height_mm=height_mm,
                                   diameter_mm=diameter_mm,
                                   inner_diameter_mm=inner_diameter_mm)
        A, I, c, J = props["A"], props["I"], props["c"], props["J"]
        a = (analysis or "").lower()
        sy, knock = _allowable(mat, printed)
        report = {"ok": True, "analysis": a, "material": mat.name,
                  "section": section, "allowable_MPa": round(sy, 2)}
        if knock:
            report["material_note"] = knock

        if a == "axial":
            if force_n is None:
                return {"ok": False, "error": "axial needs force_n"}
            sigma = abs(force_n) / A                      # MPa
            fos = sy / sigma if sigma else None
            report.update(applied_stress_MPa=round(sigma, 3),
                          safety_factor=round(fos, 2) if fos else None)

        elif a in ("bending_cantilever", "bending_simply_supported"):
            if force_n is None or length_mm is None:
                return {"ok": False, "error": "bending needs force_n and length_mm"}
            L = float(length_mm)
            if a == "bending_cantilever":
                M = abs(force_n) * L                       # N*mm, at the fixed end
                defl = abs(force_n) * L ** 3 / (3 * mat.E_MPa * I)
            else:
                M = abs(force_n) * L / 4.0                 # center load, max at mid-span
                defl = abs(force_n) * L ** 3 / (48 * mat.E_MPa * I)
            sigma = M * c / I                             # MPa
            fos = sy / sigma if sigma else None
            report.update(max_moment_Nmm=round(M, 1),
                          applied_stress_MPa=round(sigma, 3),
                          max_deflection_mm=round(defl, 4),
                          safety_factor=round(fos, 2) if fos else None)

        elif a == "torsion":
            if torque_nmm is None:
                return {"ok": False, "error": "torsion needs torque_nmm"}
            if not J:
                return {"ok": False, "error": "torsion requires a round 'circle' or 'tube' section"}
            tau = abs(torque_nmm) * c / J                 # MPa shear
            # Shear yield ~ 0.577 * tensile yield (von Mises / distortion energy).
            tau_allow = 0.577 * sy
            fos = tau_allow / tau if tau else None
            G = mat.E_MPa / (2 * (1 + mat.nu))
            twist_rad = (abs(torque_nmm) * float(length_mm) / (G * J)) if length_mm else None
            report.update(applied_shear_MPa=round(tau, 3),
                          allowable_shear_MPa=round(tau_allow, 2),
                          safety_factor=round(fos, 2) if fos else None)
            if twist_rad is not None:
                report["twist_deg"] = round(math.degrees(twist_rad), 3)

        elif a == "buckling":
            if force_n is None or length_mm is None:
                return {"ok": False, "error": "buckling needs force_n (axial compressive) and length_mm"}
            L = float(length_mm)
            Pcr = (math.pi ** 2 * mat.E_MPa * I) / (end_condition_K * L) ** 2  # N
            fos = Pcr / abs(force_n) if force_n else None
            report.update(critical_load_N=round(Pcr, 1),
                          applied_load_N=round(abs(force_n), 1),
                          end_condition_K=end_condition_K,
                          safety_factor=round(fos, 2) if fos else None)
            report["note"] = ("Euler buckling is elastic; also check that the "
                              "critical stress stays below yield for short columns.")
        else:
            return {"ok": False, "error": f"unknown analysis '{analysis}'"}

        fos = report.get("safety_factor")
        report["verdict"] = _verdict(fos)
        report["recommendation"] = _recommend(report["verdict"], a)
        report["section_properties"] = {"area_mm2": round(A, 2),
                                        "I_mm4": round(I, 1),
                                        "c_mm": round(c, 3)}
        return report
    except ValueError as e:
        return {"ok": False, "error": str(e)}
    except Exception as e:
        return {"ok": False, "error": f"stress analysis failed: {e}"}


def _recommend(verdict, analysis):
    if verdict == "PASS":
        return "Adequate margin. Safe for static loading as specified."
    if verdict == "MARGINAL":
        return ("Acceptable but thin (FoS 1.5-2). Increase the limiting dimension, "
                "pick a stronger material, or reduce the load if any uncertainty exists.")
    if verdict == "RISKY":
        return ("Low margin (FoS 1-1.5) — no safety reserve. Strengthen the section "
                "(for bending, height helps most: stress ~ 1/h^2, deflection ~ 1/h^3).")
    if verdict == "FAIL":
        return ("Will yield/fail under this load (FoS < 1). Substantially increase the "
                "section, change material, add ribs/gussets, or reduce the load.")
    return "Insufficient data to judge."
