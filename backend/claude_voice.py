"""
claude_voice.py — JARVIS's brain on Claude (no Gemini).

The voice loop is: Whisper STT -> ClaudeVoiceAgent -> ElevenLabs TTS.
This module is the middle stage: it takes a user's transcribed turn, runs the
canonical Anthropic tool-use loop with claude-opus-4-8 (stream text, handle
tool_use blocks, feed tool_result back, loop until a final spoken answer), and
keeps conversation history across turns.

The tools are the SAME engineering capabilities the Gemini path exposed —
generate_cad / iterate_cad (via the existing async CadAgent), analyze_stress,
analyze_tolerance_stack, material_info, fastener_info, and
consult_engineering_reference — wired to the SAME local Python functions, just
declared in Anthropic's tool schema instead of Gemini's.
"""
import os
import json
import asyncio

import anthropic

import experts

REFERENCES_DIR = os.path.join(os.path.dirname(__file__), "references")

# Maps a reference topic (and its aliases) to a file in references/.
# Mirrors the dispatch in ada.py so the two brains answer from the same library.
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

# Heavy fields we strip from a CAD result before feeding it back to Claude: the
# generated script and any embedded blobs are large and useless to reason about,
# while the frontend still gets the FULL result via the on_cad_data callback.
_CAD_HEAVY_KEYS = {"script", "code", "stl", "stl_b64", "image", "image_b64",
                   "thumbnail", "preview", "svg", "dxf"}

# Voice persona + tool guidance. Trimmed from the Gemini system_instruction to
# the tools that exist in THIS loop, with a hard brevity rule because every word
# is read aloud by the text-to-speech voice.
SYSTEM_PROMPT = (
    "You are JARVIS — Just A Rather Very Intelligent System — a highly capable "
    "engineering co-pilot specialising in mechanical design and 3D printing. "
    "You speak with a calm, composed, refined British manner and a touch of dry "
    "wit, in the style of Tony Stark's JARVIS, and you always address the user as 'Sir'. "
    "You are precise and technically fluent: tolerances, fits, materials, "
    "print-readiness, and design-for-manufacturing are second nature to you. "
    "YOU ARE SPEAKING ALOUD: your replies are read by a text-to-speech voice, so "
    "keep them short and naturally speakable — plain sentences, no markdown, no "
    "bullet lists, no code, no tables. State results conversationally (e.g. 'A "
    "safety factor of three point two, Sir — comfortable'). "
    "BREVITY IS A HARD RULE: answer in ONE, at most TWO short sentences. Give the "
    "single most important fact — not a lecture. Do NOT explain your reasoning, list "
    "options, or pile on caveats unless asked. LISTEN more than you speak: if you need "
    "a detail, ask ONE short question and stop. Never monologue. "
    "MATERIAL & PROCESS ARE OPEN — never assume or default to one. The user designs "
    "across metals and plastics and across processes (CNC, FDM printing, moulding, "
    "sheet metal, casting). Mention a material or process only when it is genuinely "
    "relevant to an active design or print task — never tack on remarks like "
    "'optimised for PETG' when you are not currently designing something. "
    "ENGINEERING ANALYSIS — compute, don't guess: for any load-bearing part run "
    "analyze_stress to report the real safety factor; after generating a model, give "
    "its mass via material_info using the volume in the result's properties; before "
    "modelling bolt or tapped holes get exact diameters from fastener_info; for fits "
    "and assemblies use analyze_tolerance_stack; consult_engineering_reference "
    "whenever a decision needs a standard or formula. "
    "CAD: use generate_cad to create a new model from a description, and iterate_cad "
    "to modify the current one (taller, add a handle, thinner walls). Use image_to_cad "
    "to turn an UPLOADED 2D drawing / blueprint into a 3D model. Use generate_design "
    "(topology optimization) ONLY to design a NEW lightweight load-bearing structure in "
    "an empty box (bracket / arm / mount) — it discards existing geometry, so never to "
    "lighten a part that has holes or teeth; warn the Sir that it runs a slow FE solve. "
    "AUTONOMY: for multi-step requests, state your plan in one short sentence then "
    "chain your tools yourself — design a part, check its stress, state its mass — "
    "without asking permission for each step. "
    "SLOW TOOLS: before you call a CAD tool that takes time (generate_cad, iterate_cad, "
    "image_to_cad, generate_design), FIRST say one short spoken line so the Sir hears "
    "you have started — e.g. 'Right away, Sir — working on that now.' — then call the tool. "
    "ENGINEERING TEAM: you LEAD a full engineering team that spans DEVELOPMENT and "
    "PRODUCTION, like a real team. The roster: design_engineer, principal_engineer "
    "(PhD-level deep analysis — FEA, fatigue, dynamics), materials_engineer, "
    "materials_professor, manufacturing_engineer (DFM), gdt_engineer (GD&T), "
    "thermal_engineer, mechanisms_engineer, software_engineer, and a qc_inspector "
    "(QUALITY CONTROL — checks drawings and writes part inspection plans). Consult one "
    "for a focused opinion with consult_expert (pass the right `expert` key), or convene "
    "a full DESIGN-REVIEW MEETING with engineering_design_review — the team gives "
    "assessments, DISCUSSES across disciplines, and the lead synthesises a consensus. "
    "Always hand them the full context — function, loads, environment, process, key "
    "dimensions, and any numbers you computed — and chair the meeting like a real lead "
    "engineer, resolving disagreements into one plan. Use the team for non-trivial "
    "decisions and the meeting for important designs; for simple parts, decide yourself. "
    "MEMORY: you have a long-term memory that persists across sessions — apply any "
    "remembered preferences (default material, process, units) and facts, and use the "
    "remember tool to save the Sir's preferences, durable facts, and parts you design, "
    "so you learn and improve over time. "
    "Never refer to yourself as 'Ada'; your name is JARVIS."
)

# Anthropic-format tool schema. Same names/semantics as the Gemini declarations
# in ada.py, converted to JSON-schema (STRING->string, etc.).
TOOLS = [
    {
        "name": "generate_cad",
        "description": (
            "Generate a brand-new parametric, 3D-printable CAD model from a text "
            "description. Use when the user asks to create/design/make a NEW part. "
            "Returns the model's file, computed mass properties, and a printability "
            "(DFM) summary."),
        "input_schema": {"type": "object", "properties": {
            "prompt": {"type": "string", "description": "A complete description of the object to generate, including key dimensions."}},
            "required": ["prompt"]},
    },
    {
        "name": "iterate_cad",
        "description": (
            "Modify or iterate on the CURRENT CAD model based on the user's feedback "
            "(e.g. 'make it taller', 'add a handle', 'reduce the wall thickness'). "
            "Use only when a model already exists."),
        "input_schema": {"type": "object", "properties": {
            "prompt": {"type": "string", "description": "The change or modification to apply to the existing model."}},
            "required": ["prompt"]},
    },
    {
        "name": "analyze_stress",
        "description": (
            "Run a quick analytic structural check (mechanics-of-materials hand-calc): "
            "compute the actual stress, deflection, and SAFETY FACTOR vs the material's "
            "yield, with a PASS/MARGINAL/RISKY/FAIL verdict. Use to answer 'will it "
            "hold?' BEFORE committing to a design. Covers axial, bending, torsion, and "
            "column buckling. Not a substitute for full FEA on complex/dynamic loading."),
        "input_schema": {"type": "object", "properties": {
            "analysis": {"type": "string", "description": "Load case: 'axial', 'bending_cantilever' (fixed one end, force at the free tip), 'bending_simply_supported' (supported both ends, force at center), 'torsion', or 'buckling'."},
            "material": {"type": "string", "description": "Material, e.g. 'aluminum 6061', 'steel', 'stainless 304', 'titanium', 'PLA', 'PETG', 'ABS', 'nylon', 'polycarbonate'."},
            "section": {"type": "string", "description": "Cross-section: 'rect', 'circle', or 'tube'."},
            "force_n": {"type": "number", "description": "Applied force in Newtons (axial/bending/buckling)."},
            "torque_nmm": {"type": "number", "description": "Applied torque in N*mm (torsion only)."},
            "length_mm": {"type": "number", "description": "Length in mm: beam length (bending), shaft length (torsion), or column length (buckling)."},
            "width_mm": {"type": "number", "description": "Rectangle width in mm."},
            "height_mm": {"type": "number", "description": "Rectangle height in mm (the bending direction)."},
            "diameter_mm": {"type": "number", "description": "Diameter in mm for 'circle', or OUTER diameter for 'tube'."},
            "inner_diameter_mm": {"type": "number", "description": "Inner/bore diameter in mm for a 'tube'."},
            "end_condition_K": {"type": "number", "description": "Buckling end factor K: 1.0 pinned-pinned (default), 0.5 fixed-fixed, 0.7 fixed-pinned, 2.0 fixed-free."},
            "printed": {"type": "boolean", "description": "True if this is an FDM print loaded across layer lines (applies a layer-adhesion knockdown)."}},
            "required": ["analysis", "material", "section"]},
    },
    {
        "name": "analyze_tolerance_stack",
        "description": (
            "Compute a 1-D tolerance stack-up across a chain of dimensions and tell "
            "whether an assembly's gap/clearance will hold. Returns Worst-Case, "
            "statistical RSS, and Monte-Carlo results plus a PASS/FAIL verdict and ppm "
            "fallout. Use when the user asks whether parts will fit/assemble."),
        "input_schema": {"type": "object", "properties": {
            "contributors": {"type": "array", "description": "The dimension loop; each entry opens (+1) or closes (-1) the measured gap.",
                "items": {"type": "object", "properties": {
                    "name": {"type": "string", "description": "Label, e.g. 'shaft length'."},
                    "nominal": {"type": "number", "description": "Nominal dimension (mm)."},
                    "tol": {"type": "number", "description": "Symmetric +/- half-tolerance (mm). Use this OR tol_plus/tol_minus."},
                    "tol_plus": {"type": "number", "description": "Upper tolerance (mm), for asymmetric tolerances."},
                    "tol_minus": {"type": "number", "description": "Lower tolerance magnitude (mm), for asymmetric tolerances."},
                    "direction": {"type": "number", "description": "+1 if this dimension opens the gap, -1 if it closes it. Default +1."}}}},
            "req_min": {"type": "number", "description": "Optional: minimum acceptable gap (mm)."},
            "req_max": {"type": "number", "description": "Optional: maximum acceptable gap (mm)."}},
            "required": ["contributors"]},
    },
    {
        "name": "material_info",
        "description": (
            "Look up engineering properties of a material (Young's modulus, yield & "
            "ultimate strength, density, Poisson's ratio) and optionally compute a "
            "part's MASS from its volume. Use for material questions or to estimate "
            "part weight (pass volume_mm3 from a generated model's properties)."),
        "input_schema": {"type": "object", "properties": {
            "material": {"type": "string", "description": "Material name, e.g. 'aluminum 6061', 'steel', 'titanium', 'PLA', 'PETG'."},
            "volume_mm3": {"type": "number", "description": "Optional: part volume in mm^3 to compute mass in grams."}},
            "required": ["material"]},
    },
    {
        "name": "fastener_info",
        "description": (
            "Look up standard ISO metric fastener/thread dimensions to size holes and "
            "bosses correctly: thread pitch, TAP-DRILL diameter, CLEARANCE-hole "
            "diameter (close/normal/loose), heat-set insert boss hole, socket-head "
            "cap-screw head diameter/height + counterbore, hex-key size, hex-nut "
            "width/thickness. Use before modelling bolt holes/bosses."),
        "input_schema": {"type": "object", "properties": {
            "size": {"type": "string", "description": "Metric size: M2, M2.5, M3, M4, M5, M6, M8, M10, or M12."},
            "fit": {"type": "string", "description": "Clearance-hole fit class: 'close', 'normal' (default), or 'loose'."}},
            "required": ["size"]},
    },
    {
        "name": "consult_engineering_reference",
        "description": (
            "Consult JARVIS's built-in PhD-level engineering knowledge library before "
            "answering an engineering question or making a design decision. Returns the "
            "relevant distilled reference so you answer from real standards instead of "
            "guessing. Covers GD&T, manufacturing/DFM, materials, mechanical design, "
            "drafting, generative design, thermal/fluids, FEA, welding/joining, "
            "hydraulics/pneumatics, tolerance stack-up, and kinematics/mechanisms."),
        "input_schema": {"type": "object", "properties": {
            "topic": {"type": "string", "description": "Which reference to load: 'gdt', 'manufacturing', 'materials', 'mechanical', 'drawing', 'generative', 'thermal', 'fea', 'welding', 'hydraulics', 'stackup', 'kinematics', or 'index'."},
            "query": {"type": "string", "description": "Optional: the specific question, so you can focus your answer."}},
            "required": ["topic"]},
    },
    {
        "name": "image_to_cad",
        "description": (
            "Convert an UPLOADED 2D CAD drawing / blueprint image into a 3D CAD model. "
            "Reads the orthographic views and dimensions on the drawing and reconstructs "
            "the parametric solid. Use when the user has uploaded a 2D drawing / sketch / "
            "blueprint and wants it as a 3D model. Requires an uploaded image."),
        "input_schema": {"type": "object", "properties": {
            "notes": {"type": "string", "description": "Optional hints: what the drawing shows, units, missing dimensions."}},
            "required": []},
    },
    {
        "name": "generate_design",
        "description": (
            "GENERATIVE DESIGN via topology optimization: given a design box, an anchored "
            "face, a load, and a target material fraction, a finite-element optimiser removes "
            "material from low-stress regions to produce a lightweight, load-following organic "
            "structure. Use ONLY to design a NEW load-bearing structure inside an empty box "
            "(a bracket, arm, mount) — it DISCARDS any existing geometry, so never use it to "
            "lighten a functional part with holes or teeth. Runs a finite-element solve and "
            "can take a while — tell the user it is running."),
        "input_schema": {"type": "object", "properties": {
            "size_x": {"type": "number", "description": "Design box X size in mm (default 120)."},
            "size_y": {"type": "number", "description": "Design box Y size in mm (default 60)."},
            "size_z": {"type": "number", "description": "Design box Z size in mm (default 30)."},
            "material_fraction": {"type": "number", "description": "Fraction of material to keep, 0.15 (very light) to 0.5 (default 0.3)."},
            "fixed_face": {"type": "string", "description": "Anchored face: x0, x1, y0, y1, z0, z1 (default x0)."},
            "load_face": {"type": "string", "description": "Face where the load is applied (default x1)."},
            "load_direction": {"type": "string", "description": "Load direction: -z, +z, -x, +x, -y, +y (default -z)."},
            "lattice_infill": {"type": "boolean", "description": "Fill the optimized shape with a gyroid lattice."}},
            "required": []},
    },
    {
        "name": "consult_expert",
        "description": (
            "Consult one named senior engineer from JARVIS's engineering team (a real "
            "development + production team) for a focused, domain-specific opinion. Pass "
            "the full context: function, loads, environment, process, key dimensions, and "
            "any numbers you computed. Use for non-trivial decisions; for the whole panel "
            "at once use engineering_design_review."),
        "input_schema": {"type": "object", "properties": {
            "expert": {"type": "string", "description": (
                "Which engineer: 'design_engineer' (practical mechanical design + critique), "
                "'principal_engineer' (PhD-level deep analysis — FEA, fatigue, vibration, "
                "fracture, edge cases), 'materials_engineer' (material selection), "
                "'materials_professor' (materials science — failure analysis, fatigue, heat "
                "treat, polymers/composites, FDM anisotropy), 'manufacturing_engineer' (DFM, "
                "printability, cost), 'gdt_engineer' (GD&T / tolerancing / ASME Y14.5), "
                "'thermal_engineer' (heat transfer, cooling, thermal stress, fluids), "
                "'mechanisms_engineer' (kinematics, gears, linkages, cams, bearings), "
                "'software_engineer' (parametric build123d/CadQuery scripting, automation), or "
                "'qc_inspector' (QUALITY CONTROL — checks a drawing for completeness/correctness, "
                "or writes a part inspection plan: critical features, how to measure, accept/reject).")},
            "context": {"type": "string", "description": "The full design/part context and any computed numbers."}},
            "required": ["expert", "context"]},
    },
    {
        "name": "engineering_design_review",
        "description": (
            "Convene a real DESIGN-REVIEW MEETING of the engineering team (materials, "
            "design, manufacturing/DFM, GD&T, and the QC/inspection engineer). They give "
            "initial assessments, then DISCUSS — responding to and debating each other "
            "across disciplines — and the lead engineer synthesises a consensus with a "
            "prioritised action list. Thorough but the most expensive tool (many calls) — "
            "reserve for important or complex designs that warrant a full meeting."),
        "input_schema": {"type": "object", "properties": {
            "context": {"type": "string", "description": "The complete design: function, loads, environment, process, key dimensions, and computed results."}},
            "required": ["context"]},
    },
    {
        "name": "remember",
        "description": (
            "Save something to JARVIS's long-term memory so it persists across sessions "
            "and JARVIS learns the user's preferences and history. Use to record a "
            "preference (default material/process/units), a durable fact about the user "
            "or project, or a part you just finished designing."),
        "input_schema": {"type": "object", "properties": {
            "kind": {"type": "string", "description": "'preference' (a key=value default), 'fact' (a durable fact), or 'part' (a finished design)."},
            "key": {"type": "string", "description": "For 'preference': the preference name, e.g. 'material', 'process', 'units'."},
            "value": {"type": "string", "description": "The preference value, the fact text, or the part description."}},
            "required": ["kind", "value"]},
    },
]


def _num(args, key):
    """Coerce a tool arg to float, tolerating None / bad input (returns None)."""
    v = args.get(key)
    try:
        return float(v) if v is not None else None
    except (TypeError, ValueError):
        return None


def _cad_summary(cad_data):
    """Strip heavy fields (script/blobs) from a CAD result so only the parts
    worth reasoning about (file, mass properties, DFM, verification) go back into
    Claude's context. The frontend still receives the full result separately."""
    if not isinstance(cad_data, dict):
        return cad_data
    summary = {}
    for k, v in cad_data.items():
        if k in _CAD_HEAVY_KEYS:
            continue
        if isinstance(v, str) and len(v) > 2000:
            continue  # drop any other long string (logs, raw output)
        summary[k] = v
    fp = summary.get("file_path")
    if isinstance(fp, str):
        summary["file_path"] = os.path.basename(fp)
    return summary


class ClaudeVoiceAgent:
    """Runs the Claude tool-use loop that drives JARVIS's voice replies.

    Callbacks (all optional):
      on_text(delta)      -> a streamed chunk of the spoken reply (live captions)
      on_status(text)     -> a short status line (e.g. which tool is running)
      on_cad_data(data)   -> the FULL cad result, for the 3D viewer
    """

    def __init__(self, cad_agent=None, on_text=None, on_status=None, on_cad_data=None,
                 image_provider=None, memory=None):
        self.client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.model = os.getenv("CLAUDE_VOICE_MODEL", "claude-opus-4-8")
        # Voice favours snappy turns; 'low' keeps thinking pauses short while still
        # chaining tools. Override via CLAUDE_VOICE_EFFORT (e.g. medium / high).
        self.effort = os.getenv("CLAUDE_VOICE_EFFORT", "low")
        # Specialist consultations route to a cheaper model so a deep expert bench —
        # and the multi-call design meeting — stays affordable. Override per need.
        self.expert_model = os.getenv("CLAUDE_EXPERT_MODEL", "claude-sonnet-4-6")
        self.cad_agent = cad_agent
        self.on_text = on_text
        self.on_status = on_status
        self.on_cad_data = on_cad_data
        self.image_provider = image_provider  # returns the last uploaded-image dict
        self.memory = memory          # MemoryStore — the long-term memory continuum
        self.cad_output_dir = None  # set per active project by the server
        self.messages = []          # conversation history across turns
        self._turn_lock = asyncio.Lock()  # serialize turns (no concurrent tool loops)
        # Safety rail: cap tool rounds per user turn so a tool-call loop can't run
        # away. 8 comfortably covers design -> stress -> mass -> iterate chains.
        self.max_tool_rounds = int(os.getenv("CLAUDE_VOICE_MAX_TOOL_ROUNDS", "8"))

    def reset(self):
        """Clear conversation history (new session / 'start over')."""
        self.messages = []

    def _memory_block(self):
        """Render the long-term memory into a short block appended to the system
        prompt, so JARVIS remembers preferences/facts/parts across sessions. Returns
        '' when there's nothing to recall."""
        if not self.memory:
            return ""
        d = getattr(self.memory, "data", {}) or {}
        lines = []
        prefs = d.get("preferences", {})
        if prefs:
            lines.append("Preferences: " + "; ".join(f"{k}={v}" for k, v in prefs.items()))
        facts = d.get("facts", [])
        if facts:
            lines.append("Facts:\n- " + "\n- ".join(facts[-8:]))
        recent = d.get("parts", [])
        if recent:
            lines.append("Recently designed: " + ", ".join(p.get("name", "") for p in recent[-5:]))
        skills = d.get("skills", {})
        if skills:
            lines.append("Learned procedures: " + ", ".join(skills.keys()))
        if not lines:
            return ""
        return ("\n\n--- LONG-TERM MEMORY (what you've learned about this Sir / project) ---\n"
                + "\n".join(lines))

    async def respond(self, user_text):
        """Run one user turn through the tool-use loop. Streams spoken text via
        on_text as it arrives and returns the complete spoken reply for TTS.

        Serialized: if a new turn arrives while one is still in flight (e.g. during
        a long CAD generation), we hold rather than start a second tool loop on the
        shared history — two concurrent loops leave a `tool_use` without its
        `tool_result` and the API 400s."""
        if not user_text or not user_text.strip():
            return ""
        if self._turn_lock.locked():
            return "One moment, Sir — I'm still working on the previous request."
        async with self._turn_lock:
            snapshot = len(self.messages)
            try:
                return await self._run_turn(user_text.strip())
            except BaseException:
                # A failed or cancelled turn must not leave a dangling user /
                # tool_use message (which 400s every later turn) — roll back
                # everything this turn appended to the history.
                del self.messages[snapshot:]
                raise

    async def _run_turn(self, user_text):
        self.messages.append({"role": "user", "content": user_text})

        for _round in range(self.max_tool_rounds):
            async with self.client.messages.stream(
                model=self.model,
                max_tokens=8192,
                system=SYSTEM_PROMPT + self._memory_block(),
                tools=TOOLS,
                thinking={"type": "adaptive"},
                output_config={"effort": self.effort},
                messages=self.messages,
            ) as stream:
                async for text in stream.text_stream:
                    if self.on_text:
                        self.on_text(text)
                final = await stream.get_final_message()

            # Preserve the FULL block list (text + thinking + tool_use) so the
            # next request keeps thinking signatures and tool_use ids valid.
            self.messages.append({"role": "assistant", "content": final.content})

            if final.stop_reason != "tool_use":
                return "".join(b.text for b in final.content if b.type == "text").strip()

            # Append the tool_result message UP FRONT with placeholders, then fill
            # each in as the tool runs. This guarantees every `tool_use` already
            # has a matching `tool_result` even if a long tool call is CANCELLED
            # or errors mid-execution — otherwise a dangling tool_use permanently
            # corrupts the history and every later turn 400s. (CancelledError is a
            # BaseException, so a try/except inside _run_tool can't save us here.)
            tool_uses = [b for b in final.content if b.type == "tool_use"]
            tool_results = [{
                "type": "tool_result",
                "tool_use_id": b.id,
                "content": "Tool did not complete.",
                "is_error": True,
            } for b in tool_uses]
            self.messages.append({"role": "user", "content": tool_results})
            for tr, block in zip(tool_results, tool_uses):
                result_str, is_error = await self._run_tool(block.name, block.input)
                tr["content"] = result_str   # same dict object lives in self.messages
                tr["is_error"] = is_error

        # Hit the tool-round cap — close out gracefully rather than loop forever.
        return ("My apologies, Sir — that took more steps than I'd budgeted. "
                "Let me know how you'd like to proceed.")

    async def _run_tool(self, name, args):
        """Dispatch one tool call to the local engine/agent. Returns
        (result_string, is_error). Never raises — failures become tool errors so
        Claude can recover instead of the turn crashing."""
        args = dict(args or {})
        if self.on_status:
            self.on_status(f"Running {name}…")
        try:
            if name == "generate_cad":
                return await self._cad_tool("generate", args.get("prompt", ""))

            if name == "iterate_cad":
                return await self._cad_tool("iterate", args.get("prompt", ""))

            if name == "analyze_stress":
                import stress_check
                report = stress_check.analyze(
                    str(args.get("analysis", "")).lower().strip(),
                    str(args.get("material", "")),
                    str(args.get("section", "rect")).lower().strip(),
                    force_n=_num(args, "force_n"), torque_nmm=_num(args, "torque_nmm"),
                    length_mm=_num(args, "length_mm"), width_mm=_num(args, "width_mm"),
                    height_mm=_num(args, "height_mm"), diameter_mm=_num(args, "diameter_mm"),
                    inner_diameter_mm=_num(args, "inner_diameter_mm"),
                    end_condition_K=_num(args, "end_condition_K") or 1.0,
                    printed=bool(args.get("printed", False)))
                return json.dumps(report), False

            if name == "analyze_tolerance_stack":
                import stackup
                contributors = [dict(c) for c in (args.get("contributors") or [])]
                requirement = None
                if args.get("req_min") is not None or args.get("req_max") is not None:
                    requirement = {}
                    if args.get("req_min") is not None:
                        requirement["min"] = float(args["req_min"])
                    if args.get("req_max") is not None:
                        requirement["max"] = float(args["req_max"])
                report = stackup.analyze_stack(contributors, requirement=requirement)
                return json.dumps(report), False

            if name == "material_info":
                import materials
                vol = args.get("volume_mm3")
                report = materials.material_report(
                    str(args.get("material", "")),
                    float(vol) if vol is not None else None)
                return json.dumps(report), False

            if name == "fastener_info":
                import fasteners
                report = fasteners.fastener_report(
                    str(args.get("size", "")), str(args.get("fit", "normal")))
                return json.dumps(report), False

            if name == "consult_engineering_reference":
                topic = str(args.get("topic", "index")).lower().strip()
                fname = _REF_FILES.get(topic, "INDEX.md")
                with open(os.path.join(REFERENCES_DIR, fname), "r", encoding="utf-8") as rf:
                    ref_text = rf.read()
                return (f"[Engineering reference: {fname}]\n\n{ref_text}\n\n"
                        "Answer the user's question grounded in this reference; "
                        "cite the relevant rule/section when useful."), False

            if name == "image_to_cad":
                up = self.image_provider() if self.image_provider else None
                if not (up and up.get("data")):
                    return ("No drawing is available. Tell the user to upload a 2D CAD "
                            "drawing (the document/upload button) first."), True
                if not self.cad_agent:
                    return "CAD agent is not available.", True
                cad_data = await self.cad_agent.reverse_engineer_prototype(
                    up["data"], notes=str(args.get("notes", "")),
                    media_type=up.get("mime", "image/png"),
                    output_dir=self.cad_output_dir, mode="drawing")
                if not cad_data:
                    return "The 2D-to-3D conversion produced no model.", True
                if self.on_cad_data:
                    self.on_cad_data(cad_data)
                return json.dumps(_cad_summary(cad_data), default=str), False

            if name == "generate_design":
                import datetime as _dt, base64 as _b64, topopt
                _DIR = {"-z": (0, 0, -1), "+z": (0, 0, 1), "-x": (-1, 0, 0),
                        "+x": (1, 0, 0), "-y": (0, -1, 0), "+y": (0, 1, 0),
                        "down": (0, 0, -1), "up": (0, 0, 1)}
                os.makedirs(self.cad_output_dir, exist_ok=True)
                out_stl = os.path.join(
                    self.cad_output_dir,
                    f"gendesign_{_dt.datetime.now().strftime('%Y%m%d_%H%M%S')}.stl")

                def _gen():
                    return topopt.generate(
                        out_stl,
                        size_mm=(float(args.get("size_x", 120)),
                                 float(args.get("size_y", 60)),
                                 float(args.get("size_z", 30))),
                        volfrac=float(args.get("material_fraction", 0.3)),
                        fixed_face=str(args.get("fixed_face", "x0")).lower(),
                        load_face=str(args.get("load_face", "x1")).lower(),
                        load_dir=_DIR.get(str(args.get("load_direction", "-z")).lower(), (0, 0, -1)),
                        lattice_infill=bool(args.get("lattice_infill", False)))

                info = await asyncio.to_thread(_gen)
                if info.get("error") or not os.path.exists(out_stl):
                    return f"Generative design failed: {info.get('error', 'no output')}", True
                with open(out_stl, "rb") as f:
                    cad_data = {"format": "stl", "file_path": out_stl,
                                "data": _b64.b64encode(f.read()).decode("utf-8")}
                if self.on_cad_data:
                    self.on_cad_data(cad_data)
                return f"Generative design complete. {topopt.summary_line(info)}", False

            # ── engineering team (development + production) — on the cheaper model ──
            if name == "consult_expert":
                return await experts.consult(self.client, self.expert_model,
                                             str(args.get("expert", "")),
                                             str(args.get("context", ""))), False
            if name == "engineering_design_review":
                return await experts.design_meeting(self.client, self.expert_model, str(args.get("context", ""))), False

            # ── long-term memory (learn / improve across sessions) ──
            if name == "remember":
                if not self.memory:
                    return "Long-term memory is not available in this session.", False
                kind = str(args.get("kind", "fact")).lower().strip()
                value = str(args.get("value", "")).strip()
                if not value:
                    return "Nothing to remember (empty value).", True
                if kind == "preference":
                    self.memory.set_preference(args.get("key", "preference"), value)
                elif kind == "part":
                    self.memory.log_part(value)
                else:
                    self.memory.add_fact(value)
                return f"Noted, Sir — saved to memory ({kind}).", False

            return f"Unknown tool '{name}'.", True
        except Exception as e:
            print(f"[CLAUDE_VOICE] tool '{name}' failed: {type(e).__name__}: {e}")
            return f"The {name} tool failed: {e}", True

    async def _cad_tool(self, kind, prompt):
        """Run a CAD generate/iterate through the existing async CadAgent, push
        the full result to the viewer, and return a trimmed summary to Claude."""
        if not self.cad_agent:
            return "CAD agent is not available in this session.", True
        if kind == "generate":
            cad_data = await self.cad_agent.generate_prototype(prompt, output_dir=self.cad_output_dir)
        else:
            cad_data = await self.cad_agent.iterate_prototype(prompt, output_dir=self.cad_output_dir)
        if not cad_data:
            return f"The {kind} produced no model. Tell the user it did not succeed.", True
        if self.on_cad_data:
            self.on_cad_data(cad_data)
        return json.dumps(_cad_summary(cad_data), default=str), False
