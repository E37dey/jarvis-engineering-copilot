import os
import json
import asyncio
from datetime import datetime
from google import genai
from google.genai import types
from dotenv import load_dotenv
from pydantic import BaseModel, Field
from typing import List, Optional

load_dotenv()

class CadAgent:
    def __init__(self, on_thought=None, on_status=None):
        self.client = genai.Client(http_options={"api_version": "v1beta"}, api_key=os.getenv("GEMINI_API_KEY"))
        # gemini-2.5-flash works on free tier (gemini-3-pro is limit:0 -> 429).
        # Override with GEMINI_CAD_MODEL if you have a paid key.
        self.model = os.getenv("GEMINI_CAD_MODEL", "gemini-2.5-flash")
        self.on_thought = on_thought  # Callback for streaming thoughts 
        self.on_status = on_status  # Callback for retry status info
        
        self.system_instruction = """
You are a precise 3D CAD engineer writing build123d (Python) code in BUILDER mode.
Return the script inside a single ```python ... ``` code block (no other prose).
Dimensions in millimeters.

OUTPUT RULES
- Start with: from build123d import *
- Add: import math  (only if you need pi/sin/etc.)
- Assign the final solid to a variable named result_part.
- End with: export_stl(result_part, 'output.stl')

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
            current_prompt = f"You are a build123d expert. Write a generic python script to create a 3D model of: {prompt}. Ensure you export to 'output.stl'. Unscaled."
            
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
                
                # 1. Ask Gemini for the code with streaming and thinking.
                # Transient server errors (429 rate limit / 503 high demand) are common
                # on the free tier — back off and retry instead of failing the whole job.
                raw_content = ""
                try:
                    stream = await self.client.aio.models.generate_content_stream(
                        model=self.model,
                        contents=current_prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=self.system_instruction,
                            temperature=1.0,
                            thinking_config=types.ThinkingConfig(include_thoughts=True)
                        )
                    )
                    # NOTE: the API call actually executes during iteration, so the
                    # transient-error handling must wrap the async-for too.
                    async for chunk in stream:
                        if chunk.candidates and chunk.candidates[0].content and chunk.candidates[0].content.parts:
                            for part in chunk.candidates[0].content.parts:
                                if not part.text:
                                    continue
                                elif part.thought:
                                    if self.on_thought:
                                        self.on_thought(part.text)
                                else:
                                    raw_content += part.text
                except Exception as api_err:
                    msg = str(api_err)
                    if ("429" in msg or "503" in msg or "RESOURCE_EXHAUSTED" in msg or "UNAVAILABLE" in msg):
                        wait = 6 * (attempt + 1)
                        print(f"[CadAgent DEBUG] [WAIT] Transient API error, retrying in {wait}s: {msg[:90]}")
                        if self.on_status:
                            self.on_status({"status": "retrying", "attempt": attempt + 1,
                                            "max_attempts": max_retries, "error": "Model busy, retrying…"})
                        await asyncio.sleep(wait)
                        continue
                    raise
                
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
                        "file_path": output_stl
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
                
                # 1. Ask Gemini for the code with streaming and thinking.
                # Transient server errors (429 rate limit / 503 high demand) are common
                # on the free tier — back off and retry instead of failing the whole job.
                raw_content = ""
                try:
                    stream = await self.client.aio.models.generate_content_stream(
                        model=self.model,
                        contents=current_prompt,
                        config=types.GenerateContentConfig(
                            system_instruction=self.system_instruction,
                            temperature=1.0,
                            thinking_config=types.ThinkingConfig(include_thoughts=True)
                        )
                    )
                    # NOTE: the API call actually executes during iteration, so the
                    # transient-error handling must wrap the async-for too.
                    async for chunk in stream:
                        if chunk.candidates and chunk.candidates[0].content and chunk.candidates[0].content.parts:
                            for part in chunk.candidates[0].content.parts:
                                if not part.text:
                                    continue
                                elif part.thought:
                                    if self.on_thought:
                                        self.on_thought(part.text)
                                else:
                                    raw_content += part.text
                except Exception as api_err:
                    msg = str(api_err)
                    if ("429" in msg or "503" in msg or "RESOURCE_EXHAUSTED" in msg or "UNAVAILABLE" in msg):
                        wait = 6 * (attempt + 1)
                        print(f"[CadAgent DEBUG] [WAIT] Transient API error, retrying in {wait}s: {msg[:90]}")
                        if self.on_status:
                            self.on_status({"status": "retrying", "attempt": attempt + 1,
                                            "max_attempts": max_retries, "error": "Model busy, retrying…"})
                        await asyncio.sleep(wait)
                        continue
                    raise
                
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
                        "file_path": output_stl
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

