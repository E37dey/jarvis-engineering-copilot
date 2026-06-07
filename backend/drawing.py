"""
drawing.py — professional 2D engineering drawings from a 3D model (SolidWorks-style).

Produces a full drawing SHEET (SVG): third-angle Front / Top / Right views + an
isometric, with hidden-line removal AND proper manufacturing annotation:
  - overall dimensions (extension + dimension lines, arrowheads)
  - hole feature analysis: grouped callouts ("4 X Ø8.0 THRU"), pattern locating
    dimensions, and a fit tolerance on the main bore (Ø.. H7)
  - GD&T: datum A + perpendicularity / position frames (sensible bracket defaults)
  - title block (part, material, finish, qty, scale, sheet, rev, date) + numbered
    general notes (ISO 2768-m, surface finish, break edges, do-not-scale)
A clean multi-view DXF is also written for CAD editing / laser.

Pure build123d/OpenCascade: project_to_viewport for views, edges sampled to
polylines (full coordinate control), circles detected for hole callouts. Runs in
a worker thread.
"""
import os
import datetime
import build123d as b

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
    res = []
    for e in edges:
        if str(e.geom_type).endswith("CIRCLE"):
            try:
                c = e.arc_center
                res.append((round(c.X, 3), round(c.Y, 3), round(e.radius, 3)))
            except Exception:
                pass
    # dedup identical circles (front+back faces project on top of each other)
    return sorted(set(res), key=lambda c: -c[2])


def _wire_poly(wire):
    pts = []
    for e in wire.edges():
        gt = str(e.geom_type)
        n = 2 if gt.endswith("LINE") else 24
        for i in range(n + 1):
            try:
                p = e @ (i / n)
                pts.append((p.X, p.Z))   # section is in the XZ plane -> (x, z)
            except Exception:
                pass
    return pts


def _section(solid, plane):
    """Cross-section the solid; return list of faces as {outer, inners} 2D polys."""
    try:
        sec = solid & plane
    except Exception as e:
        print(f"[drawing] section failed: {e}", flush=True)
        return []
    faces = []
    for f in sec.faces():
        try:
            outer = _wire_poly(f.outer_wire())
            inners = [_wire_poly(w) for w in f.inner_wires()]
            if len(outer) >= 3:
                faces.append({"outer": outer, "inners": inners})
        except Exception:
            pass
    return faces


def _arcs(edges):
    """Return [(cx, cy, radius), ...] for OPEN circular arcs (corner fillets)."""
    res = []
    for e in edges:
        if not str(e.geom_type).endswith("CIRCLE"):
            continue
        try:
            p0, p1 = e @ 0, e @ 1
            if ((p0.X - p1.X) ** 2 + (p0.Y - p1.Y) ** 2) ** 0.5 > 0.05:  # open arc
                c = e.arc_center
                res.append((round(c.X, 2), round(c.Y, 2), round(e.radius, 2)))
        except Exception:
            pass
    return res


def _bbox(polys):
    xs = [p[0] for pl in polys for p in pl]
    ys = [p[1] for pl in polys for p in pl]
    return (min(xs), min(ys), max(xs), max(ys)) if xs else (0, 0, 1, 1)


def _esc(s):
    return str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def make_drawing(source_path, out_base, part_name="PART", material="PETG", section=False):
    try:
        solid = _load_solid(source_path)
    except Exception as e:
        return {"error": f"Could not load model for drawing: {e}"}

    # --- project views, normalize each to its own origin ---
    views = {}
    for name, (origin, up) in _VIEWS.items():
        try:
            vis, hid = solid.project_to_viewport(origin, up, (0, 0, 0))
        except Exception as ex:
            print(f"[drawing] view '{name}' failed: {ex}", flush=True)
            continue
        vp, hp, circ, arcs = _poly(vis), _poly(hid), _circles(vis), _arcs(vis)
        allp = vp + hp + [[(c[0] + c[2], c[1]), (c[0] - c[2], c[1])] for c in circ]
        if not allp:
            continue
        minx, miny, maxx, maxy = _bbox(allp)
        sh = lambda pls: [[(x - minx, y - miny) for (x, y) in pl] for pl in pls]
        views[name] = {"vis": sh(vp), "hid": sh(hp),
                       "circ": [(cx - minx, cy - miny, r) for (cx, cy, r) in circ],
                       "arcs": [(cx - minx, cy - miny, r) for (cx, cy, r) in arcs],
                       "w": maxx - minx, "h": maxy - miny}
    if "front" not in views:
        return {"error": "Projection produced no geometry."}

    # --- optional SECTION A-A (vertical cut through the centre, XZ plane) ---
    if section:
        sfaces = _section(solid, b.Plane.XZ)
        if sfaces:
            allp = [f["outer"] for f in sfaces] + [w for f in sfaces for w in f["inners"]]
            minx, miny, maxx, maxy = _bbox(allp)
            sh = lambda pl: [(x - minx, y - miny) for (x, y) in pl]
            views["section"] = {
                "vis": [sh(f["outer"]) for f in sfaces] + [sh(w) for f in sfaces for w in f["inners"]],
                "hid": [], "circ": [],
                "hatch": [{"outer": sh(f["outer"]), "inners": [sh(w) for w in f["inners"]]} for f in sfaces],
                "w": maxx - minx, "h": maxy - miny,
            }

    # --- layout: bottom strip reserved for title block + notes ---
    M = 16.0
    STRIP = 60.0
    F = views["front"]
    gap = max(F["w"], F["h"]) * 0.5 + 34.0
    by0 = M + STRIP
    pos = {"front": (M + 16, by0)}
    if "top" in views:
        pos["top"] = (M + 16, by0 + F["h"] + gap)
    if "right" in views:
        pos["right"] = (M + 16 + F["w"] + gap, by0)
    if "iso" in views:
        rx = views.get("right", {}).get("w", 0)
        pos["iso"] = (M + 16 + F["w"] + gap + rx + 26, by0 + F["h"] + gap)
    if "section" in views:
        rx = views.get("right", {}).get("w", 0)
        pos["section"] = (M + 16 + F["w"] + gap + rx + 26, by0)

    placed = []
    for name, vd in views.items():
        ox, oy = pos[name]
        for pl in vd["vis"] + vd["hid"]:
            placed.extend([(x + ox, y + oy) for (x, y) in pl])
    pmaxx = max(p[0] for p in placed); pmaxy = max(p[1] for p in placed)

    PAPER_W = max(pmaxx + 40, M + 16 + F["w"] + gap + views.get("right", {}).get("w", 0) + 60) + M
    PAPER_H = pmaxy + 24 + M

    el = []
    def Y(y): return PAPER_H - y
    def line(x1, y1, x2, y2, cls):
        el.append(f'<line x1="{x1:.2f}" y1="{Y(y1):.2f}" x2="{x2:.2f}" y2="{Y(y2):.2f}" class="{cls}"/>')
    def rect(x, y, w, h, cls, fill="none"):
        el.append(f'<rect x="{x:.2f}" y="{Y(y + h):.2f}" width="{w:.2f}" height="{h:.2f}" class="{cls}" fill="{fill}"/>')
    def text(x, y, s, cls="t", anchor="middle", rot=0):
        tr = f' transform="rotate({rot} {x:.2f} {Y(y):.2f})"' if rot else ""
        el.append(f'<text x="{x:.2f}" y="{Y(y):.2f}" class="{cls}" text-anchor="{anchor}"{tr}>{_esc(s)}</text>')
    def poly(pl, cls):
        d = " ".join(f"{x:.2f},{Y(y):.2f}" for (x, y) in pl)
        el.append(f'<polyline points="{d}" class="{cls}"/>')

    def pathify(pl, ox, oy):
        if not pl:
            return ""
        d = f"M {pl[0][0]+ox:.2f},{Y(pl[0][1]+oy):.2f} "
        d += " ".join(f"L {x+ox:.2f},{Y(y+oy):.2f}" for (x, y) in pl[1:])
        return d + " Z"

    # geometry
    for name, vd in views.items():
        ox, oy = pos[name]
        for fdef in vd.get("hatch", []):          # hatched section interior
            d = pathify(fdef["outer"], ox, oy)
            for w in fdef["inners"]:
                d += " " + pathify(w, ox, oy)
            el.append(f'<path d="{d}" fill="url(#hatch)" fill-rule="evenodd" stroke="none"/>')
        for pl in vd["hid"]:
            poly([(x + ox, y + oy) for (x, y) in pl], "hid")
        for pl in vd["vis"]:
            poly([(x + ox, y + oy) for (x, y) in pl], "vis")
        label = "SECTION A-A" if name == "section" else name.upper()
        text(ox + vd["w"] / 2, oy + vd["h"] + 6, label, "lbl")

    # --- dimension primitives ---
    TOL = 0.25   # default ± linear tolerance (shown on key dims, GD&T style)
    AR = 1.7
    def harrow(x, y, lft):
        s = 1 if lft else -1
        el.append(f'<polygon points="{x:.2f},{Y(y):.2f} {x+s*4.5:.2f},{Y(y)+AR:.2f} {x+s*4.5:.2f},{Y(y)-AR:.2f}" class="arr"/>')
    def varrow(x, y, dn):
        s = 1 if dn else -1
        el.append(f'<polygon points="{x:.2f},{Y(y):.2f} {x+AR:.2f},{Y(y)+s*4.5:.2f} {x-AR:.2f},{Y(y)+s*4.5:.2f}" class="arr"/>')
    def hdim(x1, x2, ybase, yoff, val, up=False):
        yd = ybase + yoff if up else ybase - yoff
        line(x1, ybase, x1, yd + (1.5 if up else -1.5), "ext"); line(x2, ybase, x2, yd + (1.5 if up else -1.5), "ext")
        line(x1, yd, x2, yd, "dim"); harrow(x1, yd, True); harrow(x2, yd, False)
        text((x1 + x2) / 2, yd + 1.5, f"{val}", "dimt")
    def vdim(y1, y2, xbase, xoff, val, right=False):
        xd = xbase + xoff if right else xbase - xoff
        line(xbase, y1, xd + (1.5 if right else -1.5), y1, "ext"); line(xbase, y2, xd + (1.5 if right else -1.5), y2, "ext")
        line(xd, y1, xd, y2, "dim"); varrow(xd, y1, True); varrow(xd, y2, False)
        text(xd + (2.5 if right else -2.5), (y1 + y2) / 2, f"{val}", "dimt", "middle", rot=-90)
    def leader(x, y, tx, ty, s, anchor="start"):
        line(x, y, tx, ty, "dim"); el.append(f'<circle cx="{x:.2f}" cy="{Y(y):.2f}" r="0.7" class="arr"/>')
        text(tx + (1 if anchor == "start" else -1), ty + 1, s, "dimt", anchor)
    def gdt(x, y, cells):
        # geometric tolerance frame: variable cells, e.g. ["⊕","Ø0.5Ⓜ","A","BⓂ","CⓂ"]
        h = 5.0; cx = x
        for c in cells:
            w = max(5.0, 2.2 + len(str(c)) * 1.7)
            rect(cx, y, w, h, "tb"); text(cx + w / 2, y + 1.4, c, "dimt"); cx += w
        return cx
    def datum_flag(x, y, letter):
        el.append(f'<polygon points="{x:.2f},{Y(y):.2f} {x-2.2:.2f},{Y(y)-3.2:.2f} {x+2.2:.2f},{Y(y)-3.2:.2f}" class="arr"/>')
        rect(x - 2.6, y - 8.4, 5.2, 5.2, "tb"); text(x, y - 6.8, letter, "dimt")

    # overall dims (toleranced)
    fx, fy = pos["front"]
    hdim(fx, fx + F["w"], fy, 11, f"{F['w']:.1f}±{TOL}")
    vdim(fy, fy + F["h"], fx, 11, f"{F['h']:.1f}±{TOL}")
    if "top" in views:
        tx, ty = pos["top"]
        vdim(ty, ty + views["top"]["h"], tx, 11, f"{views['top']['h']:.1f}±{TOL}")

    # --- hole analysis PER ortho view (each view dims its own features) ---
    primary = max(views.items(), key=lambda kv: len(kv[1]["circ"]))[0]
    for name in ("front", "top", "right"):
        vd = views.get(name)
        if not vd or not vd["circ"]:
            continue
        ox, oy = pos[name]
        circ = vd["circ"]
        groups = {}
        for (cx, cy, r) in circ:
            groups.setdefault(round(2 * r, 1), []).append((cx, cy, r))
        dias = sorted(groups.keys(), reverse=True)
        lead_y = oy + vd["h"] + 14
        for d in dias:
            g = groups[d]
            (cx, cy, r) = g[0]
            if d == dias[0] and len(g) <= 2 and d > 12:
                line(ox + cx - r, oy + cy, ox + cx + r, oy + cy, "dim")
                text(ox + cx, oy + cy + 2, f"Ø{d:.1f} H7", "dimt")   # bore fit
            else:
                txt = f"{len(g)} X Ø{d:.1f}±{TOL}" if len(g) > 1 else f"Ø{d:.1f}±{TOL}"
                leader(ox + cx + r * 0.7, oy + cy + r * 0.7, ox + cx + r * 0.7 + 12, lead_y, txt)
                lead_y += 6
        # locating dims (pitch + edge distance) on the primary holed view only
        if name == primary:
            xs = sorted({round(cx, 1) for (cx, cy, r) in circ})
            ys = sorted({round(cy, 1) for (cx, cy, r) in circ})
            if len(xs) >= 2:
                hdim(ox + xs[0], ox + xs[-1], oy + vd["h"], 8, f"{xs[-1]-xs[0]:.1f}±{TOL}", up=True)
                hdim(ox, ox + xs[0], oy + vd["h"], 16, f"{xs[0]:.1f}±{TOL}", up=True)
            if len(ys) >= 2:
                vdim(oy + ys[0], oy + ys[-1], ox + vd["w"], 8, f"{ys[-1]-ys[0]:.1f}±{TOL}", right=True)

    # --- radius callouts (corner fillets) per ortho view ---
    for name in ("front", "top", "right"):
        vd = views.get(name)
        if not vd or not vd.get("arcs"):
            continue
        ox, oy = pos[name]
        rg = {}
        for (cx, cy, r) in vd["arcs"]:
            rg.setdefault(round(r, 1), []).append((cx, cy, r))
        ly = oy - 8
        for rr, g in sorted(rg.items(), reverse=True):
            (cx, cy, r) = g[0]
            txt = f"{len(g)} X R{rr:.1f}±{TOL}" if len(g) > 1 else f"R{rr:.1f}±{TOL}"
            leader(ox + cx, oy + cy, ox - 10, ly, txt, anchor="end")
            ly -= 6
    circ = views[primary]["circ"]
    ox, oy = pos[primary]

    # --- GD&T: datums A/B/C + feature control frames (ASME Y14.5-2018) ---
    # Per Y14.5-2018 Rule #2 NOTE (§5.9.1): orientation tolerances applied to a
    # SURFACE (and profile/circularity/cylindricity/runout) CANNOT take Ⓜ/Ⓛ —
    # those modifiers are valid only on a feature-of-size axis/center-plane
    # tolerance (e.g. position of the holes below). So ⊥/∥ on these faces are RFS
    # (no modifier); only the hole position frame carries Ⓜ.
    datum_flag(fx + F["w"] * 0.5, fy, "A")              # primary: base (plane, 3 DOF)
    datum_flag(fx, fy + F["h"] * 0.5, "B")             # secondary: left
    datum_flag(fx + F["w"], fy + F["h"] * 0.5, "C")    # tertiary: right
    gx = fx + F["w"] + 6                                # free column in the gap
    gdt(gx, fy + F["h"] - 5, ["⊥", "0.1", "A", "B"])            # perpendicularity (surface, RFS)
    gdt(gx, fy + F["h"] - 13, ["∥", "0.2", "A", "B"])           # parallelism (surface, RFS)
    gdt(fx, fy - 20, ["▱", "0.05", "A"])                        # flatness of base (form, no datum)
    if circ and len(circ) >= 2:                                  # true position on holes (FOS axis → MMC OK)
        gdt(ox, oy - 13, ["⊕", "Ø0.5Ⓜ", "A", "BⓂ", "CⓂ"])

    # --- title block (bottom-right) ---
    TBW, TBH = 150.0, STRIP - 10
    bx, by = PAPER_W - M - TBW, M
    rect(bx, by, TBW, TBH, "tbb")
    today = datetime.date.today().isoformat()
    # row lines
    r1 = by + TBH * 0.66; r2 = by + TBH * 0.34
    line(bx, r1, bx + TBW, r1, "tb"); line(bx, r2, bx + TBW, r2, "tb")
    line(bx + TBW * 0.62, by, bx + TBW * 0.62, by + TBH, "tb")
    text(bx + TBW * 0.31, by + TBH * 0.78, _esc(part_name)[:28].upper(), "title")
    text(bx + TBW * 0.81, by + TBH * 0.80, "A3", "title")
    cells = [
        (bx + 2, r2 + 4, f"MATERIAL: {material.upper()}", "start"),
        (bx + 2, by + 4, "FINISH: AS-PRINTED   QTY: 1", "start"),
        (bx + TBW * 0.64, r2 + 4, "SCALE 1:1", "start"),
        (bx + TBW * 0.64, by + 4, f"DATE: {today}", "start"),
        (bx + TBW * 0.64, r1 + 3, "DRAWN: JARVIS", "start"),
        (bx + 2, r1 + 3, "THIRD ANGLE PROJECTION", "start"),
    ]
    for (tx, ty, s, a) in cells:
        text(tx, ty, s, "tbt", a)

    # --- general notes (bottom-left) ---
    notes = [
        "DIMENSIONS IN MILLIMETERS UNLESS OTHERWISE SPECIFIED.",
        "GENERAL TOLERANCES: ISO 2768-m  (linear ±0.2, angular ±1°).",
        "SURFACE FINISH Ra 3.2 UNLESS NOTED.  BREAK SHARP EDGES 0.3.",
        "3D-PRINTED PART — VERIFY CRITICAL FITS BEFORE USE.",
        "DO NOT SCALE DRAWING.",
    ]
    text(M + 2, M + STRIP - 14, "NOTES:", "tbt", "start")
    for i, n in enumerate(notes):
        text(M + 2, M + STRIP - 20 - i * 5, f"{i+1}. {n}", "note", "start")

    # --- border + assemble ---
    border = f'<rect x="6" y="6" width="{PAPER_W-12:.2f}" height="{PAPER_H-12:.2f}" fill="none" stroke="#0a3a47" stroke-width="1.2"/>'
    defs = ('<defs><pattern id="hatch" width="1.8" height="1.8" patternTransform="rotate(45)" '
            'patternUnits="userSpaceOnUse"><line x1="0" y1="0" x2="0" y2="1.8" '
            'stroke="#1f7a8c" stroke-width="0.25"/></pattern></defs>')
    style = """<style>
      .vis{fill:none;stroke:#0b2530;stroke-width:0.6;}
      .hid{fill:none;stroke:#9bb;stroke-width:0.35;stroke-dasharray:2 1.5;}
      .dim{stroke:#1f7a8c;stroke-width:0.4;} .ext{stroke:#1f7a8c;stroke-width:0.3;}
      .arr{fill:#1f7a8c;stroke:none;} .dimt{fill:#0e5663;font:3px monospace;}
      .lbl{fill:#1f7a8c;font:3.4px monospace;letter-spacing:1px;}
      .tb{stroke:#0a3a47;stroke-width:0.5;fill:none;} .tbb{stroke:#0a3a47;stroke-width:1;fill:none;}
      .title{fill:#06323d;font:bold 5px monospace;} .tbt{fill:#0e5663;font:3px monospace;}
      .note{fill:#0e5663;font:2.7px monospace;}
    </style>"""
    K = 3.4
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{PAPER_W*K:.0f}" height="{PAPER_H*K:.0f}" '
           f'viewBox="0 0 {PAPER_W:.2f} {PAPER_H:.2f}">'
           f'<rect width="{PAPER_W:.2f}" height="{PAPER_H:.2f}" fill="#f7fbfc"/>'
           + defs + style + border + "".join(el) + "</svg>")

    os.makedirs(os.path.dirname(out_base) or ".", exist_ok=True)
    svg_path = out_base + ".svg"
    with open(svg_path, "w", encoding="utf-8") as f:
        f.write(svg)

    # --- DXF geometry ---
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
    return (f"Full GD&T drawing ({', '.join(info['views'])} views, {b_[0]}x{b_[1]}x{b_[2]}mm): "
            "±-toleranced dims, Ø/R callouts, bore H7, datums A/B/C, ASME Y14.5-2018 frames "
            "(position at MMC; perpendicularity/parallelism/flatness RFS per Rule #2), "
            "title block + ISO 2768-m notes; SVG + DXF.")
