"""
fasteners.py — ISO metric fastener & thread reference for JARVIS.

Standard dimensions an engineer needs constantly when designing parts that bolt
together or get tapped/threaded: thread pitch, tap-drill diameter, clearance-hole
diameters (ISO 273 close/normal/loose), heat-set insert boss holes (FDM), socket-
head cap-screw head size, hex-key size, and hex-nut dimensions (ISO 4032).

Makes the fastener knowledge in the CAD agent's prompt queryable and exact so it
can be reused by the conversational layer and fed into design requests. Pure data
+ helpers, no dependencies.

Sources: ISO 261 (coarse pitch), ISO 273 (clearance), ISO 4762/DIN 912 (SHCS),
ISO 4032 (hex nut), common FDM heat-set (brass) boss recommendations. Verify
safety/precision-critical values against the actual part datasheet.
"""

# Per size (coarse thread): all dimensions in mm.
#   pitch            ISO 261 coarse pitch
#   tap_drill        recommended tap drill (~ major - pitch, ~75% thread)
#   clearance        ISO 273 close / normal / loose clearance-hole diameters
#   heat_set_hole    boss hole diameter for a brass heat-set insert (FDM)
#   shcs_head_dia    socket-head cap-screw head diameter (dk)
#   shcs_head_height socket-head cap-screw head height (k)
#   hex_key          hex (Allen) key across-flats for the SHCS
#   nut_width_af     hex-nut width across flats (s)
#   nut_thickness    hex-nut thickness (m)
METRIC = {
    "M2":   {"pitch": 0.40, "tap_drill": 1.60, "clearance": {"close": 2.2, "normal": 2.4, "loose": 2.6},
             "heat_set_hole": 3.2, "shcs_head_dia": 3.8, "shcs_head_height": 2.0, "hex_key": 1.5,
             "nut_width_af": 4.0, "nut_thickness": 1.6},
    "M2.5": {"pitch": 0.45, "tap_drill": 2.05, "clearance": {"close": 2.7, "normal": 2.9, "loose": 3.1},
             "heat_set_hole": 3.5, "shcs_head_dia": 4.5, "shcs_head_height": 2.5, "hex_key": 2.0,
             "nut_width_af": 5.0, "nut_thickness": 2.0},
    "M3":   {"pitch": 0.50, "tap_drill": 2.50, "clearance": {"close": 3.2, "normal": 3.4, "loose": 3.6},
             "heat_set_hole": 4.0, "shcs_head_dia": 5.5, "shcs_head_height": 3.0, "hex_key": 2.5,
             "nut_width_af": 5.5, "nut_thickness": 2.4},
    "M4":   {"pitch": 0.70, "tap_drill": 3.30, "clearance": {"close": 4.3, "normal": 4.5, "loose": 4.8},
             "heat_set_hole": 5.6, "shcs_head_dia": 7.0, "shcs_head_height": 4.0, "hex_key": 3.0,
             "nut_width_af": 7.0, "nut_thickness": 3.2},
    "M5":   {"pitch": 0.80, "tap_drill": 4.20, "clearance": {"close": 5.3, "normal": 5.5, "loose": 5.8},
             "heat_set_hole": 6.4, "shcs_head_dia": 8.5, "shcs_head_height": 5.0, "hex_key": 4.0,
             "nut_width_af": 8.0, "nut_thickness": 4.7},
    "M6":   {"pitch": 1.00, "tap_drill": 5.00, "clearance": {"close": 6.4, "normal": 6.6, "loose": 7.0},
             "heat_set_hole": 8.0, "shcs_head_dia": 10.0, "shcs_head_height": 6.0, "hex_key": 5.0,
             "nut_width_af": 10.0, "nut_thickness": 5.2},
    "M8":   {"pitch": 1.25, "tap_drill": 6.80, "clearance": {"close": 8.4, "normal": 9.0, "loose": 10.0},
             "heat_set_hole": 10.0, "shcs_head_dia": 13.0, "shcs_head_height": 8.0, "hex_key": 6.0,
             "nut_width_af": 13.0, "nut_thickness": 6.8},
    "M10":  {"pitch": 1.50, "tap_drill": 8.50, "clearance": {"close": 10.5, "normal": 11.0, "loose": 12.0},
             "heat_set_hole": 12.0, "shcs_head_dia": 16.0, "shcs_head_height": 10.0, "hex_key": 8.0,
             "nut_width_af": 16.0, "nut_thickness": 8.4},
    "M12":  {"pitch": 1.75, "tap_drill": 10.20, "clearance": {"close": 13.0, "normal": 13.5, "loose": 14.5},
             "heat_set_hole": 14.0, "shcs_head_dia": 18.0, "shcs_head_height": 12.0, "hex_key": 10.0,
             "nut_width_af": 18.0, "nut_thickness": 10.8},
}


def _normalize(size):
    """Accept 'M3', 'm3', '3', 3, 'M3x0.5' -> canonical 'M3' key (or None)."""
    if size is None:
        return None
    s = str(size).strip().upper().replace(" ", "")
    if "X" in s:                      # drop an explicit pitch suffix like M3X0.5
        s = s.split("X")[0]
    if not s.startswith("M"):
        s = "M" + s
    return s if s in METRIC else None


def get_fastener(size):
    """Return the full data dict for a metric size, or None if unknown."""
    key = _normalize(size)
    return {**METRIC[key], "size": key} if key else None


def clearance_hole(size, fit="normal"):
    """Clearance-hole diameter (mm) for a bolt to pass through. fit in
    close/normal/loose. Returns None if unknown."""
    f = get_fastener(size)
    if not f:
        return None
    return f["clearance"].get((fit or "normal").lower(), f["clearance"]["normal"])


def tap_drill(size):
    """Tap-drill diameter (mm) for cutting an internal thread. None if unknown."""
    f = get_fastener(size)
    return f["tap_drill"] if f else None


def fastener_report(size, fit="normal"):
    """Structured report for the fastener_info tool: all standard dimensions for
    the size, with the chosen clearance fit highlighted."""
    f = get_fastener(size)
    if not f:
        return {"ok": False, "error": f"unknown fastener size '{size}'",
                "known": list(METRIC.keys())}
    fit = (fit or "normal").lower()
    return {
        "ok": True,
        "size": f["size"],
        "thread_pitch_mm": f["pitch"],
        "tap_drill_mm": f["tap_drill"],
        "clearance_hole_mm": f["clearance"].get(fit, f["clearance"]["normal"]),
        "clearance_fit": fit,
        "clearance_all_mm": f["clearance"],
        "heat_set_insert_hole_mm": f["heat_set_hole"],
        "socket_head_dia_mm": f["shcs_head_dia"],
        "socket_head_height_mm": f["shcs_head_height"],
        "hex_key_mm": f["hex_key"],
        "hex_nut_width_af_mm": f["nut_width_af"],
        "hex_nut_thickness_mm": f["nut_thickness"],
        "counterbore_dia_mm": round(f["shcs_head_dia"] + 0.5, 2),  # SHCS head + a little
    }


def list_sizes():
    return list(METRIC.keys())
