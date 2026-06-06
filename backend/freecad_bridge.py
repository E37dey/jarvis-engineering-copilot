"""
freecad_bridge.py — drive the locally-installed FreeCAD as an external engine.

FreeCAD is a full parametric CAD app (LGPL). We never embed it; we call it as a
separate process, which is license-clean and keeps it out of the Electron bundle:

- open_gui(path):  launch the FreeCAD editor on a model for manual parametric work.
- convert(src, target_ext):  headless format conversion via freecadcmd — STEP/IGES/
  BREP interchange, and (the useful one) STL MESH -> solid STEP, which turns a scan
  / reverse-engineered mesh into a real B-rep solid build123d can't produce alone.

Paths are resolved from the standard install dir; everything runs in a worker
thread (callers use asyncio.to_thread) so the audio loop never blocks.
"""
import os
import glob
import sys
import subprocess
import tempfile

_BREP_EXT = (".step", ".stp", ".iges", ".igs", ".brep", ".brp")
_MESH_EXT = (".stl", ".obj")


def _find(exe_name):
    """Locate a FreeCAD executable across common install locations."""
    direct = []
    for base in (r"C:\Program Files", r"C:\Program Files (x86)"):
        direct += glob.glob(os.path.join(base, "FreeCAD*", "bin", exe_name))
    if direct:
        return sorted(direct)[-1]  # newest-looking
    # PATH fallback (Linux/mac or PATH installs)
    from shutil import which
    return which(exe_name.replace(".exe", ""))


def freecadcmd_path():
    return _find("freecadcmd.exe")


def freecad_gui_path():
    return _find("freecad.exe")


def available():
    return bool(freecadcmd_path())


def open_gui(path):
    """Launch the FreeCAD GUI on `path` (non-blocking). Returns a status string."""
    gui = freecad_gui_path()
    if not gui:
        return "FreeCAD is not installed, Sir."
    if not path or not os.path.exists(path):
        return f"Nothing to open — file not found: {path}"
    try:
        subprocess.Popen([gui, path])
        return f"Opened {os.path.basename(path)} in FreeCAD, Sir."
    except Exception as e:
        return f"Failed to launch FreeCAD: {e}"


_EXPORT_METHOD = {
    "step": "exportStep", "stp": "exportStep",
    "iges": "exportIges", "igs": "exportIges",
    "brep": "exportBrep", "brp": "exportBrep",
}


def _convert_script(src, out, src_ext, target_ext):
    """Build the FreeCAD Python script for the requested conversion."""
    src_r, out_r = repr(src), repr(out)
    method = _EXPORT_METHOD.get(target_ext, "exportStep")
    if src_ext in _MESH_EXT:
        # Mesh -> shape -> solid -> export (turn a scan/mesh into a real solid).
        return (
            "import Mesh, Part\n"
            f"m = Mesh.Mesh({src_r})\n"
            "shape = Part.Shape()\n"
            "shape.makeShapeFromMesh(m.Topology, 0.10)\n"
            "try:\n"
            "    shape = shape.removeSplitter()\n"
            "except Exception: pass\n"
            "try:\n"
            "    solid = Part.makeSolid(shape)\n"
            "except Exception:\n"
            "    solid = shape\n"
            f"solid.{method}({out_r})\n"
            "print('FC_OK')\n"
        )
    # B-rep source: read and re-export to the target format.
    return (
        "import Part\n"
        "shape = Part.Shape()\n"
        f"shape.read({src_r})\n"
        f"shape.{method}({out_r})\n"
        "print('FC_OK')\n"
    )


def convert(src, target_ext, out_dir=None, timeout=180):
    """Convert `src` to `target_ext` (e.g. 'iges', 'step', 'brep') via freecadcmd.
    Returns {'out': path} or {'error': msg}."""
    cmd = freecadcmd_path()
    if not cmd:
        return {"error": "FreeCAD is not installed."}
    if not src or not os.path.exists(src):
        return {"error": f"Source file not found: {src}"}
    target_ext = target_ext.lower().lstrip(".")
    src_ext = os.path.splitext(src)[1].lower()
    if ("." + target_ext) not in (_BREP_EXT + _MESH_EXT):
        return {"error": f"Unsupported target format: {target_ext}"}
    out_dir = out_dir or os.path.dirname(src)
    out = os.path.join(out_dir, os.path.splitext(os.path.basename(src))[0] + "." + target_ext)
    script_text = _convert_script(src, out, src_ext, target_ext)
    try:
        with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as f:
            f.write(script_text)
            script_path = f.name
        proc = subprocess.run([cmd, script_path], capture_output=True, text=True, timeout=timeout)
        out_ok = os.path.exists(out) and "FC_OK" in (proc.stdout or "")
        try:
            os.unlink(script_path)
        except Exception:
            pass
        if out_ok:
            return {"out": out}
        return {"error": (proc.stderr or proc.stdout or "FreeCAD conversion failed")[-300:]}
    except subprocess.TimeoutExpired:
        return {"error": "FreeCAD conversion timed out."}
    except Exception as e:
        return {"error": str(e)}
