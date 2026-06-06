"""
drawing.py — 2D technical drawings from a 3D model (the LibreCAD value, native).

Takes a STEP (or BREP) file and produces a standard multi-view engineering
drawing — Front, Top, Right orthographic projections plus an Isometric — with
proper hidden-line removal (visible = solid layer, hidden = dashed layer),
laid out third-angle style. Exports DXF (for laser cutting / CAD editing, opens
in LibreCAD/Fusion) and SVG (for instant preview / PDF print).

Pure build123d/OpenCascade (project_to_viewport + ExportDXF/ExportSVG). Runs in
a worker thread so the audio loop never blocks.
"""
import os
import build123d as b


# (label, viewport_origin, viewport_up) — directions; large magnitude = near-parallel.
_VIEWS = [
    ("front", (0, -1000, 0), (0, 0, 1)),
    ("top",   (0, 0, 1000),  (0, 1, 0)),
    ("right", (1000, 0, 0),  (0, 0, 1)),
    ("iso",   (1000, -1000, 800), (0, 0, 1)),
]


def _load_solid(path):
    """Import a STEP/BREP file into a single build123d shape."""
    ext = os.path.splitext(path)[1].lower()
    if ext in (".step", ".stp"):
        return b.import_step(path)
    if ext == ".brep":
        return b.import_brep(path)
    raise ValueError(f"Unsupported source for drawing: {ext} (need STEP/BREP)")


def make_drawing(source_path, out_base):
    """Build a multi-view drawing from source_path; write <out_base>.dxf/.svg.
    Returns a dict with file paths + view list, or {'error': ...}."""
    try:
        solid = _load_solid(source_path)
    except Exception as e:
        return {"error": f"Could not load model for drawing: {e}"}

    try:
        bb = solid.bounding_box()
        sx, sy, sz = bb.size.X, bb.size.Y, bb.size.Z
    except Exception:
        sx = sy = sz = 50.0
    gap = max(sx, sy, sz) * 0.6 + 15.0

    # Third-angle layout offsets (drawing-plane x,y) per view.
    layout = {
        "front": (0.0, 0.0),
        "top":   (0.0, sz + gap),
        "right": (sx + gap, 0.0),
        "iso":   (sx + gap, sz + gap),
    }

    visible_all, hidden_all = [], []
    made = []
    for label, origin, up in _VIEWS:
        try:
            vis, hid = solid.project_to_viewport(origin, up, (0, 0, 0))
        except Exception as e:
            print(f"[drawing] view '{label}' failed: {e}", flush=True)
            continue
        dx, dy = layout.get(label, (0.0, 0.0))
        off = b.Vector(dx, dy, 0)
        visible_all += [e.translate(off) for e in vis]
        hidden_all += [e.translate(off) for e in hid]
        made.append(label)

    if not visible_all:
        return {"error": "Projection produced no geometry."}

    os.makedirs(os.path.dirname(out_base) or ".", exist_ok=True)
    dxf_path, svg_path = out_base + ".dxf", out_base + ".svg"

    try:
        dxf = b.ExportDXF(unit=b.Unit.MM)
        dxf.add_layer("visible", line_type=b.LineType.CONTINUOUS)
        dxf.add_layer("hidden", line_type=b.LineType.HIDDEN)
        dxf.add_shape(visible_all, "visible")
        if hidden_all:
            dxf.add_shape(hidden_all, "hidden")
        dxf.write(dxf_path)
    except Exception as e:
        print(f"[drawing] DXF export failed: {e}", flush=True)
        dxf_path = None

    try:
        svg = b.ExportSVG(unit=b.Unit.MM, margin=10)
        svg.add_layer("visible", line_color=b.ColorIndex.BLACK, line_weight=0.3,
                      line_type=b.LineType.CONTINUOUS)
        svg.add_layer("hidden", line_color=b.ColorIndex.GRAY, line_weight=0.15,
                      line_type=b.LineType.HIDDEN)
        svg.add_shape(visible_all, "visible")
        if hidden_all:
            svg.add_shape(hidden_all, "hidden")
        svg.write(svg_path)
    except Exception as e:
        print(f"[drawing] SVG export failed: {e}", flush=True)
        svg_path = None

    return {"dxf": dxf_path, "svg": svg_path, "views": made,
            "bbox_mm": [round(sx, 1), round(sy, 1), round(sz, 1)]}


def summary_line(info):
    if info.get("error"):
        return info["error"]
    b_ = info["bbox_mm"]
    return (f"2D drawing with {', '.join(info['views'])} views "
            f"(part {b_[0]}x{b_[1]}x{b_[2]}mm) exported to DXF + SVG.")
