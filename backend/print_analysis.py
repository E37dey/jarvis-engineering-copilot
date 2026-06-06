"""
print_analysis — DFM / print-readiness checks computed directly from an STL mesh
(no slicer needed). Returns dimensions, bed-fit, material mass, cost, a rough
print-time estimate, overhang fraction (support need), and human warnings.

JARVIS uses this to flag engineering concerns by voice before you export/print.
"""
import math
import struct
import numpy as np

# Filament densities (g/cm^3) and a default price ($/kg)
DENSITY = {"pla": 1.24, "petg": 1.27, "abs": 1.04, "asa": 1.07, "tpu": 1.21, "nylon": 1.14}
DEFAULT_DENSITY = 1.25
DEFAULT_PRICE_PER_KG = 25.0
OVERHANG_LIMIT_DEG = 45.0  # steeper than this (from vertical) needs support


def _read_stl(path):
    """Read a binary STL into (normals[n,3], tris[n,3,3]) float arrays."""
    with open(path, "rb") as f:
        f.read(80)
        n = struct.unpack("<I", f.read(4))[0]
    dt = np.dtype([("n", "<f4", (3,)), ("v", "<f4", (3, 3)), ("attr", "<u2")])
    arr = np.fromfile(path, dtype=dt, count=n, offset=84)
    return arr["n"].astype(np.float64), arr["v"].astype(np.float64)


def analyze_stl(path, bed=None, material="petg", price_per_kg=None, infill=0.20):
    """Analyse an STL. bed = (x_mm, y_mm) print area; material picks density.
    Returns a dict of metrics + warnings, or {'error': ...}."""
    try:
        normals, tris = _read_stl(path)
        if len(tris) == 0:
            return {"error": "empty mesh"}
    except Exception as e:
        return {"error": f"{type(e).__name__}: {e}"}

    v0, v1, v2 = tris[:, 0], tris[:, 1], tris[:, 2]

    # --- Bounding box (mm) ---
    allv = tris.reshape(-1, 3)
    mn, mx = allv.min(axis=0), allv.max(axis=0)
    dims = (mx - mn)  # x, y, z in mm

    # --- Signed volume via tetrahedra (mm^3) ---
    vol_mm3 = abs(np.einsum("ij,ij->i", v0, np.cross(v1, v2)).sum() / 6.0)
    vol_cm3 = vol_mm3 / 1000.0

    # --- Triangle areas + overhang fraction ---
    face_n = np.cross(v1 - v0, v2 - v0)
    areas = 0.5 * np.linalg.norm(face_n, axis=1)
    total_area = float(areas.sum()) or 1.0
    # downward-facing steep faces: unit normal z < -cos(limit-from-horizontal)
    with np.errstate(invalid="ignore", divide="ignore"):
        nz = face_n[:, 2] / (2 * areas)
    nz = np.nan_to_num(nz)
    overhang_thresh = -math.cos(math.radians(OVERHANG_LIMIT_DEG))  # ~ -0.707
    overhang_area = float(areas[nz < overhang_thresh].sum())
    overhang_frac = overhang_area / total_area

    # --- Material / cost / time ---
    density = DENSITY.get((material or "").lower(), DEFAULT_DENSITY)
    price = price_per_kg if price_per_kg else DEFAULT_PRICE_PER_KG
    # printed mass ~ solid volume * effective fill (walls + infill), not 100% solid
    eff_fill = min(1.0, 0.35 + infill * 0.65)
    mass_g = vol_cm3 * density * eff_fill
    cost = mass_g / 1000.0 * price
    # rough time heuristic: extruded volume / typical flow (~8 mm^3/s) + overhead
    est_time_min = (vol_cm3 * eff_fill * 1000.0) / 8.0 / 60.0 + 4.0

    # --- Warnings ---
    warnings = []
    if bed:
        bx, by = bed
        footprint = sorted([dims[0], dims[1]])
        bed_sorted = sorted([bx, by])
        if footprint[0] > bed_sorted[0] or footprint[1] > bed_sorted[1]:
            warnings.append(f"Footprint {dims[0]:.0f}×{dims[1]:.0f}mm exceeds the {bx:.0f}×{by:.0f}mm bed.")
    if overhang_frac > 0.15:
        warnings.append(f"{overhang_frac*100:.0f}% of surfaces overhang past {OVERHANG_LIMIT_DEG:.0f}° — supports recommended.")
    if dims[2] > 2.5 * max(dims[0], dims[1]) and max(dims[0], dims[1]) > 0:
        warnings.append("Tall and narrow — prone to tipping; consider a brim or reorienting.")
    thin = min(d for d in dims if d > 0) if any(dims > 0) else 0
    if 0 < thin < 1.2:
        warnings.append(f"Smallest dimension is {thin:.1f}mm — may be too thin to print reliably.")

    return {
        "dimensions_mm": [round(float(d), 1) for d in dims],
        "fits_bed": (not any("exceeds" in w for w in warnings)),
        "volume_cm3": round(vol_cm3, 1),
        "material": (material or "petg").upper(),
        "mass_g": round(mass_g, 1),
        "cost": round(cost, 2),
        "est_time_min": int(round(est_time_min)),
        "overhang_pct": int(round(overhang_frac * 100)),
        "needs_supports": overhang_frac > 0.15,
        "triangles": int(len(tris)),
        "warnings": warnings,
    }


def summary_line(a):
    """One-line spoken-friendly summary for JARVIS."""
    if not a or a.get("error"):
        return ""
    d = a["dimensions_mm"]
    parts = [f"{d[0]:.0f}×{d[1]:.0f}×{d[2]:.0f}mm",
             f"~{a['mass_g']:.0f}g {a['material']}",
             f"~${a['cost']:.2f}",
             f"~{a['est_time_min']}min"]
    s = "Print analysis: " + ", ".join(parts) + "."
    if a["warnings"]:
        s += " Concerns: " + " ".join(a["warnings"])
    else:
        s += " No print issues detected."
    return s
