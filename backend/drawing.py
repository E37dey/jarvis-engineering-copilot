"""
drawing.py — professional 2D technical drawings from a 3D model.

Produces a proper engineering drawing SHEET (SVG): third-angle Front / Top /
Right orthographic views + an isometric, with hidden-line removal, OVERALL
DIMENSIONS (extension + dimension lines with arrowheads), diameter callouts for
bores, a title block (part, material, scale, units, date) and a general-tolerance
note. Also writes a clean DXF of the geometry for CAD editing / laser cutting.

Pure build123d/OpenCascade: project_to_viewport for the views, edges sampled to
polylines so we control every coordinate and can lay down dimensions ourselves.
Runs in a worker thread.
"""
import os
import datetime
import build123d as b

# (label, viewport_origin, viewport_up)
_VIEWS = {
    "front": ((0, -1000, 0), (0, 0, 1)),
    "top":   ((0, 0, 1000),  (0, 1, 0)),
    "right": ((1000, 0, 0),  (0, 0, 1)),
    "iso":   ((1000, -1000, 800), (0, 0, 1)),
}


def _load_solid(path):
    ext = os.path.splitext(path)[1].lower()
    if ext in (".step", ".stp"):
        return b.import_step(path)
    if ext == ".brep":
        return b.import_brep(path)
    raise ValueError(f"Unsupported source for drawing: {ext} (need STEP/BREP)")


def _poly(edges):
    """Sample edges into polylines [[(x,y),...], ...] (LINE=2 pts, curves=32)."""
    out = []
    for e in edges:
        gt = str(e.geom_type)
        n = 2 if gt.endswith("LINE") else 32
        pts = []
        for i in range(n + 1):
            try:
                p = e @ (i / n)
                pts.append((p.X, p.Y))
            except Exception:
                pass
        if len(pts) >= 2:
            out.append(pts)
    return out


def _circles(edges):
    """Return [(cx, cy, radius), ...] for circular edges (for Ø callouts)."""
    res = []
    for e in edges:
        if str(e.geom_type).endswith("CIRCLE"):
            try:
                c = e.arc_center
                res.append((c.X, c.Y, e.radius))
            except Exception:
                pass
    return res


def _bbox(polys):
    xs = [p[0] for pl in polys for p in pl]
    ys = [p[1] for pl in polys for p in pl]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 1, 1)


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def make_drawing(source_path, out_base, part_name="PART", material="PETG"):
    """Build a dimensioned drawing sheet. Writes <out_base>.svg (+ .dxf geometry).
    Returns dict with paths/info or {'error': ...}."""
    try:
        solid = _load_solid(source_path)
    except Exception as e:
        return {"error": f"Could not load model for drawing: {e}"}

    # --- project the four views, normalize each to its own origin ---
    views = {}
    for name, (origin, up) in _VIEWS.items():
        try:
            vis, hid = solid.project_to_viewport(origin, up, (0, 0, 0))
        except Exception as ex:
            print(f"[drawing] view '{name}' failed: {ex}", flush=True)
            continue
        vp, hp = _poly(vis), _poly(hid)
        circ = _circles(vis)
        all_pts = vp + hp + [[(c[0]+c[2], c[1]), (c[0]-c[2], c[1])] for c in circ]
        if not all_pts:
            continue
        minx, miny, maxx, maxy = _bbox(all_pts)
        shift = lambda pls: [[(x - minx, y - miny) for (x, y) in pl] for pl in pls]
        views[name] = {
            "vis": shift(vp), "hid": shift(hp),
            "circ": [(cx - minx, cy - miny, r) for (cx, cy, r) in circ],
            "w": maxx - minx, "h": maxy - miny,
        }
    if "front" not in views:
        return {"error": "Projection produced no geometry."}

    # --- third-angle layout (paper mm, y up) ---
    M = 22.0
    F = views["front"]
    gap = max(F["w"], F["h"]) * 0.55 + 28.0
    pos = {"front": (M, M)}
    if "top" in views:
        pos["top"] = (M, M + F["h"] + gap)
    if "right" in views:
        pos["right"] = (M + F["w"] + gap, M)
    if "iso" in views:
        ix = M + F["w"] + gap + (views["right"]["w"] + 20 if "right" in views else 0)
        pos["iso"] = (ix, M + F["h"] + gap)

    # collect all placed points to size the sheet
    placed_pts = []
    for name, vd in views.items():
        ox, oy = pos[name]
        for pl in vd["vis"] + vd["hid"]:
            placed_pts.extend([(x + ox, y + oy) for (x, y) in pl])
    pminx = min(p[0] for p in placed_pts); pmaxx = max(p[0] for p in placed_pts)
    pminy = min(p[1] for p in placed_pts); pmaxy = max(p[1] for p in placed_pts)

    tb_w, tb_h = 110.0, 40.0          # title block
    dim_pad = 26.0                    # room for dimension lines/text
    PAPER_W = max(pmaxx + dim_pad + 10, pminx + tb_w) + M
    PAPER_H = pmaxy + M + 6
    PAPER_W = max(PAPER_W, M + F["w"] + gap + (views.get("right", {}).get("w", 0)) + tb_w + 30)
    PAPER_H = max(PAPER_H, M + tb_h + 20 + (pmaxy - pminy))

    el = []  # svg elements (paper coords; flipped at emit)
    def Y(y): return PAPER_H - y
    def line(x1, y1, x2, y2, cls):
        el.append(f'<line x1="{x1:.2f}" y1="{Y(y1):.2f}" x2="{x2:.2f}" y2="{Y(y2):.2f}" class="{cls}"/>')
    def text(x, y, s, cls="t", anchor="middle", rot=0):
        tr = f' transform="rotate({rot} {x:.2f} {Y(y):.2f})"' if rot else ""
        el.append(f'<text x="{x:.2f}" y="{Y(y):.2f}" class="{cls}" text-anchor="{anchor}"{tr}>{_esc(s)}</text>')
    def poly(pl, cls):
        d = " ".join(f"{x:.2f},{Y(y):.2f}" for (x, y) in pl)
        el.append(f'<polyline points="{d}" class="{cls}"/>')

    # --- geometry ---
    for name, vd in views.items():
        ox, oy = pos[name]
        for pl in vd["hid"]:
            poly([(x + ox, y + oy) for (x, y) in pl], "hid")
        for pl in vd["vis"]:
            poly([(x + ox, y + oy) for (x, y) in pl], "vis")
        text(ox + vd["w"] / 2, oy - 8, name.upper(), "lbl")

    # --- dimension helpers (arrowed) ---
    AR = 1.8
    def harrow(x, y, left):
        s = 1 if left else -1
        el.append(f'<polygon points="{x:.2f},{Y(y):.2f} {x+ s*5:.2f},{Y(y)+AR:.2f} {x+ s*5:.2f},{Y(y)-AR:.2f}" class="arr"/>')
    def varrow(x, y, down):
        s = 1 if down else -1
        el.append(f'<polygon points="{x:.2f},{Y(y):.2f} {x+AR:.2f},{Y(y)+ s*5:.2f} {x-AR:.2f},{Y(y)+ s*5:.2f}" class="arr"/>')
    def hdim(x1, x2, ybase, yoff, val):
        yd = ybase - yoff
        line(x1, ybase, x1, yd - 2, "ext"); line(x2, ybase, x2, yd - 2, "ext")
        line(x1, yd, x2, yd, "dim"); harrow(x1, yd, True); harrow(x2, yd, False)
        text((x1 + x2) / 2, yd + 2, f"{val:.1f}", "dim-t")
    def vdim(y1, y2, xbase, xoff, val):
        xd = xbase - xoff
        line(xbase, y1, xd + 2, y1, "ext"); line(xbase, y2, xd + 2, y2, "ext")
        line(xd, y1, xd, y2, "dim"); varrow(xd, y1, True); varrow(xd, y2, False)
        text(xd - 3, (y1 + y2) / 2, f"{val:.1f}", "dim-t", "middle", rot=-90)

    # overall dims: Front -> width(X) below + height(Z) left ; Top -> depth(Y) left
    fx, fy = pos["front"]
    hdim(fx, fx + F["w"], fy, 12, F["w"])
    vdim(fy, fy + F["h"], fx, 12, F["h"])
    if "top" in views:
        tx, ty = pos["top"]
        vdim(ty, ty + views["top"]["h"], tx, 12, views["top"]["h"])

    # diameter callouts: annotate circles in the view with the most of them
    best = max(views.items(), key=lambda kv: len(kv[1]["circ"]))
    bname, bview = best
    ox, oy = pos[bname]
    seen = set()
    for (cx, cy, r) in sorted(bview["circ"], key=lambda c: -c[2]):
        key = (round(r, 1))
        d = 2 * r
        # leader from circle edge outwards (up-right)
        sx, sy = ox + cx + r * 0.7, oy + cy + r * 0.7
        ex, ey = sx + 9, sy + 9
        line(ox + cx, oy + cy, sx, sy, "ext")
        line(sx, sy, ex, ey, "dim")
        text(ex + 1, ey + 1, f"Ø{d:.1f}", "dim-t", "start")
        if key in seen:
            continue
        seen.add(key)

    # --- title block (bottom-right) ---
    bx, by = PAPER_W - M - tb_w, M
    el.append(f'<rect x="{bx:.2f}" y="{Y(by + tb_h):.2f}" width="{tb_w:.2f}" height="{tb_h:.2f}" class="tb"/>')
    line(bx, by + tb_h * 0.62, bx + tb_w, by + tb_h * 0.62, "tb")
    line(bx + tb_w * 0.6, by, bx + tb_w * 0.6, by + tb_h * 0.62, "tb")
    text(bx + 3, by + tb_h - 7, _esc(part_name)[:24].upper(), "title", "start")
    today = datetime.date.today().isoformat()
    rows = [(f"MATERIAL: {material.upper()}", f"DATE: {today}"),
            ("UNITS: mm   SCALE 1:1", "DRAWN: JARVIS")]
    for i, (lft, rgt) in enumerate(rows):
        yy = by + tb_h * 0.42 - i * (tb_h * 0.22)
        text(bx + 3, yy, lft, "tbt", "start")
        text(bx + tb_w * 0.63, yy, rgt, "tbt", "start")

    # tolerance note (above title block)
    text(bx, by + tb_h + 10, "GENERAL TOL: ±0.2 mm  (ISO 2768-m)", "note", "start")
    text(bx, by + tb_h + 4, "3D-PRINTED — VERIFY CRITICAL FITS", "note", "start")

    # --- sheet border + assemble ---
    border = (f'<rect x="6" y="6" width="{PAPER_W-12:.2f}" height="{PAPER_H-12:.2f}" '
              f'fill="none" stroke="#0a3a47" stroke-width="1.2"/>')
    style = """
    <style>
      .vis{fill:none;stroke:#0b2530;stroke-width:0.6;}
      .hid{fill:none;stroke:#9bb;stroke-width:0.35;stroke-dasharray:2 1.5;}
      .dim{stroke:#1f7a8c;stroke-width:0.4;} .ext{stroke:#1f7a8c;stroke-width:0.3;}
      .arr{fill:#1f7a8c;} .dim-t{fill:#0e5663;font:3px monospace;}
      .lbl{fill:#1f7a8c;font:3.2px monospace;letter-spacing:1px;}
      .tb{fill:none;stroke:#0a3a47;stroke-width:0.8;}
      .title{fill:#06323d;font:bold 5px monospace;} .tbt{fill:#0e5663;font:3px monospace;}
      .note{fill:#0e5663;font:3px monospace;}
    </style>"""
    K = 3.6
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{PAPER_W*K:.0f}" height="{PAPER_H*K:.0f}" '
           f'viewBox="0 0 {PAPER_W:.2f} {PAPER_H:.2f}">'
           f'<rect width="{PAPER_W:.2f}" height="{PAPER_H:.2f}" fill="#f7fbfc"/>'
           + style + border + "".join(el) + "</svg>")

    os.makedirs(os.path.dirname(out_base) or ".", exist_ok=True)
    svg_path = out_base + ".svg"
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg)

    # --- DXF geometry (CAD-editable) ---
    dxf_path = out_base + ".dxf"
    try:
        ex = b.ExportDXF(unit=b.Unit.MM)
        ex.add_layer("visible", line_type=b.LineType.CONTINUOUS)
        ex.add_layer("hidden", line_type=b.LineType.HIDDEN)
        for name, (origin, up) in _VIEWS.items():
            try:
                vis, hid = solid.project_to_viewport(origin, up, (0, 0, 0))
                ox, oy = pos.get(name, (0, 0))
                off = b.Vector(ox, oy, 0)
                ex.add_shape([e.translate(off) for e in vis], "visible")
                if hid:
                    ex.add_shape([e.translate(off) for e in hid], "hidden")
            except Exception:
                pass
        ex.write(dxf_path)
    except Exception as e:
        print(f"[drawing] DXF export failed: {e}", flush=True)
        dxf_path = None

    bb = solid.bounding_box()
    return {"svg": svg_path, "dxf": dxf_path, "views": list(views.keys()),
            "dimensioned": True,
            "bbox_mm": [round(bb.size.X, 1), round(bb.size.Y, 1), round(bb.size.Z, 1)]}


def summary_line(info):
    if info.get("error"):
        return info["error"]
    b_ = info["bbox_mm"]
    return (f"dimensioned drawing ({', '.join(info['views'])} views, {b_[0]}x{b_[1]}x{b_[2]}mm) "
            "with title block + ISO 2768-m tolerances, exported to SVG + DXF.")
