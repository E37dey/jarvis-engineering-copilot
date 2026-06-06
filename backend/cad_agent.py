import os
import json
import asyncio
import re
import base64
import subprocess
import sys
from datetime import datetime
import anthropic
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import List, Optional

load_dotenv()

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
                max_tokens=8000,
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
        except (anthropic.RateLimitError, anthropic.InternalServerError, anthropic.APIStatusError) as e:
            wait = 5 * (attempt + 1)
            print(f"[CadAgent DEBUG] [WAIT] Transient API error, retrying in {wait}s: {str(e)[:90]}", flush=True)
            if self.on_status:
                self.on_status({"status": "retrying", "attempt": attempt + 1,
                                "max_attempts": max_retries, "error": "Model busy, retrying…"})
            await asyncio.sleep(wait)
            return None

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
"""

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
                    "2D-CAD-TO-3D TASK — this image is a 2D engineering/CAD DRAWING (orthographic "
                    "views and/or dimensions). Reconstruct the exact 3D solid it describes as a "
                    "clean PARAMETRIC build123d model.\n"
                    "1. Read the views (front/top/side/section) and figure out the 3D form they imply.\n"
                    "2. READ THE DIMENSIONS printed on the drawing and use them EXACTLY (in mm). If a "
                    "dimension is missing, infer it proportionally and note the assumption in a comment.\n"
                    "3. Start with a comment block listing the dimensions you used so the user can verify.\n"
                    "4. Build ONE clean result_part (primitives + holes/fillets/extrudes/revolves) that "
                    "matches ALL given views. Follow the build123d API rules above.\n"
                    f"User notes about the drawing: {notes or '(none)'}"
                )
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

            max_retries = 3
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
                with open(script_path, "w") as f:
                    f.write(code.replace("output.stl", safe_output_path))
                    f.write(self._export_epilogue(output_stl))
                try:
                    proc = await asyncio.to_thread(subprocess.run, [sys.executable, script_path],
                                                   capture_output=True, text=True)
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
                    with open(output_stl, "rb") as f:
                        b64_stl = base64.b64encode(f.read()).decode('utf-8')
                    return {"format": "stl", "data": b64_stl, "file_path": output_stl,
                            "exports": self._collect_exports(output_stl)}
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
                
                with open(script_path, "w") as f:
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
                        text=True
                    )
                    stdout, stderr = proc.stdout, proc.stderr
                except Exception as e:
                     print(f"[CadAgent DEBUG] [ERR] Subprocess run failed: {e}")
                     proc = type('obj', (object,), {'returncode': 1})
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
                    with open(output_stl, "rb") as f:
                        stl_data = f.read()
                        
                    import base64
                    b64_stl = base64.b64encode(stl_data).decode('utf-8')
                    
                    return {
                        "format": "stl",
                        "data": b64_stl,
                        "file_path": output_stl,
                        "exports": self._collect_exports(output_stl),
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
            with open(script_path, "r") as f:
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
                
                with open(script_path, "w") as f:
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
                        text=True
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
                    with open(output_stl, "rb") as f:
                        stl_data = f.read()
                        
                    import base64
                    b64_stl = base64.b64encode(stl_data).decode('utf-8')
                    
                    return {
                        "format": "stl",
                        "data": b64_stl,
                        "file_path": output_stl,
                        "exports": self._collect_exports(output_stl),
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

