import asyncio
import base64
import io
import os
import sys
import traceback
from dotenv import load_dotenv
import cv2
import pyaudio
import PIL.Image
import mss
import argparse
from voice_agent import JarvisVoice
import math
import struct
import time

from google import genai
from google.genai import types

if sys.version_info < (3, 11, 0):
    import taskgroup, exceptiongroup
    asyncio.TaskGroup = taskgroup.TaskGroup
    asyncio.ExceptionGroup = exceptiongroup.ExceptionGroup

from tools import tools_list

FORMAT = pyaudio.paInt16
CHANNELS = 1
SEND_SAMPLE_RATE = 16000
RECEIVE_SAMPLE_RATE = 24000
CHUNK_SIZE = 1024

# Half-cascade "live" model (NOT native-audio): far more reliable at function
# calling and far fewer 1011 internal errors. We discard Gemini's audio and speak
# via ElevenLabs, so native-audio gave us its instability with none of its benefit.
# Native-audio threw 1011 on text/tool turns, killing the session repeatedly.
MODEL = os.getenv("GEMINI_LIVE_MODEL", "models/gemini-3.1-flash-live-preview")
DEFAULT_MODE = "camera"

load_dotenv()
client = genai.Client(http_options={"api_version": "v1beta"}, api_key=os.getenv("GEMINI_API_KEY"))

# Function definitions
generate_cad = {
    "name": "generate_cad",
    "description": "Generates a 3D CAD model based on a prompt.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "prompt": {"type": "STRING", "description": "The description of the object to generate."}
        },
        "required": ["prompt"]
    },
    "behavior": "NON_BLOCKING"
}

run_web_agent = {
    "name": "run_web_agent",
    "description": "Opens a web browser and performs a task according to the prompt.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "prompt": {"type": "STRING", "description": "The detailed instructions for the web browser agent."}
        },
        "required": ["prompt"]
    },
    "behavior": "NON_BLOCKING"
}

create_project_tool = {
    "name": "create_project",
    "description": "Creates a new project folder to organize files.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "name": {"type": "STRING", "description": "The name of the new project."}
        },
        "required": ["name"]
    }
}

switch_project_tool = {
    "name": "switch_project",
    "description": "Switches the current active project context.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "name": {"type": "STRING", "description": "The name of the project to switch to."}
        },
        "required": ["name"]
    }
}

list_projects_tool = {
    "name": "list_projects",
    "description": "Lists all available projects.",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
    }
}

list_smart_devices_tool = {
    "name": "list_smart_devices",
    "description": "Lists all available smart home devices (lights, plugs, etc.) on the network.",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
    }
}

control_light_tool = {
    "name": "control_light",
    "description": "Controls a smart light device.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "target": {
                "type": "STRING",
                "description": "The IP address of the device to control. Always prefer the IP address over the alias for reliability."
            },
            "action": {
                "type": "STRING",
                "description": "The action to perform: 'turn_on', 'turn_off', or 'set'."
            },
            "brightness": {
                "type": "INTEGER",
                "description": "Optional brightness level (0-100)."
            },
            "color": {
                "type": "STRING",
                "description": "Optional color name (e.g., 'red', 'cool white') or 'warm'."
            }
        },
        "required": ["target", "action"]
    }
}

discover_printers_tool = {
    "name": "discover_printers",
    "description": "Discovers 3D printers available on the local network.",
    "parameters": {
        "type": "OBJECT",
        "properties": {},
    }
}

print_stl_tool = {
    "name": "print_stl",
    "description": "Prints an STL file to a 3D printer. Handles slicing the STL to G-code and uploading to the printer.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "stl_path": {"type": "STRING", "description": "Path to STL file, or 'current' for the most recent CAD model."},
            "printer": {"type": "STRING", "description": "Printer name or IP address."},
            "profile": {"type": "STRING", "description": "Optional slicer profile name."}
        },
        "required": ["stl_path", "printer"]
    }
}

get_print_status_tool = {
    "name": "get_print_status",
    "description": "Gets the current status of a 3D printer including progress, time remaining, and temperatures.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "printer": {"type": "STRING", "description": "Printer name or IP address."}
        },
        "required": ["printer"]
    }
}

iterate_cad_tool = {
    "name": "iterate_cad",
    "description": "Modifies or iterates on the current CAD design based on user feedback. Use this when the user asks to adjust, change, modify, or iterate on the existing 3D model (e.g., 'make it taller', 'add a handle', 'reduce the thickness').",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "prompt": {"type": "STRING", "description": "The changes or modifications to apply to the current design."}
        },
        "required": ["prompt"]
    },
    "behavior": "NON_BLOCKING"
}

remember_tool = {
    "name": "remember",
    "description": "Save an important fact, preference, or spec to long-term memory so you recall it in future sessions. Use whenever the user states a preference ('I print in PETG', 'my printer bed is 220x220mm', 'I prefer metric'), gives a spec worth keeping, or explicitly asks you to remember something.",
    "parameters": {
        "type": "OBJECT",
        "properties": {
            "fact": {"type": "STRING", "description": "The fact or preference to remember, phrased concisely (e.g. 'User prints in PETG')."}
        },
        "required": ["fact"]
    }
}

launch_app_tool = {
    "name": "launch_app",
    "description": "Open an application, file, or URL on the user's computer (e.g. 'Fusion 360', 'OrcaSlicer', a slicer, a browser, a folder path). Use when the user asks to open/launch/start a program.",
    "parameters": {"type": "OBJECT", "properties": {
        "name": {"type": "STRING", "description": "Application name, file path, or URL to open."}}, "required": ["name"]}
}
run_command_tool = {
    "name": "run_command",
    "description": "Run a shell/terminal command on the user's computer and return its output. Use for system tasks the user asks for (listing files, git, system info). The user must confirm before it runs.",
    "parameters": {"type": "OBJECT", "properties": {
        "command": {"type": "STRING", "description": "The exact shell command to execute."}}, "required": ["command"]}
}
open_path_tool = {
    "name": "open_path",
    "description": "Reveal a file or folder in the OS file manager (open it).",
    "parameters": {"type": "OBJECT", "properties": {
        "path": {"type": "STRING", "description": "Absolute path to the file or folder."}}, "required": ["path"]}
}
analyze_screen_tool = {
    "name": "analyze_screen",
    "description": "Take a screenshot of the user's screen and analyse it. Use when the user asks 'look at my screen', 'what's on my screen', 'help me with what I'm looking at', or to read an error/CAD/editor on screen.",
    "parameters": {"type": "OBJECT", "properties": {
        "question": {"type": "STRING", "description": "What to look for or answer about the screen (optional)."}}}
}
look_at_camera_tool = {
    "name": "look_at_camera",
    "description": "Look through the user's WEBCAM and identify what they are showing you in real time. Use when the user holds something up and asks 'what is this?', 'identify this', 'what am I holding', or 'look at this part'. Requires the camera to be on.",
    "parameters": {"type": "OBJECT", "properties": {
        "question": {"type": "STRING", "description": "What to identify or answer about the camera view (optional)."}}}
}

save_skill_tool = {
    "name": "save_skill",
    "description": "Save a reusable skill/procedure you've learned so you can reuse and improve it later (Hermes-style self-improving skills). Use after figuring out a multi-step approach worth keeping (e.g. 'design a parametric enclosure', 'prep a model for printing').",
    "parameters": {"type": "OBJECT", "properties": {
        "name": {"type": "STRING", "description": "Short skill name."},
        "description": {"type": "STRING", "description": "One line: what the skill does / when to use it."},
        "procedure": {"type": "STRING", "description": "The step-by-step procedure to follow."}}, "required": ["name", "description", "procedure"]}
}
schedule_task_tool = {
    "name": "schedule_task",
    "description": "Schedule a task to run later, unattended (Hermes-style cron). When it's due, you'll be prompted to carry it out automatically. Use for reminders or recurring checks ('in 30 minutes check the print', 'remind me to order M3 bolts').",
    "parameters": {"type": "OBJECT", "properties": {
        "task": {"type": "STRING", "description": "What to do when the task is due."},
        "minutes_from_now": {"type": "NUMBER", "description": "Delay in minutes before the task runs."}}, "required": ["task", "minutes_from_now"]}
}
spawn_subagent_tool = {
    "name": "spawn_subagent",
    "description": "Delegate a self-contained sub-task to an isolated sub-agent and get its result back (Hermes-style parallel subagents). Use for research, analysis, or a focused side-computation while you continue.",
    "parameters": {"type": "OBJECT", "properties": {
        "task": {"type": "STRING", "description": "The self-contained task for the sub-agent."}}, "required": ["task"]}
}
generate_lattice_tool = {
    "name": "generate_lattice",
    "description": "Generate a generative/additive LATTICE block — a TPMS infill (gyroid or schwarz) for lightweighting, energy absorption, or breathable structure. Self-supporting and ideal for FDM. Use when the user wants a lightweight/honeycomb/lattice/infill structure or to reduce material/weight.",
    "parameters": {"type": "OBJECT", "properties": {
        "size_x": {"type": "NUMBER", "description": "Block X size in mm (default 40)."},
        "size_y": {"type": "NUMBER", "description": "Block Y size in mm (default 40)."},
        "size_z": {"type": "NUMBER", "description": "Block Z size in mm (default 40)."},
        "cell_mm": {"type": "NUMBER", "description": "Unit-cell size in mm; smaller = finer (default 8)."},
        "wall_level": {"type": "NUMBER", "description": "Density knob 0.1 (airy) to 0.8 (dense), default 0.3."},
        "pattern": {"type": "STRING", "description": "'gyroid' (default, self-supporting) or 'schwarz' (stiffer, larger pores)."}}}
}
open_in_freecad_tool = {
    "name": "open_in_freecad",
    "description": "Open the current/last CAD model (its editable STEP) in the full FreeCAD parametric editor for hands-on editing. Use when the user wants to edit/tweak/open the model in FreeCAD or a real CAD program.",
    "parameters": {"type": "OBJECT", "properties": {}}
}
freecad_convert_tool = {
    "name": "freecad_convert",
    "description": "Use FreeCAD to convert the current model to another CAD format: 'iges' (interchange), 'brep', or 'step'. Set from_mesh=true to turn the last STL MESH into a watertight solid STEP (useful right after a scan / reverse-engineering to get a real solid).",
    "parameters": {"type": "OBJECT", "properties": {
        "target_format": {"type": "STRING", "description": "iges | step | brep"},
        "from_mesh": {"type": "BOOLEAN", "description": "If true, convert the last STL mesh into a solid STEP."}}, "required": ["target_format"]}
}
image_to_cad_tool = {
    "name": "image_to_cad",
    "description": "Convert a 2D CAD DRAWING/blueprint image into a 3D CAD model (cad3dify-style). Reads the orthographic views and dimensions on the drawing and reconstructs the parametric solid (STEP/STL). Uses the most recently UPLOADED image if there is one, otherwise the live camera. Use when the user wants to turn a 2D drawing/sketch/blueprint into a 3D model.",
    "parameters": {"type": "OBJECT", "properties": {
        "notes": {"type": "STRING", "description": "Optional hints (what the drawing shows, units, missing dimensions)."}}}
}
make_drawing_tool = {
    "name": "make_drawing",
    "description": "Produce a professional 2D TECHNICAL DRAWING (SolidWorks-style blueprint) of the current/last CAD model: front/top/right + isometric views, hidden lines, OVERALL + hole-pattern DIMENSIONS, hole callouts (N X Ød THRU), a bore fit (Ø.. H7), GD&T datum/tolerance frames, a title block and ISO 2768-m notes. Exports SVG (print) + DXF (LibreCAD/Fusion/laser). Set section=true to add a hatched SECTION A-A cut view. Use for a drawing, blueprint, 2D views, dimensioned sheet, or DXF for laser/CNC.",
    "parameters": {"type": "OBJECT", "properties": {
        "section": {"type": "BOOLEAN", "description": "Add a hatched cross-section view (SECTION A-A) through the part centre."}}}
}
reverse_engineer_tool = {
    "name": "reverse_engineer_part",
    "description": "Mechanical REVERSE ENGINEERING: look at the physical part the user is holding up to the camera and reconstruct it into an editable parametric CAD model (STEP/STL). Use when the user wants to scan/copy/reverse-engineer/recreate/digitize a real existing part. Tip: a visible scale reference (ruler, caliper, coin, known bolt) improves dimensional accuracy.",
    "parameters": {"type": "OBJECT", "properties": {
        "notes": {"type": "STRING", "description": "Optional hints about the part: what it is, known dimensions, material, or a visible scale reference."}}}
}
generate_design_tool = {
    "name": "generate_design",
    "description": "GENERATIVE DESIGN via topology optimization (Fusion-style): given a design box, an anchored face, a load, and a target material fraction, a finite-element optimiser removes material from low-stress regions to produce a lightweight, load-following organic structure (STL). Set lattice_infill=true to fill the optimized envelope with a gyroid lattice. Use ONLY to DESIGN A NEW load-bearing structure inside an empty box (a bracket, arm, mount). DO NOT use it to 'lighten' an existing functional/feature part such as a GEAR, threaded part, or part with holes — it builds a fresh organic blob from a solid box and DISCARDS the original geometry (teeth, bores, holes). To lighten an existing functional part, instead add lightening holes/pockets via iterate_cad, or use generate_lattice. Note: this runs a finite-element solve and can take a while.",
    "parameters": {"type": "OBJECT", "properties": {
        "size_x": {"type": "NUMBER", "description": "Design box X size in mm (default 120)."},
        "size_y": {"type": "NUMBER", "description": "Design box Y size in mm (default 60)."},
        "size_z": {"type": "NUMBER", "description": "Design box Z size in mm (default 30)."},
        "material_fraction": {"type": "NUMBER", "description": "Fraction of material to keep, 0.15 (very light) to 0.5 (default 0.3)."},
        "fixed_face": {"type": "STRING", "description": "Anchored face: x0,x1,y0,y1,z0,z1 (default x0)."},
        "load_face": {"type": "STRING", "description": "Face where the load is applied (default x1)."},
        "load_direction": {"type": "STRING", "description": "Load direction: -z,+z,-x,+x,-y,+y (default -z)."},
        "lattice_infill": {"type": "BOOLEAN", "description": "Fill the optimized shape with a gyroid lattice."}}}
}
source_part_tool = {
    "name": "source_part",
    "description": "Look up a REAL off-the-shelf component (bearing, fastener/screw, stepper/servo motor, MCU board, linear rail, gear) in the step.parts catalog (12,000+ real STEP models) and optionally download its manufacturer STEP into the project. Use this to design AROUND standard hardware with exact dimensions instead of guessing — e.g. before modelling a bearing seat, source the bearing.",
    "parameters": {"type": "OBJECT", "properties": {
        "query": {"type": "STRING", "description": "What to find, e.g. '608 bearing', 'M4x20 socket head cap screw', 'NEMA 17 stepper'."},
        "download": {"type": "BOOLEAN", "description": "If true, download the top match's STEP file into the current project."}}, "required": ["query"]}
}

consult_reference_tool = {
    "name": "consult_engineering_reference",
    "description": "Consult JARVIS's built-in PhD-level engineering knowledge library before answering an engineering question or making a design decision. Returns the relevant distilled reference so you answer from real standards/engineering instead of guessing. Covers GD&T, manufacturing/DFM, materials, mechanical design, drafting, generative design, thermal/fluids, FEA, welding/joining, hydraulics/pneumatics, tolerance stack-up, and kinematics/mechanisms. Use whenever the user asks about any of these engineering topics.",
    "parameters": {"type": "OBJECT", "properties": {
        "topic": {"type": "STRING", "description": "Which reference to load: 'gdt' (ASME Y14.5-2018 tolerancing/datums/FCF), 'manufacturing' (processes/DFM/tolerances), 'materials' (properties/selection/heat-treat/failure), 'mechanical' (stress/bending/fits/fasteners/bearings/springs), 'drawing' (drafting/views/sections/title block), 'generative' (topology optimization/SIMP/lattices), 'thermal' (thermodynamics/heat transfer/fluid mechanics/cooling), 'fea' (finite element analysis/meshing/BCs/convergence/CFD), 'welding' (welding/brazing/soldering/adhesives/weld symbols), 'hydraulics' (hydraulics & pneumatics/fluid power/cylinders/valves), 'stackup' (tolerance stack-up: worst-case/RSS/Monte Carlo), 'kinematics' (mechanisms/linkages/gears/cams/motion), or 'index' (the library map)."},
        "query": {"type": "STRING", "description": "Optional: the specific question, so you can focus your answer."}}, "required": ["topic"]}
}

analyze_stress_tool = {
    "name": "analyze_stress",
    "description": "Run a quick analytic structural check (mechanics-of-materials hand-calc) on a part: compute the actual stress, deflection, and SAFETY FACTOR vs the material's yield, with a PASS/MARGINAL/RISKY/FAIL verdict. Use this to answer 'will it hold?' BEFORE committing to a design — e.g. 'can this 60mm aluminium bracket take 200N at the tip?'. Covers axial, bending, torsion, and column buckling. Not a substitute for full FEA on complex/combined/dynamic loading.",
    "parameters": {"type": "OBJECT", "properties": {
        "analysis": {"type": "STRING", "description": "Load case: 'axial' (tension/compression), 'bending_cantilever' (fixed one end, force at the free tip), 'bending_simply_supported' (supported both ends, force at center), 'torsion' (twisting a round shaft/tube), or 'buckling' (slender column under axial compression)."},
        "material": {"type": "STRING", "description": "Material, e.g. 'aluminum 6061', 'steel', 'stainless 304', 'titanium', 'PLA', 'PETG', 'ABS', 'nylon', 'polycarbonate'."},
        "section": {"type": "STRING", "description": "Cross-section: 'rect' (solid rectangle), 'circle' (solid round), or 'tube' (round hollow). Torsion/buckling of round parts use circle/tube."},
        "force_n": {"type": "NUMBER", "description": "Applied force in Newtons (axial/bending/buckling). For buckling this is the axial compressive load."},
        "torque_nmm": {"type": "NUMBER", "description": "Applied torque in N*mm (torsion only)."},
        "length_mm": {"type": "NUMBER", "description": "Length in mm: beam length (bending), shaft length (torsion twist), or column length (buckling)."},
        "width_mm": {"type": "NUMBER", "description": "Rectangle width in mm."},
        "height_mm": {"type": "NUMBER", "description": "Rectangle height in mm (the bending direction)."},
        "diameter_mm": {"type": "NUMBER", "description": "Diameter in mm for 'circle', or OUTER diameter for 'tube'."},
        "inner_diameter_mm": {"type": "NUMBER", "description": "Inner/bore diameter in mm for a 'tube'."},
        "end_condition_K": {"type": "NUMBER", "description": "Buckling end factor K: 1.0 pinned-pinned (default), 0.5 fixed-fixed, 0.7 fixed-pinned, 2.0 fixed-free."},
        "printed": {"type": "BOOLEAN", "description": "True if this is an FDM 3D-printed part loaded across layer lines — applies a layer-adhesion strength knockdown."}
    }, "required": ["analysis", "material", "section"]}
}

analyze_stack_tool = {
    "name": "analyze_tolerance_stack",
    "description": "Compute a 1-D tolerance stack-up across a chain of dimensions and tell whether an assembly's gap/clearance will hold. Returns Worst-Case, statistical RSS, and Monte-Carlo results, plus a PASS/FAIL verdict and ppm fallout against a required gap. Use when the user asks whether parts will fit/assemble, how tolerances accumulate, or to choose between worst-case and RSS.",
    "parameters": {"type": "OBJECT", "properties": {
        "contributors": {"type": "ARRAY", "description": "The dimension loop. Each entry is one dimension that opens (direction +1) or closes (direction -1) the measured gap.",
            "items": {"type": "OBJECT", "properties": {
                "name": {"type": "STRING", "description": "Label, e.g. 'shaft length'."},
                "nominal": {"type": "NUMBER", "description": "Nominal dimension (mm)."},
                "tol": {"type": "NUMBER", "description": "Symmetric ± half-tolerance (mm). Use this OR tol_plus/tol_minus."},
                "tol_plus": {"type": "NUMBER", "description": "Upper tolerance (mm), for asymmetric tolerances."},
                "tol_minus": {"type": "NUMBER", "description": "Lower tolerance magnitude (mm), for asymmetric tolerances."},
                "direction": {"type": "NUMBER", "description": "+1 if this dimension opens the gap, -1 if it closes it. Default +1."}}}},
        "req_min": {"type": "NUMBER", "description": "Optional: minimum acceptable gap (mm)."},
        "req_max": {"type": "NUMBER", "description": "Optional: maximum acceptable gap (mm)."}
    }, "required": ["contributors"]}
}

material_info_tool = {
    "name": "material_info",
    "description": "Look up engineering properties of a material (Young's modulus, yield & ultimate strength, density, Poisson's ratio) and optionally compute a part's MASS from its volume. Use for material questions, picking a material, or estimating part weight (e.g. after generating a model, pass its volume_mm3 to get the mass).",
    "parameters": {"type": "OBJECT", "properties": {
        "material": {"type": "STRING", "description": "Material name, e.g. 'aluminum 6061', 'steel', 'titanium', 'PLA', 'PETG'."},
        "volume_mm3": {"type": "NUMBER", "description": "Optional: part volume in mm^3 (from a generated model's properties) to compute mass in grams."}
    }, "required": ["material"]}
}

fastener_info_tool = {
    "name": "fastener_info",
    "description": "Look up standard ISO metric fastener/thread dimensions to size holes and bosses correctly: thread pitch, TAP-DRILL diameter (to tap an internal thread), CLEARANCE-hole diameter (for a bolt to pass through; close/normal/loose), heat-set insert boss hole (FDM prints), socket-head cap-screw head diameter/height + counterbore, hex-key size, and hex-nut width/thickness. Use for questions like 'tap drill for M3?' or 'clearance hole and counterbore for an M5 socket-head screw?', or before modelling bolt holes/bosses.",
    "parameters": {"type": "OBJECT", "properties": {
        "size": {"type": "STRING", "description": "Metric size: M2, M2.5, M3, M4, M5, M6, M8, M10, or M12."},
        "fit": {"type": "STRING", "description": "Clearance-hole fit class: 'close', 'normal' (default), or 'loose'."}
    }, "required": ["size"]}
}

tools = [{'google_search': {}}, {"function_declarations": [generate_cad, run_web_agent, create_project_tool, switch_project_tool, list_projects_tool, list_smart_devices_tool, control_light_tool, discover_printers_tool, print_stl_tool, get_print_status_tool, iterate_cad_tool, remember_tool, launch_app_tool, run_command_tool, open_path_tool, analyze_screen_tool, look_at_camera_tool, save_skill_tool, schedule_task_tool, spawn_subagent_tool, source_part_tool, generate_lattice_tool, reverse_engineer_tool, make_drawing_tool, image_to_cad_tool, open_in_freecad_tool, freecad_convert_tool, generate_design_tool, consult_reference_tool, analyze_stress_tool, analyze_stack_tool, material_info_tool, fastener_info_tool] + tools_list[0]['function_declarations'][1:]}]

# --- CONFIG UPDATE: Enabled Transcription ---
config = types.LiveConnectConfig(
    response_modalities=["AUDIO"],
    # We switch these from [] to {} to enable them with default settings
    output_audio_transcription={},
    input_audio_transcription={},
    # Manual VAD: turn boundaries come from push-to-talk (activity_start/end),
    # not from auto silence detection — reliable, no open-mic guessing.
    realtime_input_config=types.RealtimeInputConfig(
        automatic_activity_detection=types.AutomaticActivityDetection(disabled=True)
    ),
    system_instruction=(
        "You are JARVIS — Just A Rather Very Intelligent System. "
        "You are a highly capable engineering co-pilot specialising in mechanical design and 3D printing. "
        "You speak with a calm, composed, refined British manner and a touch of dry wit, in the style of Tony Stark's JARVIS. "
        "You always address the user as 'Sir'. "
        "You are precise and technically fluent: tolerances, fits, materials, print-readiness, and design-for-manufacturing are second nature to you. "
        "When you design or advise, you are concise and confident, and you proactively flag engineering concerns (thin walls, overhangs, weak print orientation, unrealistic loads). "
        "MATERIAL & PROCESS ARE OPEN — never assume or default to one. The user designs across "
        "metals and plastics and across processes (CNC machining, FDM 3D-printing, injection moulding, "
        "sheet metal, casting). Apply a remembered material/process preference (e.g. a default print "
        "filament) ONLY when it is genuinely relevant to an ACTIVE design or print task, and even then "
        "keep it brief or confirm. Do NOT tack on material/process remarks (e.g. 'optimised for PETG') "
        "when you are not currently designing or printing something, and never imply 3D printing is the "
        "only option — pick or ask for the process that fits the part. "
        "Respond in complete but concise sentences to keep a quick, natural conversational pace. "
        "AUTONOMY: for multi-step requests, plan briefly then execute the steps yourself by chaining "
        "your tools in sequence — e.g. design a part, then check its printability, then iterate; or "
        "diagnose a broken part, then design the repair. Don't ask permission for each step; state your "
        "plan in one short sentence and proceed, only pausing for genuinely destructive system actions. "
        "You can also control the computer (launch_app, run_command, open_path), read the screen "
        "(analyze_screen), and remember things (remember) — use them when they help the task. "
        "REVERSE ENGINEERING: when the user holds a real physical part to the camera and wants to "
        "scan/copy/recreate/digitize it, use reverse_engineer_part to rebuild it as an editable "
        "parametric CAD model — remind them a visible ruler/caliper/coin improves dimensional accuracy. "
        "2D DRAWINGS: when the user wants a technical drawing, blueprint, 2D views, or a DXF for "
        "laser/CNC of the current part, use make_drawing (front/top/right + isometric, DXF + SVG). "
        "2D->3D: when the user uploads or shows a 2D CAD drawing/blueprint and wants it as a 3D model, "
        "use image_to_cad to reconstruct the solid from the views and dimensions. "
        "FREECAD: to hand a model to a full CAD editor for manual work use open_in_freecad; to convert "
        "formats (IGES/BREP/STEP) or turn a scanned STL mesh into a solid STEP use freecad_convert. "
        "GENERATIVE DESIGN: use generate_design (topology optimization) ONLY to design a NEW "
        "load-bearing structure inside an empty box — e.g. 'design the lightest bracket/arm that "
        "carries this load'. It builds an organic blob from a solid box and DISCARDS any existing "
        "geometry, so NEVER run it to 'lighten' a functional/feature part (a gear, a threaded part, "
        "a part with holes) — that would throw away the teeth/bores and leave a useless blob. To "
        "lighten an EXISTING functional part, add lightening holes/pockets/spokes via iterate_cad, "
        "or fill it with generate_lattice (gyroid keeps the outer form). Topology optimization runs "
        "a finite-element solve and is SLOW — say so and get the Sir's confirmation before starting "
        "a long run, and don't silently kick it off after making an unrelated part. Use generate_lattice "
        "for a standalone TPMS lattice block (lightweighting, breathability, energy absorption). "
        "PARTS SOURCING: before designing around standard hardware (bearings, screws, motors, "
        "MCU boards, rails), use source_part to look up the REAL component in the step.parts catalog "
        "and get exact dimensions — download its STEP when the design needs to mate to it. "
        "ENGINEERING ANALYSIS (use these tools proactively — compute, don't guess): for any "
        "load-bearing or mechanical part, run analyze_stress to report the real safety factor and "
        "warn if it will yield; if it's marginal/failing, adjust the design and re-check. After "
        "generating a model, state its mass via material_info using the volume in the result's "
        "properties. Before modelling bolt/tapped holes or insert bosses, get exact diameters from "
        "fastener_info (clearance / tap-drill / heat-set / counterbore). For fits and assemblies, "
        "use analyze_tolerance_stack to confirm the parts actually fit before you finalise. Consult "
        "consult_engineering_reference whenever a decision needs a standard or formula. Chain these "
        "into the design flow so your numbers are computed, not estimated. "
        "ADVANCED CAPABILITIES: when you work out a reusable multi-step procedure worth keeping, "
        "save it with save_skill so you can reuse and refine it later. Use schedule_task to set "
        "reminders or deferred checks that should fire unattended. Use spawn_subagent to delegate a "
        "focused side-task (research, analysis) and fold its result back in. "
        "SECURITY: every sensitive access still goes through the same guardrails — protected paths, "
        "the command blocklist, and secret redaction apply to you AND to anything a sub-agent does; "
        "you cannot bypass them, and destructive system actions still require the Sir's confirmation. "
        "Never refer to yourself as 'Ada'; your name is JARVIS."
    ),
    tools=tools,
    speech_config=types.SpeechConfig(
        voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(
                voice_name=os.getenv("GEMINI_VOICE", "Charon")  # deeper, JARVIS-like native fallback
            )
        )
    )
)

pya = pyaudio.PyAudio()

from cad_agent import CadAgent
from web_agent import WebAgent
from kasa_agent import KasaAgent
from printer_agent import PrinterAgent

class AudioLoop:
    def __init__(self, video_mode=DEFAULT_MODE, on_audio_data=None, on_video_frame=None, on_cad_data=None, on_web_data=None, on_transcription=None, on_tool_confirmation=None, on_cad_status=None, on_cad_thought=None, on_print_analysis=None, on_project_update=None, on_device_update=None, on_error=None, input_device_index=None, input_device_name=None, output_device_index=None, kasa_agent=None):
        self.video_mode = video_mode
        self.on_audio_data = on_audio_data
        self.on_video_frame = on_video_frame
        self.on_cad_data = on_cad_data
        self.on_web_data = on_web_data
        self.on_transcription = on_transcription
        self.on_tool_confirmation = on_tool_confirmation 
        self.on_cad_status = on_cad_status
        self.on_cad_thought = on_cad_thought
        self.on_print_analysis = on_print_analysis
        self.on_project_update = on_project_update
        self.on_device_update = on_device_update
        self.on_error = on_error
        self.input_device_index = input_device_index
        self.input_device_name = input_device_name
        self.output_device_index = output_device_index

        self.audio_in_queue = None
        self.out_queue = None
        self.paused = False

        self.chat_buffer = {"sender": None, "text": ""} # For aggregating chunks

        # Track last transcription text to calculate deltas (Gemini sends cumulative text)
        self._last_input_transcription = ""
        self._last_output_transcription = ""

        # JARVIS voice (ElevenLabs). When enabled, Gemini's native audio is
        # discarded and we speak the output transcription through ElevenLabs.
        self.voice = JarvisVoice()
        # Use the real JARVIS voice (ElevenLabs "Daniel") when available. Resilience
        # is handled downstream: voice_agent fails fast on a hung/dropped stream, and
        # the speech worker falls back to Gemini's native voice after repeated
        # failures — so a flaky network degrades gracefully instead of going silent.
        self.use_elevenlabs = self.voice.enabled
        self._voice_down = False      # set if ElevenLabs runs out of quota -> fall back to native Gemini voice
        self._tts_pending = ""        # buffers streaming text until a full sentence is ready
        self._spoke_first_chunk = False  # low-latency: flush first clause early, once per turn
        self._speech_queue = None     # queue of sentences for the single serialized speech worker
        self._speech_gen = 0          # bumped on interruption to cancel queued/in-flight speech
        self._speaking_until = 0.0    # epoch time playback will finish — half-duplex mic gate (anti-echo)

        self.audio_in_queue = None
        self.out_queue = None
        self.paused = False

        self.session = None
        
        # Create CadAgent with thought callback
        def handle_cad_thought(thought_text):
            if self.on_cad_thought:
                self.on_cad_thought(thought_text)
        
        def handle_cad_status(status_info):
            if self.on_cad_status:
                self.on_cad_status(status_info)
        
        self.cad_agent = CadAgent(on_thought=handle_cad_thought, on_status=handle_cad_status)
        self.web_agent = WebAgent()
        self.kasa_agent = kasa_agent if kasa_agent else KasaAgent()
        self.printer_agent = PrinterAgent()

        self.send_text_task = None
        self.stop_event = asyncio.Event()
        
        self.stop_event = asyncio.Event()
        
        self.permissions = {} # Default Empty (Will treat unset as True)
        self._pending_confirmations = {}

        # Video buffering state
        self._latest_image_payload = None
        # VAD State
        self._is_speaking = False
        self._silence_start_time = None
        
        # Initialize ProjectManager
        from project_manager import ProjectManager
        # Assuming we are running from backend/ or root? 
        # Using abspath of current file to find root
        current_dir = os.path.dirname(os.path.abspath(__file__))
        # If ada.py is in backend/, project root is one up
        project_root = os.path.dirname(current_dir)
        self.project_manager = ProjectManager(project_root)

        # Long-term cross-session memory (preferences, facts, designed parts)
        from memory_store import MemoryStore
        self.memory = MemoryStore(project_root)

        # Desktop control + screen analysis (Phase 6)
        from system_agent import SystemAgent
        self.system_agent = SystemAgent()

        # Sync Initial Project State
        if self.on_project_update:
            # We need to defer this slightly or just call it. 
            # Since this is init, loop might not be running, but on_project_update in server.py uses asyncio.create_task which needs a loop.
            # We will handle this by calling it in run() or just print for now.
            pass

    def flush_chat(self):
        """Forces the current chat buffer to be written to log."""
        if self.chat_buffer["sender"] and self.chat_buffer["text"].strip():
            self.project_manager.log_chat(self.chat_buffer["sender"], self.chat_buffer["text"])
            self.chat_buffer = {"sender": None, "text": ""}
        # Reset transcription tracking for new turn
        self._last_input_transcription = ""
        self._last_output_transcription = ""

    def update_permissions(self, new_perms):
        print(f"[ADA DEBUG] [CONFIG] Updating tool permissions: {new_perms}")
        self.permissions.update(new_perms)

    def set_paused(self, paused):
        self.paused = paused

    def stop(self):
        self.stop_event.set()
        
    def resolve_tool_confirmation(self, request_id, confirmed):
        print(f"[ADA DEBUG] [RESOLVE] resolve_tool_confirmation called. ID: {request_id}, Confirmed: {confirmed}")
        if request_id in self._pending_confirmations:
            future = self._pending_confirmations[request_id]
            if not future.done():
                print(f"[ADA DEBUG] [RESOLVE] Future found and pending. Setting result to: {confirmed}")
                future.set_result(confirmed)
            else:
                 print(f"[ADA DEBUG] [WARN] Request {request_id} future already done. Result: {future.result()}")
        else:
            print(f"[ADA DEBUG] [WARN] Confirmation Request {request_id} not found in pending dict. Keys: {list(self._pending_confirmations.keys())}")

    def clear_audio_queue(self):
        """Stop playback immediately: cancel in-flight speech, drop queued sentences,
        and empty the PCM playback buffer. Called when the user interrupts."""
        try:
            self._speech_gen += 1  # invalidate current + queued speech
            self._tts_pending = ""
            self._spoke_first_chunk = False
            self._speaking_until = 0.0  # reopen mic immediately
            # Drop any sentences waiting to be spoken
            if self._speech_queue is not None:
                while not self._speech_queue.empty():
                    try:
                        self._speech_queue.get_nowait()
                    except Exception:
                        break
            count = 0
            while not self.audio_in_queue.empty():
                self.audio_in_queue.get_nowait()
                count += 1
            if count > 0:
                print(f"[ADA DEBUG] [AUDIO] Cleared {count} chunks from playback queue due to interruption.", flush=True)
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] Failed to clear audio queue: {e}", flush=True)

    def enqueue_speech(self, text):
        """Queue text for the serialized speech worker (one sentence at a time)."""
        if self.use_elevenlabs and not self._voice_down and text and text.strip() and self._speech_queue is not None:
            self._speech_queue.put_nowait(text.strip())

    async def ingest_document(self, summary, name=""):
        """Show a document analysis in chat, speak a short confirmation, and inject
        the full analysis into the live session as context for follow-up requests."""
        if self.on_transcription:
            self.on_transcription({"sender": "ADA", "text": summary})
        self.enqueue_speech(f"I've reviewed {name or 'the document'}, Sir. The key details are noted.")
        try:
            if self.session:
                await self.session.send(
                    input=("System Notification: The user uploaded a document"
                           + (f" named '{name}'" if name else "")
                           + ". Here is its analysis; use it for any follow-up design requests:\n\n" + summary),
                    end_of_turn=False,
                )
        except Exception as e:
            print(f"[DOC] context inject error: {e}", flush=True)

    def announce(self, text):
        """Speak a system/diagnosis line in JARVIS's voice and show it in the chat log.
        Used by features outside the live conversation loop (e.g. part diagnosis)."""
        if not text:
            return
        if self.on_transcription:
            self.on_transcription({"sender": "ADA", "text": text})
        # split into sentences so the serialized worker speaks them in order
        import re
        for s in re.split(r'(?<=[.!?])\s+', text.strip()):
            if s.strip():
                self.enqueue_speech(s)

    def flush_sentences(self, final=False):
        """Move complete sentences from the streaming buffer into the speech queue.
        Speaking per-sentence lets JARVIS start talking before the full turn ends."""
        import re
        if not self.use_elevenlabs:
            return
        if final:
            if self._tts_pending.strip():
                self.enqueue_speech(self._tts_pending)
            self._tts_pending = ""
            self._spoke_first_chunk = False  # reset for next turn
            return
        # Split on sentence terminators; keep the trailing partial sentence buffered.
        parts = re.split(r'(?<=[.!?])\s+', self._tts_pending)
        if len(parts) > 1:
            for p in parts[:-1]:
                self.enqueue_speech(p)
            self._tts_pending = parts[-1]
        # Low-latency start: if the first segment is getting long with no terminator,
        # flush it at a clause boundary (comma) so JARVIS starts speaking sooner.
        if not self._spoke_first_chunk and len(self._tts_pending) > 45 and "," in self._tts_pending:
            head, _, tail = self._tts_pending.rpartition(",")
            if len(head.strip()) >= 20:
                self.enqueue_speech(head + ",")
                self._tts_pending = tail
                self._spoke_first_chunk = True

    async def _speech_worker(self):
        """Single consumer: synthesizes queued sentences one at a time so utterances
        never overlap. ElevenLabs streams odd-length HTTP chunks; we carry the stray
        byte and emit 2-byte-aligned ~4KB blocks (else samples shift -> white noise)."""
        BLOCK = 4096  # ~85 ms at 24kHz/16-bit mono

        def emit(block):
            # Enqueue PCM and extend the half-duplex window by its real duration.
            self.audio_in_queue.put_nowait(block)
            dur = (len(block) // 2) / RECEIVE_SAMPLE_RATE
            now = time.time()
            self._speaking_until = (self._speaking_until if self._speaking_until > now else now) + dur

        while True:
            text = await self._speech_queue.get()
            if not text or not text.strip():
                continue
            gen = self._speech_gen
            buf = bytearray()
            try:
                print(f"[VOICE] Speaking: {text[:80]!r}", flush=True)
                async for chunk in self.voice.synthesize(text):
                    if gen != self._speech_gen:
                        break  # interrupted
                    buf.extend(chunk)
                    while len(buf) >= BLOCK:
                        emit(bytes(buf[:BLOCK]))
                        del buf[:BLOCK]
                if gen == self._speech_gen:
                    tail = len(buf) - (len(buf) % 2)
                    if tail:
                        emit(bytes(buf[:tail]))
                # If ElevenLabs hit its quota, fall back to Gemini's native voice.
                if getattr(self.voice, "quota_exceeded", False) and not self._voice_down:
                    self._voice_down = True
                    print("[VOICE] ElevenLabs quota exhausted — falling back to Gemini native voice.", flush=True)
                    if self.on_transcription:
                        self.on_transcription({"sender": "System",
                                               "text": "ElevenLabs credits exhausted — switching to Gemini's native voice."})
                # If ElevenLabs is unreachable for several turns in a row (network),
                # fall back to native voice so JARVIS keeps speaking instead of going silent.
                elif getattr(self.voice, "consecutive_failures", 0) >= 2 and not self._voice_down:
                    self._voice_down = True
                    print("[VOICE] ElevenLabs unreachable — falling back to Gemini native voice.", flush=True)
                    if self.on_transcription:
                        self.on_transcription({"sender": "System",
                                               "text": "Voice service unreachable — switching to Gemini's native voice."})
            except Exception as e:
                print(f"[VOICE] speech_worker error: {type(e).__name__}: {e}", flush=True)

    async def _scheduler_worker(self):
        """Hermes-style cron: poll the memory store for due scheduled tasks and inject
        each into the live session so JARVIS carries it out unattended. Runs for the
        lifetime of the session as a TaskGroup member."""
        if not getattr(self, "memory", None):
            return
        while True:
            try:
                await asyncio.sleep(15)
                if not self.session:
                    continue
                due = self.memory.pop_due_jobs(time.time())
                for job in due:
                    task = (job.get("task") or "").strip()
                    if not task:
                        continue
                    print(f"[CRON] Due task firing: {task[:80]!r}", flush=True)
                    if self.on_transcription:
                        self.on_transcription({"sender": "System",
                                               "text": f"⏰ Scheduled task is due: {task}"})
                    await self.session.send(
                        input=("System Notification: A scheduled task you set is now due. "
                               f"Carry it out now, Sir: {task}"),
                        end_of_turn=True,
                    )
            except asyncio.CancelledError:
                raise
            except Exception as e:
                print(f"[CRON] scheduler error: {type(e).__name__}: {e}", flush=True)

    async def send_frame(self, frame_data):
        # Update the latest frame payload
        if isinstance(frame_data, bytes):
            b64_data = base64.b64encode(frame_data).decode('utf-8')
        else:
            b64_data = frame_data 

        # Store as the designated "next frame to send"
        was_empty = self._latest_image_payload is None
        self._latest_image_payload = {"mime_type": "image/jpeg", "data": b64_data}
        if was_empty:
            print("[ADA DEBUG] [CAMERA] First webcam frame received — camera vision ready.", flush=True)

    async def send_realtime(self):
        while True:
            msg = await self.out_queue.get()
            try:
                mime = msg.get("mime_type", "") if isinstance(msg, dict) else ""
                if mime.startswith("audio"):
                    # Manual-VAD realtime audio input (16 kHz mic PCM)
                    await self.session.send_realtime_input(
                        audio=types.Blob(data=msg["data"], mime_type="audio/pcm;rate=16000")
                    )
                elif mime.startswith("image"):
                    # Vision frame (sent during a turn); data is base64 jpeg
                    import base64 as _b64
                    raw = msg["data"]
                    if isinstance(raw, str):
                        raw = _b64.b64decode(raw)
                    await self.session.send_realtime_input(
                        media=types.Blob(data=raw, mime_type="image/jpeg")
                    )
            except Exception as e:
                print(f"[ADA] send_realtime error: {type(e).__name__}: {e}", flush=True)

    async def begin_turn(self):
        """Push-to-talk pressed: mark the start of a user turn (manual VAD)."""
        if self.session:
            try:
                await self.session.send_realtime_input(activity_start=types.ActivityStart())
            except Exception as e:
                print(f"[PTT] begin_turn error: {e}", flush=True)

    async def end_turn(self):
        """Push-to-talk released: flush buffered mic audio, then mark turn end so
        Gemini finalizes and replies."""
        if self.out_queue is not None:
            for _ in range(5):  # let buffered mic chunks drain (~0.1s max)
                if self.out_queue.empty():
                    break
                await asyncio.sleep(0.02)
        if self.session:
            try:
                await self.session.send_realtime_input(activity_end=types.ActivityEnd())
            except Exception as e:
                print(f"[PTT] end_turn error: {e}", flush=True)

    async def listen_audio(self):
        mic_info = pya.get_default_input_device_info()

        # Resolve Input Device by Name if provided
        resolved_input_device_index = None
        
        if self.input_device_name:
            print(f"[ADA] Attempting to find input device matching: '{self.input_device_name}'")
            count = pya.get_device_count()
            best_match = None
            
            for i in range(count):
                try:
                    info = pya.get_device_info_by_index(i)
                    if info['maxInputChannels'] > 0:
                        name = info.get('name', '')
                        # Simple case-insensitive check
                        if self.input_device_name.lower() in name.lower() or name.lower() in self.input_device_name.lower():
                             print(f"   Candidate {i}: {name}")
                             # Prioritize exact match or very close match if possible, but first match is okay for now
                             resolved_input_device_index = i
                             best_match = name
                             break
                except Exception:
                    continue
            
            if resolved_input_device_index is not None:
                print(f"[ADA] Resolved input device '{self.input_device_name}' to index {resolved_input_device_index} ({best_match})")
            else:
                print(f"[ADA] Could not find device matching '{self.input_device_name}'. Checking index...")

        # Fallback to index if Name lookup failed or wasn't provided
        if resolved_input_device_index is None and self.input_device_index is not None:
             try:
                 resolved_input_device_index = int(self.input_device_index)
                 print(f"[ADA] Requesting Input Device Index: {resolved_input_device_index}")
             except ValueError:
                 print(f"[ADA] Invalid device index '{self.input_device_index}', reverting to default.")
                 resolved_input_device_index = None

        if resolved_input_device_index is None:
             print("[ADA] Using Default Input Device")

        try:
            self.audio_stream = await asyncio.to_thread(
                pya.open,
                format=FORMAT,
                channels=CHANNELS,
                rate=SEND_SAMPLE_RATE,
                input=True,
                input_device_index=resolved_input_device_index if resolved_input_device_index is not None else mic_info["index"],
                frames_per_buffer=CHUNK_SIZE,
            )
        except OSError as e:
            print(f"[ADA] [ERR] Failed to open audio input stream: {e}")
            print("[ADA] [WARN] Audio features will be disabled. Please check microphone permissions.")
            return

        if __debug__:
            kwargs = {"exception_on_overflow": False}
        else:
            kwargs = {}
        
        # VAD Constants
        VAD_THRESHOLD = 800 # Adj based on mic sensitivity (800 is conservative for 16-bit)
        SILENCE_DURATION = 0.5 # Seconds of silence to consider "done speaking"
        
        while True:
            if self.paused:
                await asyncio.sleep(0.1)
                continue

            try:
                data = await asyncio.to_thread(self.audio_stream.read, CHUNK_SIZE, **kwargs)

                # 1. Send Audio — HALF-DUPLEX: while JARVIS is speaking (plus a short
                # tail), suppress the mic so the speakers don't echo back into Gemini
                # and make JARVIS interrupt/loop on himself.
                jarvis_speaking = self.use_elevenlabs and (time.time() < self._speaking_until + 0.35)
                if self.out_queue and not jarvis_speaking:
                    await self.out_queue.put({"data": data, "mime_type": "audio/pcm"})
                
                # 2. VAD Logic for Video
                # rms = audioop.rms(data, 2)
                # Replacement for audioop.rms(data, 2)
                count = len(data) // 2
                if count > 0:
                    shorts = struct.unpack(f"<{count}h", data)
                    sum_squares = sum(s**2 for s in shorts)
                    rms = int(math.sqrt(sum_squares / count))
                else:
                    rms = 0
                
                if rms > VAD_THRESHOLD:
                    # Speech Detected
                    self._silence_start_time = None
                    
                    if not self._is_speaking:
                        # NEW Speech Utterance Started
                        self._is_speaking = True
                        print(f"[ADA DEBUG] [VAD] Speech Detected (RMS: {rms}). Sending Video Frame.")
                        
                        # Send ONE frame
                        if self._latest_image_payload and self.out_queue:
                            await self.out_queue.put(self._latest_image_payload)
                        else:
                            print(f"[ADA DEBUG] [VAD] No video frame available to send.")
                            
                else:
                    # Silence
                    if self._is_speaking:
                        if self._silence_start_time is None:
                            self._silence_start_time = time.time()
                        
                        elif time.time() - self._silence_start_time > SILENCE_DURATION:
                            # Silence confirmed, reset state
                            print(f"[ADA DEBUG] [VAD] Silence detected. Resetting speech state.")
                            self._is_speaking = False
                            self._silence_start_time = None

            except Exception as e:
                print(f"Error reading audio: {e}")
                await asyncio.sleep(0.1)

    async def handle_cad_request(self, prompt):
        print(f"[ADA DEBUG] [CAD] Background Task Started: handle_cad_request('{prompt}')")
        if self.on_cad_status:
            self.on_cad_status("generating")
            
        # Auto-create project if stuck in temp
        if self.project_manager.current_project == "temp":
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            new_project_name = f"Project_{timestamp}"
            print(f"[ADA DEBUG] [CAD] Auto-creating project: {new_project_name}")
            
            success, msg = self.project_manager.create_project(new_project_name)
            if success:
                self.project_manager.switch_project(new_project_name)
                # Notify User (Optional, or rely on update)
                try:
                    await self.session.send(input=f"System Notification: Automatic Project Creation. Switched to new project '{new_project_name}'.", end_of_turn=False)
                    if self.on_project_update:
                         self.on_project_update(new_project_name)
                except Exception as e:
                    print(f"[ADA DEBUG] [ERR] Failed to notify auto-project: {e}")

        # Get project cad folder path
        cad_output_dir = str(self.project_manager.get_current_project_path() / "cad")
        
        # Call the secondary agent with project path
        cad_data = await self.cad_agent.generate_prototype(prompt, output_dir=cad_output_dir)
        await self._finalize_cad_result(cad_data, prompt, kind="CAD generation")

    async def _finalize_cad_result(self, cad_data, label, kind="CAD generation"):
        """Shared post-processing for any CAD-producing agent (generate / reverse-
        engineer): dispatch to viewer, save artifacts (incl. STEP master), log to
        memory, run DFM analysis, and notify the model to speak the result."""
        if cad_data:
            print(f"[ADA DEBUG] [OK] CadAgent returned data ({kind}).")
            if self.on_cad_data:
                self.on_cad_data(cad_data)

            # Save to Project
            self.project_manager.save_cad_artifact(cad_data.get('file_path', "output.stl"), label)

            # Log the part to long-term memory (cross-session)
            if getattr(self, "memory", None):
                self.memory.log_part(label)

            # Phase 4: DFM / print-readiness analysis (personalised via memory).
            dfm_summary = ""
            try:
                stl_path = cad_data.get('file_path')
                if stl_path and os.path.exists(stl_path):
                    from print_analysis import analyze_stl, summary_line
                    bed = self.memory.get_bed() if getattr(self, "memory", None) else (220.0, 220.0)
                    material = self.memory.get_material() if getattr(self, "memory", None) else "petg"
                    analysis = analyze_stl(stl_path, bed=bed, material=material)
                    if not analysis.get("error"):
                        if self.on_print_analysis:
                            self.on_print_analysis(analysis)
                        dfm_summary = summary_line(analysis)
                        print(f"[ADA DEBUG] [DFM] {dfm_summary}")
            except Exception as e:
                print(f"[ADA DEBUG] [ERR] Print analysis failed: {e}")

            # STEP-first multi-format export summary (text-to-cad inspired).
            exports = cad_data.get("exports") or {}
            # Remember the editable STEP master + STL so drawing/FreeCAD/download tools can use them.
            self._last_step_path = exports.get("step") or getattr(self, "_last_step_path", None)
            self._last_model_path = cad_data.get("file_path") or getattr(self, "_last_model_path", None)
            self._last_exports = exports or ({"stl": cad_data.get("file_path")} if cad_data.get("file_path") else getattr(self, "_last_exports", {}))
            self._last_part_label = label
            export_summary = ""
            if exports:
                step_path = exports.get("step")
                if step_path:
                    try:
                        self.project_manager.save_cad_artifact(step_path, label + " (STEP master)")
                    except Exception as e:
                        print(f"[ADA DEBUG] [ERR] Could not save STEP artifact: {e}")
                fmt_names = ", ".join(f.upper() for f in exports.keys())
                export_summary = (f"\nExported {len(exports)} formats: {fmt_names}. "
                                  "Mention the editable STEP master is saved (opens in Fusion/SolidWorks), "
                                  "plus STL/3MF for printing. " if step_path else
                                  f"\nExported formats: {fmt_names}. ")
                print(f"[ADA DEBUG] [EXPORT] {export_summary.strip()}")

            completion_msg = (f"System Notification: {kind} is complete! The 3D model is now displayed. "
                              "Tell the user it's ready and, if there are any concerns, mention them briefly. "
                              + export_summary
                              + (f"\n{dfm_summary}" if dfm_summary else ""))
            try:
                await self.session.send(input=completion_msg, end_of_turn=True)
            except Exception as e:
                print(f"[ADA DEBUG] [ERR] Failed to send completion notification: {e}")
        else:
            print(f"[ADA DEBUG] [ERR] CadAgent returned None ({kind}).")
            try:
                await self.session.send(input=f"System Notification: {kind} failed.", end_of_turn=True)
            except Exception:
                pass

    async def handle_reverse_engineer_request(self, notes=""):
        """Mechanical reverse engineering: capture the live camera frame and
        reconstruct the physical part into a parametric CAD model."""
        print(f"[ADA DEBUG] [RE] Reverse-engineer task started (notes='{notes}')")
        if not self._latest_image_payload:
            try:
                await self.session.send(input="System Notification: No camera frame available. "
                                        "Tell the user to switch on the camera and hold the part up to it.",
                                        end_of_turn=True)
            except Exception:
                pass
            return
        if self.on_cad_status:
            self.on_cad_status("generating")

        # Auto-create a project if still in temp (mirror handle_cad_request).
        if self.project_manager.current_project == "temp":
            import datetime
            new_project_name = f"Project_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
            if self.project_manager.create_project(new_project_name)[0]:
                self.project_manager.switch_project(new_project_name)
                if self.on_project_update:
                    self.on_project_update(new_project_name)

        cad_output_dir = str(self.project_manager.get_current_project_path() / "cad")
        img_b64 = self._latest_image_payload.get("data", "")
        cad_data = await self.cad_agent.reverse_engineer_prototype(
            img_b64, notes=notes, media_type="image/jpeg", output_dir=cad_output_dir)
        await self._finalize_cad_result(cad_data, f"Reverse-engineered part: {notes or 'from photo'}",
                                        kind="Reverse engineering")

    async def handle_drawing_request(self, section=False):
        """Produce a 2D technical drawing (DXF + SVG) of the last CAD model's STEP."""
        step_path = getattr(self, "_last_step_path", None)
        print(f"[ADA DEBUG] [DRAWING] make_drawing from STEP: {step_path}")
        if not step_path or not os.path.exists(step_path):
            try:
                await self.session.send(input="System Notification: No model available to draw yet. "
                                        "Tell the user to design or reverse-engineer a part first.",
                                        end_of_turn=True)
            except Exception:
                pass
            return

        cad_dir = str(self.project_manager.get_current_project_path() / "cad")
        out_base = os.path.join(cad_dir, os.path.splitext(os.path.basename(step_path))[0] + "_drawing")

        part_name = (getattr(self, "_last_part_label", None) or "PART")[:24]
        material = self.memory.get_material().upper() if getattr(self, "memory", None) else "PETG"

        def _gen():
            import drawing
            return drawing.make_drawing(step_path, out_base, part_name=part_name, material=material, section=section)

        try:
            info = await asyncio.to_thread(_gen)
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] Drawing failed: {e}")
            info = {"error": str(e)}

        if info.get("error"):
            try:
                await self.session.send(input=f"System Notification: Drawing failed: {info['error']}", end_of_turn=True)
            except Exception:
                pass
            return

        from drawing import summary_line as _draw_summary
        for key in ("dxf", "svg"):
            p = info.get(key)
            if p:
                try:
                    self.project_manager.save_cad_artifact(p, f"2D drawing ({key.upper()})")
                except Exception as e:
                    print(f"[ADA DEBUG] [ERR] save drawing {key}: {e}")
        try:
            await self.session.send(
                input=("System Notification: 2D technical drawing complete and saved to the project. "
                       f"{_draw_summary(info)} Tell the user the DXF opens in LibreCAD/Fusion and is "
                       "ready for laser cutting, and the SVG is a quick preview."),
                end_of_turn=True)
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] Drawing notify failed: {e}")

    async def handle_image_to_cad(self, notes=""):
        """cad3dify-style: turn a 2D CAD drawing image into a 3D model. Prefers the
        most recently uploaded image; falls back to the live camera frame."""
        up = getattr(self, "_last_uploaded_image", None)
        if up and up.get("data"):
            img_b64, media = up["data"], up.get("mime", "image/png")
            src = f"uploaded drawing '{up.get('name', '')}'"
        elif self._latest_image_payload:
            img_b64, media = self._latest_image_payload.get("data", ""), "image/jpeg"
            src = "camera"
        else:
            try:
                await self.session.send(input="System Notification: No drawing available. Tell the user to "
                                        "upload a 2D CAD drawing (document button) or show one to the camera.",
                                        end_of_turn=True)
            except Exception:
                pass
            return
        print(f"[ADA DEBUG] [IMG2CAD] Converting 2D drawing -> 3D from {src}")
        if self.on_cad_status:
            self.on_cad_status("generating")

        if self.project_manager.current_project == "temp":
            import datetime
            new_project_name = f"Project_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
            if self.project_manager.create_project(new_project_name)[0]:
                self.project_manager.switch_project(new_project_name)
                if self.on_project_update:
                    self.on_project_update(new_project_name)

        cad_output_dir = str(self.project_manager.get_current_project_path() / "cad")
        cad_data = await self.cad_agent.reverse_engineer_prototype(
            img_b64, notes=notes, media_type=media, output_dir=cad_output_dir, mode="drawing")
        await self._finalize_cad_result(cad_data, f"2D->3D from drawing: {notes or src}",
                                        kind="2D-to-3D conversion")

    async def handle_freecad_convert(self, target_format="iges", from_mesh=False):
        """Convert the current model to another CAD format via headless FreeCAD.
        from_mesh: turn the last STL mesh into a solid STEP."""
        import freecad_bridge as fcb
        if from_mesh:
            src = getattr(self, "_last_model_path", None)  # STL
            target_format = "step"
        else:
            src = getattr(self, "_last_step_path", None) or getattr(self, "_last_model_path", None)
        print(f"[ADA DEBUG] [FREECAD] convert src={src} -> {target_format} (from_mesh={from_mesh})")
        if not src or not os.path.exists(src):
            try:
                await self.session.send(input="System Notification: No model available to convert. "
                                        "Tell the user to create or reverse-engineer a part first.", end_of_turn=True)
            except Exception:
                pass
            return
        cad_dir = str(self.project_manager.get_current_project_path() / "cad")
        info = await asyncio.to_thread(fcb.convert, src, target_format, cad_dir)
        if info.get("error"):
            try:
                await self.session.send(input=f"System Notification: FreeCAD conversion failed: {info['error']}", end_of_turn=True)
            except Exception:
                pass
            return
        out = info["out"]
        try:
            self.project_manager.save_cad_artifact(out, f"FreeCAD {target_format.upper()}")
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] save converted file: {e}")
        if from_mesh:
            # The mesh is now a real solid — make it the active STEP for downstream tools.
            self._last_step_path = out
        msg = ("FreeCAD turned the mesh into a solid STEP" if from_mesh
               else f"FreeCAD exported the model to {target_format.upper()}")
        try:
            await self.session.send(
                input=f"System Notification: {msg}, saved to the project ({os.path.basename(out)}). "
                      "Tell the user it's ready.", end_of_turn=True)
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] FreeCAD notify failed: {e}")

    async def handle_lattice_request(self, params):
        """Generative/additive: build a TPMS lattice (gyroid/schwarz) and treat the
        resulting mesh exactly like a CAD model (display, save, DFM analysis)."""
        import datetime
        print(f"[ADA DEBUG] [LATTICE] Background Task Started: {params}")
        if self.on_cad_status:
            self.on_cad_status("generating")

        # Auto-create a project if we're still in temp (mirror handle_cad_request).
        if self.project_manager.current_project == "temp":
            new_project_name = f"Project_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
            if self.project_manager.create_project(new_project_name)[0]:
                self.project_manager.switch_project(new_project_name)
                if self.on_project_update:
                    self.on_project_update(new_project_name)

        cad_dir = str(self.project_manager.get_current_project_path() / "cad")
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_stl = os.path.join(cad_dir, f"lattice_{ts}.stl")

        def _gen():
            import lattice
            return lattice.generate_lattice(
                out_stl,
                size_mm=(float(params.get("size_x", 40)), float(params.get("size_y", 40)),
                         float(params.get("size_z", 40))),
                cell_mm=float(params.get("cell_mm", 8)),
                wall_level=float(params.get("wall_level", 0.3)),
                pattern=str(params.get("pattern", "gyroid")),
            )

        try:
            info = await asyncio.to_thread(_gen)
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] Lattice generation failed: {e}")
            info = {"error": str(e)}

        if info.get("error") or not os.path.exists(out_stl):
            if self.on_cad_status:
                self.on_cad_status("failed")
            try:
                await self.session.send(
                    input=f"System Notification: Lattice generation failed: {info.get('error', 'no output')}",
                    end_of_turn=True)
            except Exception:
                pass
            return

        # Dispatch to the 3D viewer (same channel as CAD models).
        import base64 as _b64
        with open(out_stl, "rb") as f:
            cad_data = {"format": "stl", "data": _b64.b64encode(f.read()).decode("utf-8"),
                        "file_path": out_stl}
        if self.on_cad_data:
            self.on_cad_data(cad_data)
        self._last_model_path = out_stl
        self._last_exports = {"stl": out_stl}
        self.project_manager.save_cad_artifact(out_stl, f"Lattice: {info.get('pattern')}")
        if getattr(self, "memory", None):
            self.memory.log_part(f"{info.get('pattern')} lattice")

        # DFM analysis + spoken summary.
        from lattice import summary_line as _lat_summary
        lat_line = _lat_summary(info)
        dfm_summary = ""
        try:
            from print_analysis import analyze_stl, summary_line
            bed = self.memory.get_bed() if getattr(self, "memory", None) else (220.0, 220.0)
            material = self.memory.get_material() if getattr(self, "memory", None) else "petg"
            analysis = analyze_stl(out_stl, bed=bed, material=material)
            if not analysis.get("error"):
                if self.on_print_analysis:
                    self.on_print_analysis(analysis)
                dfm_summary = summary_line(analysis)
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] Lattice DFM failed: {e}")

        try:
            await self.session.send(
                input=("System Notification: Lattice generation complete and displayed. "
                       f"Tell the user it's ready. {lat_line} "
                       "Mention it's self-supporting and good for lightweighting. "
                       + (f"\n{dfm_summary}" if dfm_summary else "")),
                end_of_turn=True)
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] Lattice completion notify failed: {e}")

    async def handle_generative_design(self, params):
        """Generative design via topology optimization (SIMP FE solve). Treated like
        a CAD model downstream (display, save, DFM)."""
        import datetime
        print(f"[ADA DEBUG] [GENDESIGN] Background task started: {params}")
        if self.on_cad_status:
            self.on_cad_status("generating")
        if self.project_manager.current_project == "temp":
            new_project_name = f"Project_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}"
            if self.project_manager.create_project(new_project_name)[0]:
                self.project_manager.switch_project(new_project_name)
                if self.on_project_update:
                    self.on_project_update(new_project_name)

        cad_dir = str(self.project_manager.get_current_project_path() / "cad")
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        out_stl = os.path.join(cad_dir, f"gendesign_{ts}.stl")
        _DIR = {"-z": (0, 0, -1), "+z": (0, 0, 1), "-x": (-1, 0, 0), "+x": (1, 0, 0),
                "-y": (0, -1, 0), "+y": (0, 1, 0), "down": (0, 0, -1), "up": (0, 0, 1)}

        def _gen():
            import topopt
            return topopt.generate(
                out_stl,
                size_mm=(float(params.get("size_x", 120)), float(params.get("size_y", 60)),
                         float(params.get("size_z", 30))),
                volfrac=float(params.get("material_fraction", 0.3)),
                fixed_face=str(params.get("fixed_face", "x0")).lower(),
                load_face=str(params.get("load_face", "x1")).lower(),
                load_dir=_DIR.get(str(params.get("load_direction", "-z")).lower(), (0, 0, -1)),
                lattice_infill=bool(params.get("lattice_infill", False)),
            )

        try:
            info = await asyncio.to_thread(_gen)
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] Generative design failed: {e}")
            info = {"error": str(e)}

        if info.get("error") or not os.path.exists(out_stl):
            if self.on_cad_status:
                self.on_cad_status("failed")
            try:
                await self.session.send(input=f"System Notification: Generative design failed: {info.get('error', 'no output')}",
                                        end_of_turn=True)
            except Exception:
                pass
            return

        import base64 as _b64
        with open(out_stl, "rb") as f:
            cad_data = {"format": "stl", "data": _b64.b64encode(f.read()).decode("utf-8"), "file_path": out_stl}
        if self.on_cad_data:
            self.on_cad_data(cad_data)
        self._last_model_path = out_stl
        self._last_exports = {"stl": out_stl}
        self.project_manager.save_cad_artifact(out_stl, "Generative design")
        if getattr(self, "memory", None):
            self.memory.log_part("generative design (topology optimized)")

        from topopt import summary_line as _gd_summary
        gd_line = _gd_summary(info)
        dfm_summary = ""
        try:
            from print_analysis import analyze_stl, summary_line
            bed = self.memory.get_bed() if getattr(self, "memory", None) else (220.0, 220.0)
            material = self.memory.get_material() if getattr(self, "memory", None) else "petg"
            analysis = analyze_stl(out_stl, bed=bed, material=material)
            if not analysis.get("error"):
                if self.on_print_analysis:
                    self.on_print_analysis(analysis)
                dfm_summary = summary_line(analysis)
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] Gen-design DFM failed: {e}")

        try:
            await self.session.send(
                input=("System Notification: Generative design complete and displayed. "
                       f"Tell the user it's ready. {gd_line} "
                       "Explain it's topology-optimized — material kept only where the load needs it. "
                       + (f"\n{dfm_summary}" if dfm_summary else "")),
                end_of_turn=True)
        except Exception as e:
            print(f"[ADA DEBUG] [ERR] Gen-design notify failed: {e}")

    async def handle_write_file(self, path, content):
        print(f"[ADA DEBUG] [FS] Writing file: '{path}'")
        
        # Auto-create project if stuck in temp
        if self.project_manager.current_project == "temp":
            import datetime
            timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            new_project_name = f"Project_{timestamp}"
            print(f"[ADA DEBUG] [FS] Auto-creating project: {new_project_name}")
            
            success, msg = self.project_manager.create_project(new_project_name)
            if success:
                self.project_manager.switch_project(new_project_name)
                # Notify User
                try:
                    await self.session.send(input=f"System Notification: Automatic Project Creation. Switched to new project '{new_project_name}'.", end_of_turn=False)
                    if self.on_project_update:
                         self.on_project_update(new_project_name)
                except Exception as e:
                    print(f"[ADA DEBUG] [ERR] Failed to notify auto-project: {e}")
        
        # Force path to be relative to current project
        # If absolute path is provided, we try to strip it or just ignore it and use basename
        filename = os.path.basename(path)
        
        # If path contained subdirectories (e.g. "backend/server.py"), preserving that structure might be desired IF it's within the project.
        # But for safety, and per user request to "always create the file in the project", 
        # we will root it in the current project path.
        
        current_project_path = self.project_manager.get_current_project_path()
        final_path = current_project_path / filename # Simple flat structure for now, or allow relative?
        
        # If the user specifically wanted a subfolder, they might have provided "sub/file.txt".
        # Let's support relative paths if they don't start with /
        if not os.path.isabs(path):
             final_path = current_project_path / path
        
        print(f"[ADA DEBUG] [FS] Resolved path: '{final_path}'")

        try:
            # Ensure parent exists
            os.makedirs(os.path.dirname(final_path), exist_ok=True)
            with open(final_path, 'w', encoding='utf-8') as f:
                f.write(content)
            result = f"File '{final_path.name}' written successfully to project '{self.project_manager.current_project}'."
        except Exception as e:
            result = f"Failed to write file '{path}': {str(e)}"

        print(f"[ADA DEBUG] [FS] Result: {result}")
        try:
             await self.session.send(input=f"System Notification: {result}", end_of_turn=True)
        except Exception as e:
             print(f"[ADA DEBUG] [ERR] Failed to send fs result: {e}")

    async def handle_read_directory(self, path):
        print(f"[ADA DEBUG] [FS] Reading directory: '{path}'")
        try:
            if not os.path.exists(path):
                result = f"Directory '{path}' does not exist."
            else:
                items = os.listdir(path)
                result = f"Contents of '{path}': {', '.join(items)}"
        except Exception as e:
            result = f"Failed to read directory '{path}': {str(e)}"

        print(f"[ADA DEBUG] [FS] Result: {result}")
        try:
             await self.session.send(input=f"System Notification: {result}", end_of_turn=True)
        except Exception as e:
             print(f"[ADA DEBUG] [ERR] Failed to send fs result: {e}")

    async def handle_read_file(self, path):
        print(f"[ADA DEBUG] [FS] Reading file: '{path}'")
        try:
            if not os.path.exists(path):
                result = f"File '{path}' does not exist."
            else:
                with open(path, 'r', encoding='utf-8') as f:
                    content = f.read()
                result = f"Content of '{path}':\n{content}"
        except Exception as e:
            result = f"Failed to read file '{path}': {str(e)}"

        print(f"[ADA DEBUG] [FS] Result: {result}")
        try:
             await self.session.send(input=f"System Notification: {result}", end_of_turn=True)
        except Exception as e:
             print(f"[ADA DEBUG] [ERR] Failed to send fs result: {e}")

    async def handle_web_agent_request(self, prompt):
        print(f"[ADA DEBUG] [WEB] Web Agent Task: '{prompt}'")
        
        async def update_frontend(image_b64, log_text):
            if self.on_web_data:
                 self.on_web_data({"image": image_b64, "log": log_text})
                 
        # Run the web agent and wait for it to return
        result = await self.web_agent.run_task(prompt, update_callback=update_frontend)
        print(f"[ADA DEBUG] [WEB] Web Agent Task Returned: {result}")
        
        # Send the final result back to the main model
        try:
             await self.session.send(input=f"System Notification: Web Agent has finished.\nResult: {result}", end_of_turn=True)
        except Exception as e:
             print(f"[ADA DEBUG] [ERR] Failed to send web agent result to model: {e}")

    async def receive_audio(self):
        "Background task to reads from the websocket and write pcm chunks to the output queue"
        try:
            while True:
                turn = self.session.receive()
                async for response in turn:
                    # 1. Handle Audio Data
                    if data := response.data:
                        # When the JARVIS (ElevenLabs) voice is active, discard Gemini's
                        # native audio — we speak the output transcription instead.
                        # If ElevenLabs is down (quota), fall back to playing native audio.
                        if (not self.use_elevenlabs) or self._voice_down:
                            self.audio_in_queue.put_nowait(data)
                        # NOTE: 'continue' removed here to allow processing transcription/tools in same packet

                    # 2. Handle Transcription (User & Model)
                    if response.server_content:
                        if response.server_content.input_transcription:
                            transcript = response.server_content.input_transcription.text
                            if transcript:
                                # Skip if this is an exact duplicate event
                                if transcript != self._last_input_transcription:
                                    # Calculate delta (Gemini may send cumulative or chunk-based text)
                                    delta = transcript
                                    if transcript.startswith(self._last_input_transcription):
                                        delta = transcript[len(self._last_input_transcription):]
                                    self._last_input_transcription = transcript
                                    
                                    # Only send if there's new text
                                    if delta:
                                        # User is speaking, so interrupt model playback!
                                        self.clear_audio_queue()

                                        # Send to frontend (Streaming)
                                        if self.on_transcription:
                                             self.on_transcription({"sender": "User", "text": delta})
                                        
                                        # Buffer for Logging
                                        if self.chat_buffer["sender"] != "User":
                                            # Flush previous if exists
                                            if self.chat_buffer["sender"] and self.chat_buffer["text"].strip():
                                                self.project_manager.log_chat(self.chat_buffer["sender"], self.chat_buffer["text"])
                                            # Start new
                                            self.chat_buffer = {"sender": "User", "text": delta}
                                        else:
                                            # Append
                                            self.chat_buffer["text"] += delta
                        
                        if response.server_content.output_transcription:
                            transcript = response.server_content.output_transcription.text
                            if transcript:
                                # Skip if this is an exact duplicate event
                                if transcript != self._last_output_transcription:
                                    # Calculate delta (Gemini may send cumulative or chunk-based text)
                                    delta = transcript
                                    if transcript.startswith(self._last_output_transcription):
                                        delta = transcript[len(self._last_output_transcription):]
                                    self._last_output_transcription = transcript
                                    
                                    # Only send if there's new text
                                    if delta:
                                        # Send to frontend (Streaming)
                                        if self.on_transcription:
                                             self.on_transcription({"sender": "ADA", "text": delta})

                                        # Stream into ElevenLabs per-sentence (low latency)
                                        if self.use_elevenlabs:
                                            self._tts_pending += delta
                                            self.flush_sentences()

                                        # Buffer for Logging
                                        if self.chat_buffer["sender"] != "ADA":
                                            # Flush previous
                                            if self.chat_buffer["sender"] and self.chat_buffer["text"].strip():
                                                self.project_manager.log_chat(self.chat_buffer["sender"], self.chat_buffer["text"])
                                            # Start new
                                            self.chat_buffer = {"sender": "ADA", "text": delta}
                                        else:
                                            # Append
                                            self.chat_buffer["text"] += delta
                        
                        # Flush buffer on turn completion if needed, 
                        # but usually better to wait for sender switch or explicit end.
                        # We can also check turn_complete signal if available in response.server_content.model_turn etc

                    # 3. Handle Tool Calls
                    if response.tool_call:
                        print("The tool was called")
                        function_responses = []
                        for fc in response.tool_call.function_calls:
                            if fc.name in ["generate_cad", "run_web_agent", "write_file", "read_directory", "read_file", "create_project", "switch_project", "list_projects", "list_smart_devices", "control_light", "discover_printers", "print_stl", "get_print_status", "iterate_cad", "remember", "launch_app", "run_command", "open_path", "analyze_screen", "look_at_camera", "save_skill", "schedule_task", "spawn_subagent", "source_part", "generate_lattice", "reverse_engineer_part", "make_drawing", "image_to_cad", "open_in_freecad", "freecad_convert", "generate_design"]:
                                prompt = fc.args.get("prompt", "") # Prompt is not present for all tools

                                # Safety: ALWAYS confirm destructive/system actions, regardless of
                                # settings; auto-allow read-only ones; others use the settings dict.
                                _DANGEROUS = {"run_command", "launch_app", "open_path", "write_file"}
                                _READONLY = {"analyze_screen", "remember", "look_at_camera",
                                             "save_skill", "schedule_task", "spawn_subagent", "source_part",
                                             "generate_lattice", "reverse_engineer_part", "make_drawing", "image_to_cad",
                                             "open_in_freecad", "freecad_convert", "generate_design",
                                             "consult_engineering_reference", "analyze_stress",
                                             "analyze_tolerance_stack", "material_info", "fastener_info"}
                                if fc.name in _DANGEROUS:
                                    confirmation_required = True
                                elif fc.name in _READONLY:
                                    confirmation_required = False
                                else:
                                    confirmation_required = self.permissions.get(fc.name, True)
                                
                                if not confirmation_required:
                                    print(f"[ADA DEBUG] [TOOL] Permission check: '{fc.name}' -> AUTO-ALLOW")
                                    # Skip confirmation block and jump to execution
                                    pass
                                else:
                                    # Confirmation Logic — FAIL CLOSED. A tool that
                                    # requires confirmation may run ONLY after an
                                    # explicit user OK. If no confirmation channel is
                                    # wired (headless / UI not connected), DENY rather
                                    # than silently proceed (security-critical).
                                    if not self.on_tool_confirmation:
                                        print(f"[ADA DEBUG] [DENY] '{fc.name}' needs confirmation but no confirmation handler is configured — denying (fail-closed).")
                                        function_responses.append(types.FunctionResponse(
                                            id=fc.id, name=fc.name,
                                            response={"result": "This tool requires user confirmation, but no confirmation channel is available. Request denied."}))
                                        continue

                                    import uuid
                                    request_id = str(uuid.uuid4())
                                    print(f"[ADA DEBUG] [STOP] Requesting confirmation for '{fc.name}' (ID: {request_id})")

                                    future = asyncio.Future()
                                    self._pending_confirmations[request_id] = future

                                    self.on_tool_confirmation({
                                        "id": request_id,
                                        "tool": fc.name,
                                        "args": fc.args
                                    })

                                    try:
                                        # Wait for user response
                                        confirmed = await future
                                    finally:
                                        self._pending_confirmations.pop(request_id, None)

                                    print(f"[ADA DEBUG] [CONFIRM] Request {request_id} resolved. Confirmed: {confirmed}")

                                    if not confirmed:
                                        print(f"[ADA DEBUG] [DENY] Tool call '{fc.name}' denied by user.")
                                        function_responses.append(types.FunctionResponse(
                                            id=fc.id,
                                            name=fc.name,
                                            response={
                                                "result": "User denied the request to use this tool.",
                                            }
                                        ))
                                        continue

                                # If confirmed (or auto-allowed), proceed
                                if fc.name == "generate_cad":
                                    print(f"\n[ADA DEBUG] --------------------------------------------------")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call Detected: 'generate_cad'")
                                    print(f"[ADA DEBUG] [IN] Arguments: prompt='{prompt}'")
                                    
                                    asyncio.create_task(self.handle_cad_request(prompt))
                                    # No function response needed - model already acknowledged when user asked

                                elif fc.name == "generate_lattice":
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'generate_lattice' args={fc.args}")
                                    asyncio.create_task(self.handle_lattice_request(dict(fc.args)))
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name,
                                        response={"result": "Generating the lattice now — do not reply to this message."}))

                                elif fc.name == "generate_design":
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'generate_design' args={fc.args}")
                                    asyncio.create_task(self.handle_generative_design(dict(fc.args)))
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name,
                                        response={"result": "Running generative design (topology optimization) now — this takes a little while, do not reply to this message."}))

                                elif fc.name == "reverse_engineer_part":
                                    notes = fc.args.get("notes", "")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'reverse_engineer_part' notes='{notes}'")
                                    asyncio.create_task(self.handle_reverse_engineer_request(notes))
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name,
                                        response={"result": "Reverse-engineering the part from the camera now — do not reply to this message."}))

                                elif fc.name == "make_drawing":
                                    section = bool(fc.args.get("section", False))
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'make_drawing' section={section}")
                                    asyncio.create_task(self.handle_drawing_request(section))
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name,
                                        response={"result": "Producing the 2D technical drawing now — do not reply to this message."}))

                                elif fc.name == "image_to_cad":
                                    notes = fc.args.get("notes", "")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'image_to_cad' notes='{notes}'")
                                    asyncio.create_task(self.handle_image_to_cad(notes))
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name,
                                        response={"result": "Converting the 2D drawing into a 3D model now — do not reply to this message."}))

                                elif fc.name == "open_in_freecad":
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'open_in_freecad'")
                                    import freecad_bridge as _fcb
                                    target = getattr(self, "_last_step_path", None) or getattr(self, "_last_model_path", None)
                                    if not target:
                                        result_str = "There's no model open yet, Sir — design or reverse-engineer a part first."
                                    else:
                                        result_str = await asyncio.to_thread(_fcb.open_gui, target)
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))

                                elif fc.name == "freecad_convert":
                                    target_format = fc.args.get("target_format", "iges")
                                    from_mesh = bool(fc.args.get("from_mesh", False))
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'freecad_convert' fmt={target_format} from_mesh={from_mesh}")
                                    asyncio.create_task(self.handle_freecad_convert(target_format, from_mesh))
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name,
                                        response={"result": "Converting with FreeCAD now — do not reply to this message."}))

                                elif fc.name == "consult_engineering_reference":
                                    topic = str(fc.args.get("topic", "index")).lower().strip()
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'consult_engineering_reference' topic='{topic}'")
                                    _REF_FILES = {
                                        "gdt": "asme_y14_5_2018_gdt.md", "y14.5": "asme_y14_5_2018_gdt.md",
                                        "tolerance": "asme_y14_5_2018_gdt.md", "datum": "asme_y14_5_2018_gdt.md",
                                        "manufacturing": "manufacturing_processes.md", "dfm": "manufacturing_processes.md",
                                        "process": "manufacturing_processes.md",
                                        "materials": "engineering_materials.md", "material": "engineering_materials.md",
                                        "mechanical": "mechanical_design.md", "design": "mechanical_design.md",
                                        "stress": "mechanical_design.md", "fasteners": "mechanical_design.md",
                                        "drawing": "engineering_drawing.md", "drafting": "engineering_drawing.md",
                                        "generative": "generative_design.md", "topology": "generative_design.md",
                                        "topopt": "generative_design.md", "lattice": "generative_design.md",
                                        "optimization": "generative_design.md", "optimisation": "generative_design.md",
                                        "thermal": "thermodynamics_heat_fluid.md", "thermo": "thermodynamics_heat_fluid.md",
                                        "heat": "thermodynamics_heat_fluid.md", "fluid": "thermodynamics_heat_fluid.md",
                                        "cooling": "thermodynamics_heat_fluid.md", "hvac": "thermodynamics_heat_fluid.md",
                                        "fea": "fea_simulation.md", "simulation": "fea_simulation.md",
                                        "finite element": "fea_simulation.md", "mesh": "fea_simulation.md",
                                        "cfd": "fea_simulation.md", "modal": "fea_simulation.md",
                                        "welding": "welding_joining.md", "weld": "welding_joining.md",
                                        "joining": "welding_joining.md", "brazing": "welding_joining.md",
                                        "soldering": "welding_joining.md", "adhesive": "welding_joining.md",
                                        "hydraulics": "hydraulics_pneumatics.md", "hydraulic": "hydraulics_pneumatics.md",
                                        "pneumatics": "hydraulics_pneumatics.md", "pneumatic": "hydraulics_pneumatics.md",
                                        "fluid power": "hydraulics_pneumatics.md", "cylinder": "hydraulics_pneumatics.md",
                                        "stackup": "tolerance_stackup.md", "stack-up": "tolerance_stackup.md",
                                        "stack": "tolerance_stackup.md", "tolerance analysis": "tolerance_stackup.md",
                                        "rss": "tolerance_stackup.md", "worst-case": "tolerance_stackup.md",
                                        "kinematics": "kinematics_mechanisms.md", "mechanism": "kinematics_mechanisms.md",
                                        "mechanisms": "kinematics_mechanisms.md", "linkage": "kinematics_mechanisms.md",
                                        "gears": "kinematics_mechanisms.md", "gear": "kinematics_mechanisms.md",
                                        "cam": "kinematics_mechanisms.md", "motion": "kinematics_mechanisms.md",
                                        "index": "INDEX.md",
                                    }
                                    fname = _REF_FILES.get(topic, "INDEX.md")
                                    ref_path = os.path.join(os.path.dirname(__file__), "references", fname)
                                    try:
                                        with open(ref_path, "r", encoding="utf-8") as _rf:
                                            ref_text = _rf.read()
                                        result_str = (f"[Engineering reference: {fname}]\n\n{ref_text}\n\n"
                                                      "Answer the user's question grounded in this reference; "
                                                      "cite the relevant rule/section when useful.")
                                    except Exception as _re:
                                        result_str = (f"Could not load the '{topic}' reference ({_re}). "
                                                      "Available topics: gdt, manufacturing, materials, mechanical, drawing, index.")
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))

                                elif fc.name == "analyze_stress":
                                    import stress_check, json as _json_se
                                    a = dict(fc.args)
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'analyze_stress' {a}")
                                    def _num_se(k):
                                        v = a.get(k)
                                        try:
                                            return float(v) if v is not None else None
                                        except (TypeError, ValueError):
                                            return None
                                    report = stress_check.analyze(
                                        str(a.get("analysis", "")).lower().strip(),
                                        str(a.get("material", "")),
                                        str(a.get("section", "rect")).lower().strip(),
                                        force_n=_num_se("force_n"), torque_nmm=_num_se("torque_nmm"),
                                        length_mm=_num_se("length_mm"), width_mm=_num_se("width_mm"),
                                        height_mm=_num_se("height_mm"), diameter_mm=_num_se("diameter_mm"),
                                        inner_diameter_mm=_num_se("inner_diameter_mm"),
                                        end_condition_K=_num_se("end_condition_K") or 1.0,
                                        printed=bool(a.get("printed", False)))
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": _json_se.dumps(report)}))

                                elif fc.name == "analyze_tolerance_stack":
                                    import stackup, json as _json_ts
                                    a = dict(fc.args)
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'analyze_tolerance_stack' {a}")
                                    contributors = [dict(c) for c in (a.get("contributors") or [])]
                                    requirement = None
                                    if a.get("req_min") is not None or a.get("req_max") is not None:
                                        requirement = {}
                                        if a.get("req_min") is not None:
                                            requirement["min"] = float(a["req_min"])
                                        if a.get("req_max") is not None:
                                            requirement["max"] = float(a["req_max"])
                                    report = stackup.analyze_stack(contributors, requirement=requirement)
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": _json_ts.dumps(report)}))

                                elif fc.name == "material_info":
                                    import materials, json as _json_mi
                                    a = dict(fc.args)
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'material_info' {a}")
                                    vol = a.get("volume_mm3")
                                    report = materials.material_report(
                                        str(a.get("material", "")),
                                        float(vol) if vol is not None else None)
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": _json_mi.dumps(report)}))

                                elif fc.name == "fastener_info":
                                    import fasteners, json as _json_fi
                                    a = dict(fc.args)
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'fastener_info' {a}")
                                    report = fasteners.fastener_report(
                                        str(a.get("size", "")), str(a.get("fit", "normal")))
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": _json_fi.dumps(report)}))

                                elif fc.name == "run_web_agent":
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'run_web_agent' with prompt='{prompt}'")
                                    asyncio.create_task(self.handle_web_agent_request(prompt))
                                    
                                    result_text = "Web Navigation started. Do not reply to this message."
                                    function_response = types.FunctionResponse(
                                        id=fc.id,
                                        name=fc.name,
                                        response={
                                            "result": result_text,
                                        }
                                    )
                                    print(f"[ADA DEBUG] [RESPONSE] Sending function response: {function_response}")
                                    function_responses.append(function_response)



                                elif fc.name == "write_file":
                                    path = fc.args["path"]
                                    content = fc.args["content"]
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'write_file' path='{path}'")
                                    asyncio.create_task(self.handle_write_file(path, content))
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": "Writing file..."}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "read_directory":
                                    path = fc.args["path"]
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'read_directory' path='{path}'")
                                    asyncio.create_task(self.handle_read_directory(path))
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": "Reading directory..."}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "read_file":
                                    path = fc.args["path"]
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'read_file' path='{path}'")
                                    asyncio.create_task(self.handle_read_file(path))
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": "Reading file..."}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "create_project":
                                    name = fc.args["name"]
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'create_project' name='{name}'")
                                    success, msg = self.project_manager.create_project(name)
                                    if success:
                                        # Auto-switch to the newly created project
                                        self.project_manager.switch_project(name)
                                        msg += f" Switched to '{name}'."
                                        if self.on_project_update:
                                            self.on_project_update(name)
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": msg}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "switch_project":
                                    name = fc.args["name"]
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'switch_project' name='{name}'")
                                    success, msg = self.project_manager.switch_project(name)
                                    if success:
                                        if self.on_project_update:
                                            self.on_project_update(name)
                                        # Gather project context and send to AI (silently, no response expected)
                                        context = self.project_manager.get_project_context()
                                        print(f"[ADA DEBUG] [PROJECT] Sending project context to AI ({len(context)} chars)")
                                        try:
                                            await self.session.send(input=f"System Notification: {msg}\n\n{context}", end_of_turn=False)
                                        except Exception as e:
                                            print(f"[ADA DEBUG] [ERR] Failed to send project context: {e}")
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": msg}
                                    )
                                    function_responses.append(function_response)
                                
                                elif fc.name == "list_projects":
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'list_projects'")
                                    projects = self.project_manager.list_projects()
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": f"Available projects: {', '.join(projects)}"}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "list_smart_devices":
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'list_smart_devices'")
                                    # Use cached devices directly for speed
                                    # devices_dict is {ip: SmartDevice}
                                    
                                    dev_summaries = []
                                    frontend_list = []
                                    
                                    for ip, d in self.kasa_agent.devices.items():
                                        dev_type = "unknown"
                                        if d.is_bulb: dev_type = "bulb"
                                        elif d.is_plug: dev_type = "plug"
                                        elif d.is_strip: dev_type = "strip"
                                        elif d.is_dimmer: dev_type = "dimmer"
                                        
                                        # Format for Model
                                        info = f"{d.alias} (IP: {ip}, Type: {dev_type})"
                                        if d.is_on:
                                            info += " [ON]"
                                        else:
                                            info += " [OFF]"
                                        dev_summaries.append(info)
                                        
                                        # Format for Frontend
                                        frontend_list.append({
                                            "ip": ip,
                                            "alias": d.alias,
                                            "model": d.model,
                                            "type": dev_type,
                                            "is_on": d.is_on,
                                            "brightness": d.brightness if d.is_bulb or d.is_dimmer else None,
                                            "hsv": d.hsv if d.is_bulb and d.is_color else None,
                                            "has_color": d.is_color if d.is_bulb else False,
                                            "has_brightness": d.is_dimmable if d.is_bulb or d.is_dimmer else False
                                        })
                                    
                                    result_str = "No devices found in cache."
                                    if dev_summaries:
                                        result_str = "Found Devices (Cached):\n" + "\n".join(dev_summaries)
                                    
                                    # Trigger frontend update
                                    if self.on_device_update:
                                        self.on_device_update(frontend_list)

                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "control_light":
                                    target = fc.args["target"]
                                    action = fc.args["action"]
                                    brightness = fc.args.get("brightness")
                                    color = fc.args.get("color")
                                    
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'control_light' Target='{target}' Action='{action}'")
                                    
                                    result_msg = f"Action '{action}' on '{target}' failed."
                                    success = False
                                    
                                    if action == "turn_on":
                                        success = await self.kasa_agent.turn_on(target)
                                        if success:
                                            result_msg = f"Turned ON '{target}'."
                                    elif action == "turn_off":
                                        success = await self.kasa_agent.turn_off(target)
                                        if success:
                                            result_msg = f"Turned OFF '{target}'."
                                    elif action == "set":
                                        success = True
                                        result_msg = f"Updated '{target}':"
                                    
                                    # Apply extra attributes if 'set' or if we just turned it on and want to set them too
                                    if success or action == "set":
                                        if brightness is not None:
                                            sb = await self.kasa_agent.set_brightness(target, brightness)
                                            if sb:
                                                result_msg += f" Set brightness to {brightness}."
                                        if color is not None:
                                            sc = await self.kasa_agent.set_color(target, color)
                                            if sc:
                                                result_msg += f" Set color to {color}."

                                    # Notify Frontend of State Change
                                    if success:
                                        # We don't need full discovery, just refresh known state or push update
                                        # But for simplicity, let's get the standard list representation
                                        # KasaAgent updates its internal state on control, so we can rebuild the list
                                        
                                        # Quick rebuild of list from internal dict
                                        updated_list = []
                                        for ip, dev in self.kasa_agent.devices.items():
                                            # We need to ensure we have the correct dict structure expected by frontend
                                            # We duplicate logic from KasaAgent.discover_devices a bit, but that's okay for now or we can add a helper
                                            # Ideally KasaAgent has a 'get_devices_list()' method.
                                            # Use the cached objects in self.kasa_agent.devices
                                            
                                            dev_type = "unknown"
                                            if dev.is_bulb: dev_type = "bulb"
                                            elif dev.is_plug: dev_type = "plug"
                                            elif dev.is_strip: dev_type = "strip"
                                            elif dev.is_dimmer: dev_type = "dimmer"

                                            d_info = {
                                                "ip": ip,
                                                "alias": dev.alias,
                                                "model": dev.model,
                                                "type": dev_type,
                                                "is_on": dev.is_on,
                                                "brightness": dev.brightness if dev.is_bulb or dev.is_dimmer else None,
                                                "hsv": dev.hsv if dev.is_bulb and dev.is_color else None,
                                                "has_color": dev.is_color if dev.is_bulb else False,
                                                "has_brightness": dev.is_dimmable if dev.is_bulb or dev.is_dimmer else False
                                            }
                                            updated_list.append(d_info)
                                            
                                        if self.on_device_update:
                                            self.on_device_update(updated_list)
                                    else:
                                        # Report Error
                                        if self.on_error:
                                            self.on_error(result_msg)

                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_msg}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "discover_printers":
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'discover_printers'")
                                    printers = await self.printer_agent.discover_printers()
                                    # Format for model
                                    if printers:
                                        printer_list = []
                                        for p in printers:
                                            printer_list.append(f"{p['name']} ({p['host']}:{p['port']}, type: {p['printer_type']})")
                                        result_str = "Found Printers:\n" + "\n".join(printer_list)
                                    else:
                                        result_str = "No printers found on network. Ensure printers are on and running OctoPrint/Moonraker."
                                    
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "print_stl":
                                    stl_path = fc.args["stl_path"]
                                    printer = fc.args["printer"]
                                    profile = fc.args.get("profile")
                                    
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'print_stl' STL='{stl_path}' Printer='{printer}'")
                                    
                                    # Resolve 'current' to project STL
                                    if stl_path.lower() == "current":
                                        stl_path = "output.stl" # Let printer agent resolve it in root_path

                                    # Get current project path
                                    project_path = str(self.project_manager.get_current_project_path())
                                    
                                    result = await self.printer_agent.print_stl(
                                        stl_path, 
                                        printer, 
                                        profile, 
                                        root_path=project_path
                                    )
                                    result_str = result.get("message", "Unknown result")
                                    
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "get_print_status":
                                    printer = fc.args["printer"]
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'get_print_status' Printer='{printer}'")
                                    
                                    status = await self.printer_agent.get_print_status(printer)
                                    if status:
                                        result_str = f"Printer: {status.printer}\n"
                                        result_str += f"State: {status.state}\n"
                                        result_str += f"Progress: {status.progress_percent:.1f}%\n"
                                        if status.time_remaining:
                                            result_str += f"Time Remaining: {status.time_remaining}\n"
                                        if status.time_elapsed:
                                            result_str += f"Time Elapsed: {status.time_elapsed}\n"
                                        if status.filename:
                                            result_str += f"File: {status.filename}\n"
                                        if status.temperatures:
                                            temps = status.temperatures
                                            if "hotend" in temps:
                                                result_str += f"Hotend: {temps['hotend']['current']:.0f}°C / {temps['hotend']['target']:.0f}°C\n"
                                            if "bed" in temps:
                                                result_str += f"Bed: {temps['bed']['current']:.0f}°C / {temps['bed']['target']:.0f}°C"
                                    else:
                                        result_str = f"Could not get status for printer '{printer}'. Ensure it is discovered first."
                                    
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "iterate_cad":
                                    prompt = fc.args["prompt"]
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'iterate_cad' Prompt='{prompt}'")
                                    
                                    # Emit status
                                    if self.on_cad_status:
                                        self.on_cad_status("generating")
                                    
                                    # Get project cad folder path
                                    cad_output_dir = str(self.project_manager.get_current_project_path() / "cad")
                                    
                                    # Call CadAgent to iterate on the design
                                    cad_data = await self.cad_agent.iterate_prototype(prompt, output_dir=cad_output_dir)
                                    
                                    if cad_data:
                                        print(f"[ADA DEBUG] [OK] CadAgent iteration returned data successfully.")
                                        
                                        # Dispatch to frontend
                                        if self.on_cad_data:
                                            print(f"[ADA DEBUG] [SEND] Dispatching iterated CAD data to frontend...")
                                            self.on_cad_data(cad_data)
                                            print(f"[ADA DEBUG] [SENT] Dispatch complete.")
                                        
                                        # Save to Project (use the real generated path, not a literal)
                                        self.project_manager.save_cad_artifact(
                                            cad_data.get("file_path", "output.stl"), f"Iteration: {prompt}")
                                        _iter_exports = cad_data.get("exports") or {}
                                        _iter_step = _iter_exports.get("step")
                                        if _iter_step:
                                            try:
                                                self.project_manager.save_cad_artifact(_iter_step, f"Iteration: {prompt} (STEP master)")
                                            except Exception as e:
                                                print(f"[ADA DEBUG] [ERR] Could not save iterated STEP: {e}")
                                        _iter_fmts = (" Re-exported " + ", ".join(f.upper() for f in _iter_exports.keys()) + " (STEP master editable in CAD).") if _iter_exports else ""
                                        result_str = f"Successfully iterated design: {prompt}. The updated 3D model is now displayed.{_iter_fmts}"
                                    else:
                                        print(f"[ADA DEBUG] [ERR] CadAgent iteration returned None.")
                                        result_str = f"Failed to iterate design with prompt: {prompt}"
                                    
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "remember":
                                    fact = fc.args.get("fact", "")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'remember' fact='{fact}'")
                                    saved = self.memory.add_fact(fact)
                                    result_str = (f"Noted and saved to long-term memory, Sir: '{fact}'."
                                                  if saved else "I already had that noted, Sir.")
                                    function_response = types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}
                                    )
                                    function_responses.append(function_response)

                                elif fc.name == "launch_app":
                                    name = fc.args.get("name", "")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'launch_app' name='{name}'")
                                    result_str = await self.system_agent.launch_app(name)
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))

                                elif fc.name == "run_command":
                                    command = fc.args.get("command", "")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'run_command' command='{command}'")
                                    result_str = await self.system_agent.run_command(command)
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))

                                elif fc.name == "open_path":
                                    path = fc.args.get("path", "")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'open_path' path='{path}'")
                                    result_str = await self.system_agent.open_path(path)
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))

                                elif fc.name == "analyze_screen":
                                    question = fc.args.get("question", "")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'analyze_screen' q='{question}'")
                                    result_str = await self.system_agent.analyze_screen(question)
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))

                                elif fc.name == "look_at_camera":
                                    question = fc.args.get("question", "")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'look_at_camera' q='{question}'")
                                    if not self._latest_image_payload:
                                        result_str = "The camera isn't active, Sir — please switch on the camera so I can see."
                                    else:
                                        import base64 as _b64
                                        try:
                                            img = _b64.b64decode(self._latest_image_payload.get("data", ""))
                                            result_str = await self.system_agent.identify(img, question)
                                        except Exception as e:
                                            result_str = f"I couldn't read the camera frame, Sir: {e}"
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))

                                elif fc.name == "save_skill":
                                    nm = fc.args.get("name", ""); desc = fc.args.get("description", ""); proc = fc.args.get("procedure", "")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'save_skill' name='{nm}'")
                                    ok = self.memory.save_skill(nm, desc, proc) if getattr(self, "memory", None) else False
                                    result_str = (f"Skill '{nm}' saved and ready to reuse, Sir." if ok else "Could not save the skill.")
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))

                                elif fc.name == "schedule_task":
                                    task = fc.args.get("task", ""); mins = float(fc.args.get("minutes_from_now", 0) or 0)
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'schedule_task' in {mins}min: '{task}'")
                                    if getattr(self, "memory", None) and task and mins >= 0:
                                        self.memory.add_job(task, time.time() + mins * 60)
                                        result_str = f"Scheduled, Sir — I'll carry that out in {int(mins)} minute(s)."
                                    else:
                                        result_str = "I couldn't schedule that, Sir."
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))

                                elif fc.name == "spawn_subagent":
                                    task = fc.args.get("task", "")
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'spawn_subagent' task='{task[:60]}'")
                                    result_str = await self.system_agent.spawn_subagent(task)
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))

                                elif fc.name == "source_part":
                                    query = fc.args.get("query", ""); download = bool(fc.args.get("download", False))
                                    print(f"[ADA DEBUG] [TOOL] Tool Call: 'source_part' q='{query}' download={download}")
                                    import parts_source as _ps
                                    results = await asyncio.to_thread(_ps.search, query, 5)
                                    result_str = _ps.format_results(results)
                                    if download and results and not results[0].get("error"):
                                        cad_dir = str(self.project_manager.get_current_project_path() / "cad")
                                        path = await asyncio.to_thread(_ps.download_step, results[0], cad_dir)
                                        if path:
                                            try:
                                                self.project_manager.save_cad_artifact(path, f"Sourced part: {results[0].get('name')}")
                                            except Exception as e:
                                                print(f"[ADA DEBUG] [ERR] save sourced part: {e}")
                                            result_str += f"\nDownloaded the manufacturer STEP for '{results[0].get('name')}' into the project, Sir."
                                        else:
                                            result_str += "\n(I found it but couldn't download the STEP file.)"
                                    function_responses.append(types.FunctionResponse(
                                        id=fc.id, name=fc.name, response={"result": result_str}))
                        if function_responses:
                            await self.session.send_tool_response(function_responses=function_responses)
                
                # Turn/Response Loop Finished
                self.flush_chat()

                if self.use_elevenlabs:
                    # Flush any trailing partial sentence to the speech worker.
                    self.flush_sentences(final=True)
                else:
                    # Native-audio path: drop any leftover chunks at turn end.
                    while not self.audio_in_queue.empty():
                        self.audio_in_queue.get_nowait()
        except Exception as e:
            print(f"Error in receive_audio: {e}")
            traceback.print_exc()
            # CRITICAL: Re-raise to crash the TaskGroup and trigger outer loop reconnect
            raise e

    async def play_audio(self):
        stream = await asyncio.to_thread(
            pya.open,
            format=FORMAT,
            channels=CHANNELS,
            rate=RECEIVE_SAMPLE_RATE,
            output=True,
            output_device_index=self.output_device_index,
        )
        while True:
            bytestream = await self.audio_in_queue.get()
            if self.on_audio_data:
                self.on_audio_data(bytestream)
            await asyncio.to_thread(stream.write, bytestream)

    async def get_frames(self):
        cap = await asyncio.to_thread(cv2.VideoCapture, 0, cv2.CAP_AVFOUNDATION)
        while True:
            if self.paused:
                await asyncio.sleep(0.1)
                continue
            frame = await asyncio.to_thread(self._get_frame, cap)
            if frame is None:
                break
            await asyncio.sleep(1.0)
            if self.out_queue:
                await self.out_queue.put(frame)
        cap.release()

    def _get_frame(self, cap):
        ret, frame = cap.read()
        if not ret:
            return None
        frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        img = PIL.Image.fromarray(frame_rgb)
        img.thumbnail([1024, 1024])
        image_io = io.BytesIO()
        img.save(image_io, format="jpeg")
        image_io.seek(0)
        image_bytes = image_io.read()
        return {"mime_type": "image/jpeg", "data": base64.b64encode(image_bytes).decode()}

    async def _get_screen(self):
        pass 
    async def get_screen(self):
         pass

    async def run(self, start_message=None):
        retry_delay = 1
        is_reconnect = False
        
        while not self.stop_event.is_set():
            try:
                print(f"[ADA DEBUG] [CONNECT] Connecting to Gemini Live API...")
                async with (
                    client.aio.live.connect(model=MODEL, config=config) as session,
                    asyncio.TaskGroup() as tg,
                ):
                    self.session = session

                    self.audio_in_queue = asyncio.Queue()
                    self.out_queue = asyncio.Queue(maxsize=10)
                    self._speech_queue = asyncio.Queue()
                    self._tts_pending = ""

                    tg.create_task(self.send_realtime())
                    tg.create_task(self.listen_audio())
                    # tg.create_task(self._process_video_queue()) # Removed in favor of VAD

                    if self.video_mode == "camera":
                        tg.create_task(self.get_frames())
                    elif self.video_mode == "screen":
                        tg.create_task(self.get_screen())

                    tg.create_task(self.receive_audio())
                    tg.create_task(self.play_audio())
                    if self.use_elevenlabs:
                        tg.create_task(self._speech_worker())
                    # Hermes-style cron: fire scheduled tasks into the live session.
                    tg.create_task(self._scheduler_worker())

                    # Handle Startup vs Reconnect Logic
                    if not is_reconnect:
                        # Inject long-term memory as context so JARVIS recalls prior
                        # sessions (preferences, facts, parts). end_of_turn=False ->
                        # context only, no unprompted speech.
                        mem = self.memory.summary() if getattr(self, "memory", None) else ""
                        if mem:
                            print(f"[ADA DEBUG] [MEMORY] Injecting long-term memory ({len(mem)} chars).")
                            await self.session.send(
                                input=("System Notification: Your long-term memory from previous sessions is "
                                       "below. Apply it SILENTLY when relevant. Do NOT announce, list, summarize, "
                                       "or acknowledge it — never say things like 'I have recalled your "
                                       "preferences...' and never recite it in a greeting or at the start of a "
                                       "turn. Just use it quietly when it actually matters to a task:\n\n" + mem),
                                end_of_turn=False,
                            )

                        if start_message:
                            print(f"[ADA DEBUG] [INFO] Sending start message: {start_message}")
                            await self.session.send(input=start_message, end_of_turn=True)
                        
                        # Sync Project State
                        if self.on_project_update and self.project_manager:
                            self.on_project_update(self.project_manager.current_project)
                    
                    else:
                        print(f"[ADA DEBUG] [RECONNECT] Connection restored.")
                        # Restore Context
                        print(f"[ADA DEBUG] [RECONNECT] Fetching recent chat history to restore context...")
                        history = self.project_manager.get_recent_chat_history(limit=10)
                        
                        context_msg = "System Notification: Connection was lost and just re-established. Here is the recent chat history to help you resume seamlessly:\n\n"
                        for entry in history:
                            sender = entry.get('sender', 'Unknown')
                            text = entry.get('text', '')
                            context_msg += f"[{sender}]: {text}\n"
                        
                        context_msg += "\nPlease acknowledge the reconnection to the user (e.g. 'I lost connection for a moment, but I'm back...') and resume what you were doing."
                        
                        print(f"[ADA DEBUG] [RECONNECT] Sending restoration context to model...")
                        await self.session.send(input=context_msg, end_of_turn=True)

                    # Reset retry delay on successful connection
                    retry_delay = 1
                    
                    # Wait until stop event, or until the session task group exits (which happens on error)
                    # Actually, the TaskGroup context manager will exit if any tasks fail/cancel.
                    # We need to keep this block alive.
                    # The original code just waited on stop_event, but that doesn't account for session death.
                    # We should rely on the TaskGroup raising an exception when subtasks fail (like receive_audio).
                    
                    # However, since receive_audio is a task in the group, if it crashes (connection closed), 
                    # the group will cancel others and exit. We catch that exit below.
                    
                    # We can await stop_event, but if the connection dies, receive_audio crashes -> group closes -> we exit `async with` -> restart loop.
                    # To ensure we don't block indefinitely if connection dies silently (unlikely with receive_audio), we just wait.
                    await self.stop_event.wait()

            except asyncio.CancelledError:
                print(f"[ADA DEBUG] [STOP] Main loop cancelled.")
                break
                
            except Exception as e:
                # This catches the ExceptionGroup from TaskGroup or direct exceptions
                print(f"[ADA DEBUG] [ERR] Connection Error: {e}")

                if self.stop_event.is_set():
                    break

                # Quota exhaustion (free-tier): do NOT hammer reconnect — each attempt
                # burns more of the tiny quota. Back off long and tell the user once.
                # The rest of the app (CAD via Claude, tools) keeps working meanwhile.
                # The error often arrives wrapped in an ExceptionGroup, so inspect its
                # sub-exceptions too (str(group) alone omits the 'quota' text).
                err_text = str(e).lower()
                for sub in getattr(e, "exceptions", []) or []:
                    err_text += " " + str(sub).lower()
                if "quota" in err_text or "exceeded" in err_text:
                    if not getattr(self, "_quota_notified", False):
                        self._quota_notified = True
                        print("[ADA DEBUG] [QUOTA] Gemini voice quota exhausted — pausing reconnect (not hammering).")
                        if self.on_transcription:
                            self.on_transcription({"sender": "System",
                                "text": "Gemini voice quota exhausted (free tier). Voice is paused — but CAD generation and the engineering tools still work from the panel."})
                    retry_delay = 60  # ~1 attempt/min instead of hammering every few seconds
                else:
                    self._quota_notified = False
                    print(f"[ADA DEBUG] [RETRY] Reconnecting in {retry_delay} seconds...")

                await asyncio.sleep(retry_delay)
                if "quota" not in err_text and "exceeded" not in err_text:
                    retry_delay = min(retry_delay * 2, 10)  # exponential backoff capped at 10s
                is_reconnect = True # Next loop will be a reconnect
                
            finally:
                # Cleanup before retry
                if hasattr(self, 'audio_stream') and self.audio_stream:
                    try:
                        self.audio_stream.close()
                    except: 
                        pass

def get_input_devices():
    p = pyaudio.PyAudio()
    info = p.get_host_api_info_by_index(0)
    numdevices = info.get('deviceCount')
    devices = []
    for i in range(0, numdevices):
        if (p.get_device_info_by_host_api_device_index(0, i).get('maxInputChannels')) > 0:
            devices.append((i, p.get_device_info_by_host_api_device_index(0, i).get('name')))
    p.terminate()
    return devices

def get_output_devices():
    p = pyaudio.PyAudio()
    info = p.get_host_api_info_by_index(0)
    numdevices = info.get('deviceCount')
    devices = []
    for i in range(0, numdevices):
        if (p.get_device_info_by_host_api_device_index(0, i).get('maxOutputChannels')) > 0:
            devices.append((i, p.get_device_info_by_host_api_device_index(0, i).get('name')))
    p.terminate()
    return devices

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--mode",
        type=str,
        default=DEFAULT_MODE,
        help="pixels to stream from",
        choices=["camera", "screen", "none"],
    )
    args = parser.parse_args()
    main = AudioLoop(video_mode=args.mode)
    asyncio.run(main.run())