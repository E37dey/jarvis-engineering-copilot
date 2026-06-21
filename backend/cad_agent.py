import os
import json
import asyncio
import re
import base64
import subprocess
import sys
from datetime import datetime
import anthropic
import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import List, Optional

load_dotenv()


def _load_asme_gdt_reference():
    """Load the distilled ASME Y14.5-2018 GD&T reference so the CAD agent applies
    standards-compliant dimensioning, datums, and tolerancing. Loaded once at
    import; degrades gracefully (empty string) if the file is missing."""
    ref_path = os.path.join(os.path.dirname(__file__), "references",
                            "asme_y14_5_2018_gdt.md")
    try:
        with open(ref_path, "r", encoding="utf-8") as f:
            return f.read()
    except Exception as e:
        print(f"[CadAgent] ASME Y14.5 reference not loaded ({e}); "
              "GD&T guidance will be limited.")
        return ""


_ASME_GDT_REF = _load_asme_gdt_reference()


def _render_stl_b64(stl_path, max_tris=20000):
    """Render a binary STL to base64 PNG(s) from an isometric + top view using
    matplotlib (CPU-only, headless-safe). Lets Claude SEE the generated model and
    compare it to the source drawing. Returns a list of base64 PNGs, or [] on any
    failure (so the caller degrades to no visual check)."""
    try:
        import struct, io, base64
        import numpy as np
        with open(stl_path, "rb") as f:
            data = f.read()
        if len(data) < 84:
            return []
        count = struct.unpack("<I", data[80:84])[0]
        if count == 0 or len(data) < 84 + count * 50:
            return []  # not a well-formed binary STL
        arr = np.frombuffer(data[84:84 + count * 50], dtype=np.uint8).reshape(count, 50)
        tris = arr[:, 12:48].copy().view("<f4").reshape(count, 3, 3)
        if count > max_tris:                       # keep matplotlib responsive
            tris = tris[np.linspace(0, count - 1, max_tris).astype(int)]

        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from mpl_toolkits.mplot3d.art3d import Poly3DCollection

        pts = tris.reshape(-1, 3)
        lo, hi = pts.min(axis=0), pts.max(axis=0)
        center = (lo + hi) / 2.0
        span = (float((hi - lo).max()) / 2.0) or 1.0
        imgs = []
        for elev, azim in [(22, -60), (89, -90)]:  # isometric, then top-down
            fig = plt.figure(figsize=(4, 4))
            ax = fig.add_subplot(111, projection="3d")
            ax.add_collection3d(Poly3DCollection(
                tris, facecolor=(0.6, 0.72, 0.85), edgecolor=(0.1, 0.1, 0.15),
                linewidths=0.1))
            ax.set_xlim(center[0] - span, center[0] + span)
            ax.set_ylim(center[1] - span, center[1] + span)
            ax.set_zlim(center[2] - span, center[2] + span)
            try:
                ax.set_box_aspect((1, 1, 1))
            except Exception:
                pass
            ax.view_init(elev=elev, azim=azim)
            ax.set_axis_off()
            buf = io.BytesIO()
            fig.savefig(buf, format="png", dpi=80, bbox_inches="tight")
            plt.close(fig)
            imgs.append(base64.b64encode(buf.getvalue()).decode())
        return imgs
    except Exception as e:
        print(f"[CadAgent] render failed: {type(e).__name__}: {e}")
        return []


class CadAgent:
    def __init__(self, on_thought=None, on_status=None):
        # Claude writes build123d code far more reliably than small models.
        self.client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.model = os.getenv("CLAUDE_CAD_MODEL", "claude-opus-4-8")
        self.on_thought = on_thought  # Callback for streaming thoughts
        self.on_status = on_status  # Callback for retry status info

    async def _stream_script(self, current_prompt, attempt, max_retries):
        """Stream a build123d script from Claude, forwarding thinking to on_thought.
        Returns the raw text, or None on a transient error (caller should retry)."""
        raw_content = ""
        try:
            async with self.client.messages.stream(
                model=self.model,
                max_tokens=16000,  # room for complex scripts without being slow
                system=self.system_instruction,
                thinking={"type": "adaptive", "display": "summarized"},
                messages=[{"role": "user", "content": current_prompt}],
            ) as stream:
                async for event in stream:
                    if event.type == "content_block_delta":
                        d = event.delta
                        if d.type == "thinking_delta" and self.on_thought:
                            self.on_thought(d.thinking)
                        elif d.type == "text_delta":
                            raw_content += d.text
            return raw_content
        except (anthropic.APIStatusError, anthropic.APIConnectionError, httpx.HTTPError) as e:
            # Includes mid-stream connection drops (RemoteProtocolError / incomplete
            # chunked read) that leak through as raw httpx errors on long generations.
            wait = 5 * (attempt + 1)
            print(f"[CadAgent DEBUG] [WAIT] Transient API/connection error, retrying in {wait}s: {str(e)[:90]}", flush=True)
            if self.on_status:
                self.on_status({"status": "retrying", "attempt": attempt + 1,
                                "max_attempts": max_retries, "error": "Model busy, retrying…"})
            await asyncio.sleep(wait)
            return None

    async def _visual_compare(self, drawing_b64, drawing_media, render_b64s, script, notes=""):
        """Show Claude the original drawing next to renders of the generated model and
        ask whether they match. Returns {'match': bool, 'corrections': str}, or None on
        error (caller then keeps the model as-is)."""
        content = [
            {"type": "text", "text": "TARGET — the original 2D engineering drawing to reproduce:"},
            {"type": "image", "source": {"type": "base64", "media_type": drawing_media, "data": drawing_b64}},
            {"type": "text", "text": "RESULT — renders of the 3D model the script produced (isometric, then top):"},
        ]
        for b in render_b64s:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b}})
        content.append({"type": "text", "text": (
            "Does the 3D RESULT match the overall geometry of the TARGET drawing — correct number of "
            "bodies, overall shape, major features and proportions? Ignore colour, lighting and render "
            "quality. Reply with EXACTLY one of:\n"
            "MATCH\n"
            "MISMATCH: <specific, actionable corrections — which bodies/features are missing or wrong, "
            "e.g. 'should be a swept 90-degree elbow, not a flat plate; add the round flange on top and "
            "the hollow bore through it'>")})
        try:
            resp = await self.client.messages.create(
                model=self.model, max_tokens=1000,
                messages=[{"role": "user", "content": content}])
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
        except Exception as e:
            print(f"[CadAgent] visual compare failed: {type(e).__name__}: {e}")
            return None
        if "MISMATCH" in text.upper():
            corr = text.split(":", 1)[1].strip() if ":" in text else text
            return {"match": False, "corrections": corr}
        return {"match": True, "corrections": ""}

    async def _visual_review(self, render_b64s, request, script):
        """Render-based SELF-REVIEW for a text-generated part: a senior mechanical
        design engineer looks at renders of the built model and judges whether it
        correctly and professionally realises the request — catching wrong, crude,
        or incomplete geometry that the dimension check can't see. Returns
        {'match', 'corrections', 'correction_prompt'} or None on error."""
        content = [{"type": "text", "text": (
            f"A 3D part was generated for this request:\n\"{request}\"\n\n"
            "Below are renders of the ACTUAL model produced (isometric, then top). As a "
            "senior mechanical design engineer, judge whether the model correctly and "
            "PROFESSIONALLY realises the request: right overall form and features, sensible "
            "proportions, fillets where needed, nothing missing / crude / broken / "
            "floating. Ignore colour and lighting. Reply with EXACTLY one of:\n"
            "MATCH\n"
            "MISMATCH: <specific geometry problems and how to fix them — wrong or missing "
            "features, bad proportions, crude or incorrect shape>")}]
        for b in render_b64s:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b}})
        try:
            resp = await self.client.messages.create(
                model=self.model, max_tokens=1000,
                messages=[{"role": "user", "content": content}])
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
        except Exception as e:
            print(f"[CadAgent] visual review failed: {type(e).__name__}: {e}")
            return None
        if "MISMATCH" not in text.upper():
            return {"match": True, "corrections": "", "correction_prompt": ""}
        corr = text.split(":", 1)[1].strip() if ":" in text else text
        cp = (f"Your generated model does NOT correctly or professionally realise the "
              f"request \"{request}\". A senior design engineer reviewing a render of it found:\n"
              f"{corr}\n\nYour previous script:\n```python\n{script}\n```\n\n"
              "Return the FULL corrected build123d script that fixes these so the part is a "
              "correct, professionally-engineered realisation. Keep the build123d API rules "
              "and keep intended_bbox honest.")
        return {"match": False, "corrections": corr, "correction_prompt": cp}

    async def _read_drawing(self, image_b64, media_type, notes=""):
        """STAGE 1 of 2D->3D: a senior drafting engineer reads the drawing and writes a
        precise, structured BUILD SPEC for a CAD programmer who CANNOT see the drawing —
        separating 'understand the drawing' from 'write the code', which is where one-shot
        reconstruction fails. Returns the spec text, or '' on failure."""
        persona = (
            "You are a senior drafting / CAD engineer. You read a 2D engineering drawing and "
            "hand a precise, unambiguous BUILD SPEC to a CAD programmer who CANNOT see the "
            "drawing. Be concrete and complete; every dimension in millimetres.")
        content = [
            {"type": "text", "text": (
                "Read this engineering drawing and produce the build spec:\n"
                "1. PART TYPE and overall 3D form in ONE sentence (use the isometric / 3D / "
                "rendered view as ground truth for the shape if one is present).\n"
                "2. CONSTRUCTION METHOD per body: extrude / revolve / sweep / loft — with the "
                "base profile and the axis or path.\n"
                "3. BODIES & FEATURES: list EVERY body, hole, bore, boss, flange, fillet, "
                "chamfer, rib — each with its size and location.\n"
                "4. DIMENSIONS: every dimension you can read, each tied to its feature (mm): "
                "lengths, Ø diameters, R radii, bolt circles, hole patterns, thicknesses.\n"
                "5. Flag any dimension you had to infer. User notes: " + (notes or "(none)"))},
            {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_b64}},
        ]
        try:
            resp = await self.client.messages.create(
                model=self.model, max_tokens=1500, system=persona,
                messages=[{"role": "user", "content": content}])
            return "".join(b.text for b in resp.content if b.type == "text").strip()
        except Exception as e:
            print(f"[CadAgent] drawing read failed: {type(e).__name__}: {e}")
            return ""

    # Engineering interchange formats we emit from one build123d model
    # (text-to-cad inspired: STEP is the editable, parametric "source of truth";
    # STL/3MF feed slicers, GLB feeds the web viewer).
    EXPORT_FORMATS = ("step", "stl", "3mf", "glb")

    @staticmethod
    def _export_paths(stl_path):
        """Map the canonical STL output path to its sibling export paths."""
        base = os.path.splitext(stl_path)[0]
        return {"step": base + ".step", "stl": stl_path,
                "3mf": base + ".3mf", "glb": base + ".glb"}

    @classmethod
    def _export_epilogue(cls, stl_path):
        """Python appended to every generated script: re-export `result_part` to
        all engineering formats. Each export is isolated in try/except so an
        optional format (e.g. 3MF) can never abort a successful STEP/STL build.
        Paths are emitted with !r so Windows backslashes are escaped correctly."""
        p = cls._export_paths(stl_path)
        cq_step = os.path.splitext(stl_path)[0] + ".cqtmp.step"
        measure_path = os.path.splitext(stl_path)[0] + ".measure.json"
        return f'''

# === JARVIS multi-format export (STEP-first; text-to-cad inspired) ===
# `result_part` is defined by the generated model code above.
# Library-agnostic: if it's a CadQuery object, round-trip it through STEP into
# build123d so the exporters below work for EITHER kernel.
try:
    _jx_mod = type(result_part).__module__
except Exception:
    _jx_mod = ''
if 'cadquery' in _jx_mod:
    try:
        import cadquery as _jx_cq
        from build123d import import_step as _jx_import
        _jx_cq.exporters.export(result_part, {cq_step!r})
        result_part = _jx_import({cq_step!r})
        print('[JARVIS-EXPORT] normalized CadQuery -> build123d')
    except Exception as _jx_e:
        print('[JARVIS-EXPORT] CadQuery normalize failed:', _jx_e)
try:
    from build123d import export_step as _jx_step
    _jx_step(result_part, {p["step"]!r}); print("[JARVIS-EXPORT] step ok")
except Exception as _jx_e:
    print("[JARVIS-EXPORT] step failed:", _jx_e)
try:
    from build123d import export_stl as _jx_stl
    _jx_stl(result_part, {p["stl"]!r}); print("[JARVIS-EXPORT] stl ok")
except Exception as _jx_e:
    print("[JARVIS-EXPORT] stl failed:", _jx_e)
try:
    from build123d import Mesher as _JxMesher
    _jx_m = _JxMesher(); _jx_m.add_shape(result_part); _jx_m.write({p["3mf"]!r}); print("[JARVIS-EXPORT] 3mf ok")
except Exception as _jx_e:
    print("[JARVIS-EXPORT] 3mf failed:", _jx_e)
try:
    from build123d import export_gltf as _jx_glb
    _jx_glb(result_part, {p["glb"]!r}, binary=True); print("[JARVIS-EXPORT] glb ok")
except Exception as _jx_e:
    print("[JARVIS-EXPORT] glb failed:", _jx_e)

# === JARVIS dimensional verification (accuracy loop) ===
# Measure result_part's real overall bounding box (mm) and record it next to the
# model together with the model's stated `intended_bbox`, so the agent can detect
# a part that BUILT fine but came out the wrong SIZE and rebuild it. result_part
# is already normalized to build123d above, so .bounding_box() is available.
try:
    import json as _jx_json
    _jx_sz = result_part.bounding_box().size
    _jx_meas = {{"measured_bbox": {{"x": round(float(_jx_sz.X), 3),
                                    "y": round(float(_jx_sz.Y), 3),
                                    "z": round(float(_jx_sz.Z), 3)}}}}
    try:
        _jx_meas["intended_bbox"] = {{k: float(v) for k, v in intended_bbox.items()}}
    except Exception:
        _jx_meas["intended_bbox"] = None   # model didn't declare intent -> skip check
    # Mass properties (kernel-free): volume in mm^3 and center of mass. Mass for a
    # given material = volume_mm3 * density(g/cm^3) / 1000. Each guarded so a
    # property failure never blocks the measurement write.
    try:
        _jx_meas["volume_mm3"] = round(float(result_part.volume), 3)
    except Exception:
        _jx_meas["volume_mm3"] = None
    try:
        from build123d import CenterOf as _JxCenterOf
        _jx_com = result_part.center(_JxCenterOf.MASS)
        _jx_meas["center_of_mass"] = {{"x": round(float(_jx_com.X), 3),
                                       "y": round(float(_jx_com.Y), 3),
                                       "z": round(float(_jx_com.Z), 3)}}
    except Exception:
        _jx_meas["center_of_mass"] = None
    with open({measure_path!r}, "w") as _jx_mf:
        _jx_json.dump(_jx_meas, _jx_mf)
    print("[JARVIS-MEASURE]", _jx_meas)
except Exception as _jx_e:
    print("[JARVIS-MEASURE] failed:", _jx_e)
'''

    @classmethod
    def _collect_exports(cls, stl_path):
        """After a successful run, return {format: path} for every sidecar that
        actually got written (STEP-first ordering preserved for display)."""
        out = {}
        for fmt in cls.EXPORT_FORMATS:
            path = cls._export_paths(stl_path)[fmt]
            if os.path.exists(path):
                out[fmt] = path
        return out

    @staticmethod
    def _read_measurement(stl_path):
        """Read the .measure.json sidecar written by the export epilogue.
        Returns {'measured_bbox': {x,y,z}, 'intended_bbox': {x,y,z}|None} or None
        if the file is missing/unreadable (verification then degrades to a no-op)."""
        mpath = os.path.splitext(stl_path)[0] + ".measure.json"
        try:
            with open(mpath, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    @staticmethod
    def _print_analysis(stl_path):
        """Run DFM / printability analysis on the built STL so EVERY result carries
        print metrics (dims, mass, cost, time, overhang %, warnings) without a
        separate tool round-trip. Advisory only — printability flags are concerns,
        not build errors, so this never triggers a rebuild and never raises."""
        try:
            import print_analysis
            return print_analysis.analyze_stl(stl_path)
        except Exception as e:
            print(f"[CadAgent] print analysis skipped: {e}")
            return None

    @staticmethod
    def _dimension_drift(intended, measured, abs_tol=0.5, rel_tol=0.01):
        """Compare the model's intended overall bbox to the measured one and decide
        whether any axis drifted out of tolerance.

        Tolerance policy (the key design decision): an axis is "off" when its drift
        exceeds max(abs_tol, rel_tol * |intended|) — a 0.5 mm floor for small parts
        plus a 1% band so large parts aren't held to an unrealistic absolute number.

        Returns (max_drift_mm, worst_axis, details). max_drift==0 / worst_axis==None
        means "accept" (in tolerance, or data missing). `details` maps each axis to
        {intended, measured, drift, tol, off} for feedback to the model.

        NOTE: abs_tol / rel_tol encode JARVIS's accuracy standard — tune to taste
        (e.g. tighter for precision/CNC, looser for rough FDM)."""
        if not intended or not measured:
            return 0.0, None, {}
        worst = 0.0
        worst_axis = None
        details = {}
        for ax in ("x", "y", "z"):
            try:
                i = float(intended[ax])
                m = float(measured[ax])
            except (KeyError, TypeError, ValueError):
                continue
            drift = abs(i - m)
            tol = max(abs_tol, rel_tol * abs(i))
            off = drift > tol
            details[ax] = {"intended": i, "measured": m,
                           "drift": round(drift, 3), "tol": round(tol, 3), "off": off}
            if off and drift > worst:
                worst = drift
                worst_axis = ax
        return round(worst, 3), worst_axis, details

    def _verify_dimensions(self, output_stl, original_request):
        """Shared accuracy check used by generate / iterate / reverse. Compares the
        built part's measured bbox to the model's declared intent and returns
        (drift, axis, details, correction_prompt, properties).

        correction_prompt is None when the part is in tolerance (accept); otherwise
        it is feedback to feed back to the model for a size-corrected rebuild.
        properties carries volume/center-of-mass from the sidecar for the result."""
        measure = self._read_measurement(output_stl) or {}
        properties = {"volume_mm3": measure.get("volume_mm3"),
                      "center_of_mass": measure.get("center_of_mass")}
        drift, axis, details = self._dimension_drift(
            measure.get("intended_bbox") or {}, measure.get("measured_bbox") or {})
        if not axis:
            return drift, axis, details, None, properties
        det = details.get(axis, {})
        correction = f"""
The script ran successfully, but the part came out the WRONG SIZE.
On axis {axis.upper()}: you intended {det.get('intended')} mm but the built part
measured {det.get('measured')} mm (drift {det.get('drift')} mm, tolerance {det.get('tol')} mm).
Full comparison (intended vs measured, mm): {details}

Find the dimensional bug — a wrong extrude/Box amount, a mm/cm mix-up, an operation
that removed too much material, or a wrong radius — and FIX it so the measured
bounding box matches your intended_bbox. Keep `intended_bbox` honest and accurate.
Return the FULL corrected script only. Original request: {original_request}
"""
        return drift, axis, details, correction, properties

    # Class-level build123d cheat-sheet (shared by generate + iterate).
    system_instruction = """
You are a precise 3D CAD engineer writing build123d (Python) code in BUILDER mode.
Return the script inside a single ```python ... ``` code block (no other prose).
Dimensions in millimeters.

OUTPUT RULES
- DEFAULT to build123d: start with  from build123d import *
- Add: import math  (only if you need pi/sin/etc.)
- Assign the final solid to a variable named result_part.
- If using build123d, end with: export_stl(result_part, 'output.stl')
- (JARVIS auto-exports STEP/3MF/GLB from result_part afterwards — STEP is the
  primary editable engineering format, so make result_part a clean B-rep solid.)
- DECLARE INTENT (accuracy check): at module level, just before export, set
    intended_bbox = {"x": <overall_length_mm>, "y": <overall_width_mm>, "z": <overall_height_mm>}
  giving the part's TRUE target overall bounding-box size in mm (your design
  target, NOT a guess). JARVIS measures the built part and will ask you to fix it
  if the real size drifts from this — so keep these three numbers honest.

ALTERNATIVE KERNEL — CadQuery (you MAY use it instead of build123d when its
fluent API is easier for the shape; you know CadQuery very well):
- Start with: import cadquery as cq
- Build with the fluent API, e.g.:
    result_part = (cq.Workplane("XY").box(40, 30, 12)
                   .faces(">Z").workplane().hole(6)
                   .edges("|Z").fillet(2))
- Assign the final cq object (Workplane/Shape) to result_part.
- Do NOT call export_stl or any build123d function when using CadQuery — JARVIS
  detects the CadQuery object and exports it automatically. Use ONE kernel per
  script, never mix build123d and CadQuery in the same script.

BUILDER MODE PATTERN
with BuildPart() as part:
    with BuildSketch() as sk:      # 2D profile (XY plane by default)
        <2D objects>
    extrude(amount=<height>)       # make the sketch a solid
    <more 3D ops / holes / fillets>
result_part = part.part

USE EXACTLY THESE NAMES/ARGS — do NOT invent function names:
3D solids (inside BuildPart): Box(length, width, height), Cylinder(radius, height),
  Sphere(radius), Cone(bottom_radius, top_radius, height), Torus(major_radius, minor_radius)
2D shapes (inside BuildSketch): Circle(radius), Rectangle(width, height),
  RegularPolygon(radius, side_count), Polygon(*points), Ellipse(x_radius, y_radius),
  SlotOverall(width, height), Text(txt, font_size)
  >>> A HEXAGON is RegularPolygon(radius=R, side_count=6). There is NO `Hexagon`,
      NO `Polygon(sides=...)`, NO `RegularPolygon(num_sides=...)`.
Operations (lowercase functions): extrude(amount=h), revolve(axis=Axis.Z),
  loft(), sweep(), fillet(objects, radius=r), chamfer(objects, length=l),
  mirror(about=Plane.XZ), offset(amount=o), add(obj)
Holes (inside BuildPart, subtract automatically): Hole(radius, depth=None),
  CounterBoreHole(radius, counter_bore_radius, counter_bore_depth),
  CounterSinkHole(radius, counter_sink_radius)
Placement: with Locations((x,y,z), (x2,y2,z2)): <objects/holes>  # places copies
Selection: part.edges(), part.faces(); refine with .filter_by(Axis.Z),
  .group_by(Axis.Z)[-1], .sort_by(Axis.Z)

ROBUSTNESS
- fillet/chamfer crash if radius/length is too large — keep 0.5-2 mm unless sure.
- Produce ONE solid in result_part. Never leave it undefined.

QUALITY / FINISH (make parts look professionally engineered)
- Don't ship a bare primitive. Add the functional detail the object needs:
  holes, slots, ribs, gussets, lips, fillets, mounting bosses, ergonomic curves.
- Fillet outer edges (0.5-2mm) and add gussets/fillets at load-bearing junctions.
- Use realistic proportions; respect any stated material/printer constraints.
- Wrap fillet/chamfer in try/except so a finishing op never aborts the whole part:
    try: fillet(part.edges().filter_by(Axis.Z), radius=1)
    except Exception: pass

ENGINEERING KNOWLEDGE (apply these real-world standards)
- FDM tolerances: clearance/free fit ~0.4mm gap; sliding fit ~0.25mm; press fit ~0.1mm.
- Metric clearance (through) holes: M3=3.4, M4=4.5, M5=5.5, M6=6.6 mm.
- Heat-set insert holes (brass): M3≈4.0, M4≈5.6, M5≈6.4 mm diameter.
- Hex nut across-flats: M3=5.5, M4=7, M5=8, M6=10 mm (use RegularPolygon radius = AF/√3).
- Min printable wall ≈ 1.2mm (3 perimeters @0.4mm nozzle); avoid <0.8mm.
- Overhangs >45° need support — prefer chamfers over horizontal overhangs.
- Anisotropy: FDM parts are weak along layer lines; orient so the main load is in-plane,
  and add fillets/gussets at stressed corners (re-entrant corners crack).
- Add a small 0.4-0.6mm chamfer to bottom edges to counter elephant-foot.

EXAMPLE 1 - hex nut (M10):
from build123d import *
with BuildPart() as part:
    with BuildSketch() as sk:
        RegularPolygon(radius=9, side_count=6)
    extrude(amount=8)
    Hole(radius=5)
result_part = part.part
export_stl(result_part, 'output.stl')

EXAMPLE 2 - plate with two bolt holes:
from build123d import *
with BuildPart() as part:
    Box(40, 30, 4)
    with Locations((-12, 0, 0), (12, 0, 0)):
        Hole(radius=3)
result_part = part.part
export_stl(result_part, 'output.stl')

EXAMPLE 3 - rounded box:
from build123d import *
with BuildPart() as part:
    Box(20, 20, 20)
    fillet(part.edges(), radius=2)
result_part = part.part
export_stl(result_part, 'output.stl')

DIMENSIONING & TOLERANCING STANDARD (ASME Y14.5-2018)
You apply the following standard when you add dimensions, tolerances, datums, or
GD&T to a part or reason about fits. Honor Rule #1 (envelope of perfect form at
MMC), Rule #2 (RFS/RMB is the default), correct datum precedence and degrees of
freedom, and — critically — only put Ⓜ/Ⓛ on a position/feature-of-size-axis
tolerance, NEVER on a surface orientation, profile, circularity, cylindricity,
or runout. Concentricity and symmetry symbols were removed in 2018; use position
or profile instead. Full reference below:

""" + _ASME_GDT_REF

    async def reverse_engineer_prototype(self, image_b64: str, notes: str = "",
                                         media_type: str = "image/jpeg",
                                         output_dir: Optional[str] = None, mode: str = "photo"):
        """Image -> parametric build123d solid via Claude vision, then the same
        execute + multi-format export pipeline as generate_prototype.
        mode='photo': reverse-engineer a real physical part from a photo.
        mode='drawing': reconstruct from a 2D CAD/engineering drawing (orthographic
        views + dimensions) — cad3dify-style 2D->3D."""
        print(f"[CadAgent DEBUG] [START] Image->CAD (mode={mode}, notes='{notes[:60]}')")
        try:
            if output_dir:
                os.makedirs(output_dir, exist_ok=True)
                work_dir = output_dir
            else:
                import tempfile
                work_dir = tempfile.gettempdir()
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_stl = os.path.join(work_dir, f"reverse_{timestamp}.stl")
            script_path = os.path.join(work_dir, "current_design.py")

            if mode == "drawing":
                re_instructions = (
                    "2D-CAD-TO-3D TASK — this image is a 2D engineering/CAD DRAWING: orthographic "
                    "views, SECTION views (A-A), DETAIL views, dimensions, and often an ISOMETRIC / "
                    "pictorial / rendered 3D view. Reconstruct the COMPLETE 3D solid as a clean "
                    "PARAMETRIC build123d model.\n"
                    "1. FIRST locate any isometric / pictorial / rendered 3D view — that is the GROUND "
                    "TRUTH for the overall shape. Reproduce EVERY major body shown there. Do NOT "
                    "collapse the part into a single flat plate — that is the most common mistake.\n"
                    "2. Choose the construction method PER body: extrude (prismatic), REVOLVE "
                    "(round / axisymmetric parts), SWEEP along a path (pipes, ELBOWS, bent tubes, "
                    "ducts — take the cross-section from the SECTION view and the bend radius / "
                    "centreline from the curved view), or loft. A pipe elbow = a swept or revolved "
                    "tube WITH A WALL THICKNESS and usually a FLANGE at each end (each flange a plate "
                    "or disc with a bolt-hole pattern and a central bore).\n"
                    "3. Use the SECTION views for internal features: bore diameters, wall thickness, "
                    "counterbores. Use DETAIL views for local features (flange thickness, hole sizes).\n"
                    "4. READ THE DIMENSIONS printed on the drawing and use them EXACTLY (in mm) — every "
                    "diameter (Ø), radius (R), bolt-circle, hole pattern, and length. Infer any missing "
                    "dimension proportionally and note the assumption in a comment.\n"
                    "5. Start with a comment block listing each BODY and the key dimensions you used.\n"
                    "6. Build ONE combined result_part = the union of all bodies (e.g. swept duct + "
                    "both flanges + bolt holes + bore), matching BOTH the 3D view and all orthographic "
                    "/ section views. Follow the build123d API rules above.\n"
                    f"User notes about the drawing: {notes or '(none)'}"
                )
                # STAGE 1: read the drawing into a structured spec first, then build from
                # spec + image (separates 'understand the drawing' from 'write the code').
                print("[CadAgent DEBUG] [DRAW] reading drawing into a build spec…")
                if self.on_status:
                    self.on_status({"status": "generating", "attempt": 1,
                                    "max_attempts": 4, "error": "Reading the drawing…"})
                spec = await self._read_drawing(image_b64, media_type, notes)
                if spec:
                    print(f"[CadAgent DEBUG] [DRAW] spec extracted ({len(spec)} chars)")
                    re_instructions = (
                        "A senior drafting engineer has READ this drawing and extracted the "
                        "build spec below. Use it TOGETHER with the image — trust its feature "
                        "list and dimensions, and build EVERY body it lists.\n\n"
                        "=== BUILD SPEC FROM THE DRAWING ===\n" + spec
                        + "\n\n=== NOW BUILD IT ===\n" + re_instructions)
            else:
                re_instructions = (
                    "REVERSE ENGINEERING TASK — reconstruct the real physical part in this photo "
                    "into a clean, PARAMETRIC build123d solid.\n"
                    "1. Identify the part and its geometric features (overall body, holes, bosses, "
                    "slots, ribs, fillets, chamfers, threads).\n"
                    "2. Estimate real-world dimensions in MILLIMETERS. If a scale reference is visible "
                    "(ruler/caliper, a coin, a known Mx fastener, a fingertip ~16mm wide), use it for scale. "
                    "Otherwise assume typical real-world sizing for such a part.\n"
                    "3. Start the script with a comment block listing the ASSUMED key dimensions so the "
                    "user can correct them, e.g. # ASSUMED: outer_d=40, height=12, bore=8, ...\n"
                    "4. Reconstruct ONE clean result_part using parametric primitives + holes/fillets "
                    "(don't trace organic contours pixel-by-pixel). Follow all the build123d API rules above.\n"
                    f"User notes about the part: {notes or '(none)'}"
                )
            first_prompt = [
                {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_b64}},
                {"type": "text", "text": re_instructions},
            ]

            max_retries = 4 if mode == "drawing" else 3
            max_verify = 2
            verify_count = 0
            max_visual = 1 if mode == "drawing" else 0   # one render-compare-refine pass
            visual_count = 0
            current_prompt = first_prompt
            for attempt in range(max_retries):
                if self.on_status:
                    self.on_status({"status": "generating" if attempt == 0 else "retrying",
                                    "attempt": attempt + 1, "max_attempts": max_retries, "error": None})
                raw_content = await self._stream_script(current_prompt, attempt, max_retries)
                if raw_content is None:
                    continue
                if not raw_content:
                    return None
                code_match = re.search(r'```python(.*?)```', raw_content, re.DOTALL)
                if code_match:
                    code = code_match.group(1).strip()
                elif any(tok in raw_content for tok in ("build123d", "BuildPart", "result_part", "export_stl")):
                    code = raw_content.replace("```python", "").replace("```", "").strip()
                else:
                    return None
                safe_output_path = output_stl.replace("\\", "\\\\")
                with open(script_path, "w", encoding="utf-8") as f:
                    f.write(code.replace("output.stl", safe_output_path))
                    f.write(self._export_epilogue(output_stl))
                try:
                    proc = await asyncio.to_thread(subprocess.run, [sys.executable, script_path],
                                                   capture_output=True, text=True, timeout=120)
                    stderr = proc.stderr
                except Exception as e:
                    proc = type('obj', (object,), {'returncode': 1})(); stderr = str(e)
                if proc.returncode != 0:
                    if self.on_status:
                        self.on_status({"status": "retrying", "attempt": attempt + 1,
                                        "max_attempts": max_retries, "error": stderr.strip().split(chr(10))[-1][:100]})
                    current_prompt = (f"The reconstruction script failed:\n{stderr}\n\n"
                                      "Fix it using ONLY the real build123d API (RegularPolygon(radius,side_count); "
                                      "Box/Cylinder/Sphere; Hole inside BuildPart; result_part = part.part). "
                                      "Return the FULL corrected script only.")
                    continue
                if os.path.exists(output_stl):
                    # Accuracy verification (same loop as generate/iterate): a
                    # reconstruction should match the dimensions it declared/read.
                    drift, axis, details, correction, properties = \
                        self._verify_dimensions(output_stl, notes or "the reconstructed part")
                    if correction and verify_count < max_verify and attempt < max_retries - 1:
                        verify_count += 1
                        print(f"[CadAgent DEBUG] [VERIFY] reverse drift {drift}mm on {axis} "
                              f"— rebuild {verify_count}/{max_verify}")
                        if self.on_status:
                            self.on_status({"status": "verifying", "attempt": attempt + 1,
                                            "max_attempts": max_retries,
                                            "error": f"Size off by {drift}mm on {axis.upper()} — correcting"})
                        current_prompt = correction
                        continue
                    # VISUAL render-compare-refine (drawing mode): render the model and
                    # let Claude check it against the drawing; feed back any mismatch.
                    if mode == "drawing" and visual_count < max_visual and attempt < max_retries - 1:
                        renders = await asyncio.to_thread(_render_stl_b64, output_stl)
                        if renders:
                            verdict = await self._visual_compare(image_b64, media_type, renders, code, notes)
                            if verdict and not verdict["match"]:
                                visual_count += 1
                                print(f"[CadAgent DEBUG] [VISUAL] render != drawing — refine "
                                      f"{visual_count}/{max_visual}: {verdict['corrections'][:90]}")
                                if self.on_status:
                                    self.on_status({"status": "verifying", "attempt": attempt + 1,
                                                    "max_attempts": max_retries,
                                                    "error": "Comparing render to the drawing — refining shape"})
                                current_prompt = [
                                    {"type": "text", "text": "TARGET drawing to reproduce:"},
                                    {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_b64}},
                                    {"type": "text", "text": "Your previous script produced this 3D render:"},
                                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": renders[0]}},
                                    {"type": "text", "text": (
                                        f"The 3D model does NOT match the drawing:\n{verdict['corrections']}\n\n"
                                        f"Previous script:\n```python\n{code}\n```\n\n"
                                        "Return the FULL corrected build123d script so the 3D model matches "
                                        "the drawing. Keep the build123d API rules.")},
                                ]
                                continue
                    with open(output_stl, "rb") as f:
                        b64_stl = base64.b64encode(f.read()).decode('utf-8')
                    return {"format": "stl", "data": b64_stl, "file_path": output_stl,
                            "exports": self._collect_exports(output_stl),
                            "verification": {"drift_mm": drift, "axis": axis, "details": details},
                            "properties": properties,
                            "print_analysis": self._print_analysis(output_stl)}
                current_prompt = "The script ran but produced no output.stl. Ensure export_stl(result_part, 'output.stl')."
            if self.on_status:
                self.on_status({"status": "failed", "attempt": max_retries,
                                "max_attempts": max_retries, "error": "Reverse engineering failed"})
            return None
        except Exception as e:
            print(f"CadAgent reverse_engineer Error: {e}")
            import traceback; traceback.print_exc()
            return None

    async def generate_prototype(self, prompt: str, output_dir: Optional[str] = None):
        """
        Generates 3D geometry by asking Gemini for a script, then running it LOCALLY.
        Args:
            prompt: User's description of the model to generate.
            output_dir: Directory to save the script and STL. If None, uses temp dir.
        """
        print(f"[CadAgent DEBUG] [START] Generation started for: '{prompt}'")
        
        try:
            # Use provided output_dir or fall back to temp
            if output_dir:
                os.makedirs(output_dir, exist_ok=True)
                work_dir = output_dir
            else:
                import tempfile
                work_dir = tempfile.gettempdir()
            
            # Generate timestamped filename
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_stl = os.path.join(work_dir, f"output_{timestamp}.stl")
            script_path = os.path.join(work_dir, "current_design.py")

            max_retries = 3
            # Accuracy-verification rebuild budget (separate concept from the
            # crash-retry budget above): how many times we may rebuild a part that
            # BUILT successfully but came out the wrong SIZE before accepting it.
            max_verify = 2
            verify_count = 0
            max_visual = 1   # render-and-review passes (catch wrong / crude geometry)
            visual_count = 0
            current_prompt = (
                f"Design a refined, production-quality 3D model of: {prompt}.\n"
                "Make it look professionally engineered, not a crude primitive:\n"
                "- Use realistic, well-proportioned dimensions in mm.\n"
                "- Add the functional detail the object actually needs (holes, slots, ribs, "
                "gussets, lips, mounting features, rounded ergonomic forms) — not just a plain block.\n"
                "- Apply small fillets (0.5-2mm) to outer edges and chamfers where appropriate for a finished look.\n"
                "- Add fillets/gussets at load-bearing junctions for strength.\n"
                "Export to 'output.stl'."
            )
            
            for attempt in range(max_retries):
                print(f"[CadAgent DEBUG] Attempt {attempt + 1}/{max_retries}")
                
                # Emit status update
                if self.on_status:
                    status_info = {
                        "status": "generating" if attempt == 0 else "retrying",
                        "attempt": attempt + 1,
                        "max_attempts": max_retries,
                        "error": None
                    }
                    self.on_status(status_info)
                
                # 1. Ask Claude for the build123d script (streams thinking to UI).
                raw_content = await self._stream_script(current_prompt, attempt, max_retries)
                if raw_content is None:
                    continue  # transient error; already backed off
                
                if not raw_content:
                    print("[CadAgent DEBUG] [ERR] Empty response from model.")
                    return None

                # 2. Extract Code Block
                import re
                code_match = re.search(r'```python(.*?)```', raw_content, re.DOTALL)
                if code_match:
                    code = code_match.group(1).strip()
                else:
                    # Fallback: the model may have returned raw code without a fence.
                    print("[CadAgent DEBUG] [WARN] No ```python block found. Trying heuristic...")
                    if any(tok in raw_content for tok in ("build123d", "BuildPart", "result_part", "export_stl")):
                        code = raw_content.replace("```python", "").replace("```", "").strip()
                    else:
                        print("[CadAgent DEBUG] [ERR] Could not extract python code.")
                        return None
                
                # 3. Save to Local File in cad_outputs folder
                # Fix for Windows paths in python strings: escape backslashes
                safe_output_path = output_stl.replace("\\", "\\\\")
                
                with open(script_path, "w", encoding="utf-8") as f:
                    # Inject output path into the script
                    code_with_path = code.replace("output.stl", safe_output_path)
                    f.write(code_with_path)
                    # Append deterministic STEP-first multi-format export.
                    f.write(self._export_epilogue(output_stl))
                    
                print(f"[CadAgent DEBUG] [EXEC] Running local script: {script_path}")
                
                # 4. Execute Locally
                import subprocess
                import sys
                
                # Use the current Python interpreter (unified environment with build123d + mediapipe)
                try:
                    proc = await asyncio.to_thread(
                        subprocess.run,
                        [sys.executable, script_path],
                        capture_output=True,
                        text=True,
                        timeout=120
                    )
                    stdout, stderr = proc.stdout, proc.stderr
                except Exception as e:
                     print(f"[CadAgent DEBUG] [ERR] Subprocess run failed: {e}")
                     proc = type('obj', (object,), {'returncode': 1})()
                     stdout = ""
                     stderr = str(e)
                
                if proc.returncode != 0:
                    error_msg = stderr
                    # Extract a concise error message for display
                    error_lines = error_msg.strip().split('\n')
                    short_error = error_lines[-1][:100] if error_lines else "Unknown error"
                    print(f"[CadAgent DEBUG] [ERR] Script Execution Failed:\n{error_msg}")
                    
                    # Emit retry status with error
                    if self.on_status:
                        self.on_status({
                            "status": "retrying",
                            "attempt": attempt + 1,
                            "max_attempts": max_retries,
                            "error": short_error
                        })
                    
                    # Preparing feedback for next attempt (with API reminders)
                    current_prompt = f"""
The Python script you generated failed with this error:
{error_msg}

Fix it using ONLY the real build123d API. Common mistakes & corrections:
- A hexagon/polygon is `RegularPolygon(radius=R, side_count=N)` inside a BuildSketch,
  then `extrude(amount=H)`. There is NO `Hexagon`, NO `Polygon(sides=)`, NO `num_sides=`.
- Solids: Box(l,w,h), Cylinder(radius,height), Sphere(radius), Cone(r1,r2,h).
- Holes: `Hole(radius, depth=None)` inside BuildPart (subtracts automatically);
  position with `with Locations((x,y,z)): Hole(radius=..)`.
- fillet(part.edges(), radius=r) and chamfer(part.edges(), length=l) are lowercase.
- Must end with: result_part = part.part   then   export_stl(result_part, 'output.stl')

Return the FULL corrected script only. Original request: {prompt}
"""
                    continue # Retry loop
                
                print(f"[CadAgent DEBUG] [OK] Script executed successfully.")
                
                # 5. Read Output
                if os.path.exists(output_stl):
                    print(f"[CadAgent DEBUG] [file] '{output_stl}' found.")

                    # 5a. Accuracy verification: it BUILT — but is it the right SIZE?
                    # If a dimension drifted out of tolerance and we still have
                    # rebuild budget, feed the discrepancy back and rebuild.
                    drift, axis, details, correction, properties = \
                        self._verify_dimensions(output_stl, prompt)
                    if correction and verify_count < max_verify and attempt < max_retries - 1:
                        verify_count += 1
                        print(f"[CadAgent DEBUG] [VERIFY] drift {drift}mm on {axis} "
                              f"— rebuild {verify_count}/{max_verify}")
                        if self.on_status:
                            self.on_status({"status": "verifying", "attempt": attempt + 1,
                                            "max_attempts": max_retries,
                                            "error": f"Size off by {drift}mm on {axis.upper()} — correcting"})
                        current_prompt = correction
                        continue  # rebuild a size-corrected version

                    # 5b. Visual self-review: render the part and have a senior design
                    # engineer judge whether it correctly / professionally realises the
                    # request — refine if the geometry is wrong or crude (the size check
                    # can't see shape/feature errors).
                    if visual_count < max_visual and attempt < max_retries - 1:
                        renders = await asyncio.to_thread(_render_stl_b64, output_stl)
                        if renders:
                            verdict = await self._visual_review(renders, prompt, code)
                            if verdict and not verdict["match"]:
                                visual_count += 1
                                print(f"[CadAgent DEBUG] [VISUAL] geometry off — refine "
                                      f"{visual_count}/{max_visual}: {verdict['corrections'][:90]}")
                                if self.on_status:
                                    self.on_status({"status": "verifying", "attempt": attempt + 1,
                                                    "max_attempts": max_retries,
                                                    "error": "Reviewing the geometry — refining"})
                                current_prompt = verdict["correction_prompt"]
                                continue

                    with open(output_stl, "rb") as f:
                        stl_data = f.read()

                    import base64
                    b64_stl = base64.b64encode(stl_data).decode('utf-8')

                    return {
                        "format": "stl",
                        "data": b64_stl,
                        "file_path": output_stl,
                        "exports": self._collect_exports(output_stl),
                        "verification": {"drift_mm": drift, "axis": axis, "details": details},
                        "properties": properties,
                        "print_analysis": self._print_analysis(output_stl),
                    }
                else:
                     print(f"[CadAgent DEBUG] [ERR] '{output_stl}' was not generated.")
                     # If script ran but no output, treat as failure and retry?
                     # Ideally yes.
                     current_prompt = f"The script executed successfully but 'output.stl' was not found. Ensure you call `export_stl(result_part, 'output.stl')` at the end."
                     continue

            # If loop finishes without success
            print("[CadAgent DEBUG] [ERR] All attempts failed.")
            if self.on_status:
                self.on_status({
                    "status": "failed",
                    "attempt": max_retries,
                    "max_attempts": max_retries,
                    "error": "All generation attempts failed"
                })
            return None

        except Exception as e:
            print(f"CadAgent Error: {e}")
            import traceback
            traceback.print_exc()
            return None

    async def iterate_prototype(self, prompt: str, output_dir: Optional[str] = None):
        """
        Iterates on the existing design by reading 'current_design.py' and applying changes.
        Args:
            prompt: User's description of the changes to make.
            output_dir: Directory containing existing script and where to save new STL.
        """
        print(f"[CadAgent DEBUG] [START] Iteration started for: '{prompt}'")
        
        # Use provided output_dir or fall back to temp
        if output_dir:
            os.makedirs(output_dir, exist_ok=True)
            work_dir = output_dir
        else:
            import tempfile
            work_dir = tempfile.gettempdir()
        
        # Generate timestamped filename for the output
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        script_path = os.path.join(work_dir, "current_design.py")
        output_stl = os.path.join(work_dir, f"output_{timestamp}.stl")
        
        existing_code = ""
        
        if os.path.exists(script_path):
            with open(script_path, "r", encoding="utf-8") as f:
                existing_code = f.read()
            
            # Sanitize existing code: replace any absolute paths with 'output.stl'
            # This prevents the LLM from seeing/reproducing Windows paths that cause Unicode escape errors
            import re
            # Match both escaped (\\) and unescaped (\) Windows paths to output.stl
            existing_code = re.sub(
                r"['\"]C:\\\\?Users\\\\?[^'\"]+\\\\?output[^'\"]*\.stl['\"]",
                "'output.stl'",
                existing_code
            )
            # Also handle forward-slash variants
            existing_code = re.sub(
                r"['\"]C:/Users/[^'\"]+/output[^'\"]*\.stl['\"]",
                "'output.stl'",
                existing_code
            )
        else:
             print("[CadAgent DEBUG] [WARN] No existing script found. Falling back to fresh generation.")
             return await self.generate_prototype(prompt)

        try:

            max_retries = 3
            max_verify = 2
            verify_count = 0
            current_prompt = f"""
You are iterating on an existing 3D model script.

Current Python Code:
```python
{existing_code}
```

User Request: {prompt}

Task: Rewrite the code to satisfy the user's request while maintaining the rest of the model structure.
Ensure you still export to 'output.stl'.
"""
            
            for attempt in range(max_retries):
                print(f"[CadAgent DEBUG] Iteration Attempt {attempt + 1}/{max_retries}")
                
                # Emit status update
                if self.on_status:
                    status_info = {
                        "status": "generating" if attempt == 0 else "retrying",
                        "attempt": attempt + 1,
                        "max_attempts": max_retries,
                        "error": None
                    }
                    self.on_status(status_info)
                
                # 1. Ask Claude for the build123d script (streams thinking to UI).
                raw_content = await self._stream_script(current_prompt, attempt, max_retries)
                if raw_content is None:
                    continue  # transient error; already backed off
                
                if not raw_content:
                    print("[CadAgent DEBUG] [ERR] Empty response from model.")
                    return None

                # 2. Extract Code Block
                import re
                code_match = re.search(r'```python(.*?)```', raw_content, re.DOTALL)
                if code_match:
                    code = code_match.group(1).strip()
                else:
                    # Fallback: the model may have returned raw code without a fence.
                    print("[CadAgent DEBUG] [WARN] No ```python block found. Trying heuristic...")
                    if any(tok in raw_content for tok in ("build123d", "BuildPart", "result_part", "export_stl")):
                        code = raw_content.replace("```python", "").replace("```", "").strip()
                    else:
                        print("[CadAgent DEBUG] [ERR] Could not extract python code.")
                        return None
                
                # 3. Save to Local File in cad_outputs folder
                # Overwrite the script so the next iteration builds on this one
                
                # Fix for Windows paths in python strings: escape backslashes
                safe_output_path = output_stl.replace("\\", "\\\\")
                
                with open(script_path, "w", encoding="utf-8") as f:
                    # Inject output path into the script
                    code_with_path = code.replace("output.stl", safe_output_path)
                    f.write(code_with_path)
                    # Append deterministic STEP-first multi-format export.
                    f.write(self._export_epilogue(output_stl))
                    
                print(f"[CadAgent DEBUG] [EXEC] Running local script: {script_path}")
                
                # 4. Execute Locally
                import subprocess
                import sys
                
                # Use asyncio.to_thread for Windows compatibility (asyncio.create_subprocess_exec
                # throws NotImplementedError on Windows with certain event loop policies)
                try:
                    proc = await asyncio.to_thread(
                        subprocess.run,
                        [sys.executable, script_path],
                        capture_output=True,
                        text=True,
                        timeout=120
                    )
                    stdout, stderr = proc.stdout, proc.stderr
                except Exception as e:
                    print(f"[CadAgent DEBUG] [ERR] Subprocess run failed: {e}")
                    proc = type('obj', (object,), {'returncode': 1})()
                    stdout = ""
                    stderr = str(e)
                
                if proc.returncode != 0:
                    error_msg = stderr
                    print(f"[CadAgent DEBUG] [ERR] Script Execution Failed:\n{error_msg}")
                    
                    # Preparing feedback for next attempt
                    current_prompt = f"""
The updated Python script you generated failed to execute with the following error:
{error_msg}

Please fix the code to resolve this error. Return the full corrected script. 
Ensure you still export to 'output.stl'.
"""
                    continue # Retry loop
                
                print(f"[CadAgent DEBUG] [OK] Script executed successfully.")
                
                # 5. Read Output
                if os.path.exists(output_stl):
                    print(f"[CadAgent DEBUG] [file] '{output_stl}' found.")

                    # 5a. Accuracy verification (same loop as generate): did the
                    # iteration keep the part's intended dimensions?
                    drift, axis, details, correction, properties = \
                        self._verify_dimensions(output_stl, prompt)
                    if correction and verify_count < max_verify and attempt < max_retries - 1:
                        verify_count += 1
                        print(f"[CadAgent DEBUG] [VERIFY] iterate drift {drift}mm on {axis} "
                              f"— rebuild {verify_count}/{max_verify}")
                        if self.on_status:
                            self.on_status({"status": "verifying", "attempt": attempt + 1,
                                            "max_attempts": max_retries,
                                            "error": f"Size off by {drift}mm on {axis.upper()} — correcting"})
                        current_prompt = correction
                        continue

                    with open(output_stl, "rb") as f:
                        stl_data = f.read()

                    import base64
                    b64_stl = base64.b64encode(stl_data).decode('utf-8')

                    return {
                        "format": "stl",
                        "data": b64_stl,
                        "file_path": output_stl,
                        "exports": self._collect_exports(output_stl),
                        "verification": {"drift_mm": drift, "axis": axis, "details": details},
                        "properties": properties,
                        "print_analysis": self._print_analysis(output_stl),
                    }
                else:
                     print(f"[CadAgent DEBUG] [ERR] '{output_stl}' was not generated.")
                     current_prompt = f"The script executed successfully but '{output_stl}' was not found. Ensure you call `export_stl(result_part, 'output.stl')` at the end."
                     continue

            # If loop finishes without success
            print("[CadAgent DEBUG] [ERR] All attempts failed.")
            if self.on_status:
                self.on_status({
                    "status": "failed",
                    "attempt": max_retries,
                    "max_attempts": max_retries,
                    "error": "All iteration attempts failed"
                })
            return None

        except Exception as e:
            print(f"CadAgent Error: {e}")
            import traceback
            traceback.print_exc()
            return None

