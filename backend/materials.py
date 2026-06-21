"""
materials.py — Engineering material properties database for JARVIS.

A small, dependency-free, queryable database of the properties needed for
mechanical analysis (stress, deflection, buckling, mass). Distilled from
references/engineering_materials.md and standard datasheets. This is the
"keystone" that feeds the stress engine, mass properties, and cost estimates —
turning the prose materials reference into computed numbers.

Values are typical/nominal. Verify safety-critical designs against the actual
supplier datasheet and heat-treatment condition.

Units:
  E   — Young's modulus, GPa
  sy  — yield strength, MPa
  su  — ultimate tensile strength, MPa
  rho — density, g/cm^3
  nu  — Poisson's ratio (dimensionless)
  fdm — True if this is a typical FDM 3D-printing polymer (anisotropic: printed
        strength is direction-dependent and well below the bulk value).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Material:
    name: str
    E: float       # GPa
    sy: float      # MPa  (yield)
    su: float      # MPa  (ultimate)
    rho: float     # g/cm^3
    nu: float      # Poisson's ratio
    fdm: bool = False
    note: str = ""

    @property
    def E_MPa(self) -> float:
        """Young's modulus in MPa (N/mm^2) — the working unit for stress math."""
        return self.E * 1000.0


# Canonical database. Keys are lowercase canonical names; ALIASES map common
# spellings/grades onto them.
MATERIALS = {
    "mild_steel":      Material("Mild steel (1018)",       200, 350, 420, 7.85, 0.29),
    "stainless_304":   Material("Stainless steel 304",     193, 215, 505, 8.00, 0.29),
    "stainless_316":   Material("Stainless steel 316",     193, 290, 580, 8.00, 0.29),
    "alloy_steel_4140":Material("Alloy steel 4140 (QT)",   205, 655, 1020,7.85, 0.29),
    "aluminum_6061":   Material("Aluminum 6061-T6",         69, 276, 310, 2.70, 0.33),
    "aluminum_7075":   Material("Aluminum 7075-T6",         71, 503, 572, 2.81, 0.33),
    "titanium_ti64":   Material("Titanium Ti-6Al-4V",      114, 880, 950, 4.43, 0.34),
    "brass":           Material("Brass (C360)",            100, 200, 360, 8.50, 0.34),
    "abs":             Material("ABS",                      2.3,  40,  44, 1.04, 0.35, fdm=True,
                                note="FDM ABS: ~50-70% of bulk strength along Z (layer adhesion)."),
    "pla":             Material("PLA",                      3.5,  50,  55, 1.24, 0.36, fdm=True,
                                note="FDM PLA: stiff but brittle; weak along layer lines (Z)."),
    "petg":            Material("PETG",                     2.0,  50,  53, 1.27, 0.40, fdm=True,
                                note="FDM PETG: tougher than PLA, good layer adhesion."),
    "nylon_pa12":      Material("Nylon (PA12)",            1.7,  48,  50, 1.01, 0.39, fdm=True,
                                note="FDM Nylon: tough/ductile, hygroscopic."),
    "polycarbonate":   Material("Polycarbonate (PC)",      2.3,  62,  66, 1.20, 0.37, fdm=True,
                                note="FDM PC: high temp/impact, needs hot chamber."),
}

ALIASES = {
    "steel": "mild_steel", "1018": "mild_steel", "carbon steel": "mild_steel",
    "stainless": "stainless_304", "ss304": "stainless_304", "304": "stainless_304",
    "ss316": "stainless_316", "316": "stainless_316",
    "4140": "alloy_steel_4140", "alloy steel": "alloy_steel_4140",
    "aluminum": "aluminum_6061", "aluminium": "aluminum_6061", "al": "aluminum_6061",
    "6061": "aluminum_6061", "7075": "aluminum_7075",
    "titanium": "titanium_ti64", "ti": "titanium_ti64", "ti64": "titanium_ti64",
    "pc": "polycarbonate", "nylon": "nylon_pa12", "pa12": "nylon_pa12",
}

# FDM along-layer (Z) strength knockdown — printed parts fail at the layer bond
# well below bulk. Applied when the caller asks for a printed-part check.
FDM_Z_KNOCKDOWN = 0.5


def get_material(name: str):
    """Resolve a material by canonical name, alias, or fuzzy substring match.
    Returns a Material, or None if nothing matches."""
    if not name:
        return None
    key = name.strip().lower()
    if key in MATERIALS:
        return MATERIALS[key]
    if key in ALIASES:
        return MATERIALS[ALIASES[key]]
    # substring against canonical keys and display names
    for k, m in MATERIALS.items():
        if key in k or key in m.name.lower():
            return m
    # Token-level alias match: an alias must be a WHOLE word in the input (or the
    # input a substring of the alias). Avoids short aliases like 'al'/'ti' falsely
    # matching as substrings of unrelated words and returning the wrong material
    # into a safety-critical stress calc.
    tokens = set(key.replace("-", " ").replace("_", " ").split())
    for alias, k in ALIASES.items():
        if alias in tokens or key in alias:
            return MATERIALS[k]
    return None


def list_materials():
    """Return [(key, display_name)] for every material, for menus/prompts."""
    return [(k, m.name) for k, m in MATERIALS.items()]


def mass_grams(volume_mm3, material_name):
    """Mass in grams for a solid of the given volume (mm^3) and material.
    mass = volume[cm^3] * density[g/cm^3], and 1 cm^3 = 1000 mm^3.
    Returns None if the material is unknown or volume is invalid."""
    mat = get_material(material_name)
    if mat is None or volume_mm3 is None:
        return None
    try:
        return (float(volume_mm3) / 1000.0) * mat.rho
    except (TypeError, ValueError):
        return None


def material_report(material_name, volume_mm3=None):
    """Full property block for a material (for the material_info tool), plus the
    computed mass if a volume is supplied. Returns {'ok': False,...} if unknown."""
    mat = get_material(material_name)
    if mat is None:
        return {"ok": False, "error": f"unknown material '{material_name}'",
                "known": [k for k, _ in list_materials()]}
    rep = {"ok": True, "name": mat.name, "youngs_modulus_GPa": mat.E,
           "yield_strength_MPa": mat.sy, "ultimate_strength_MPa": mat.su,
           "density_g_cm3": mat.rho, "poisson_ratio": mat.nu,
           "fdm_printable": mat.fdm}
    if mat.note:
        rep["note"] = mat.note
    if volume_mm3 is not None:
        m = mass_grams(volume_mm3, material_name)
        if m is not None:
            rep["volume_mm3"] = round(float(volume_mm3), 2)
            rep["mass_g"] = round(m, 2)
    return rep
