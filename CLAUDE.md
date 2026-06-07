# CLAUDE.md — JARVIS Engineering Co-Pilot (ada_v2)

## Project
JARVIS is a mechanical-design + 3D-printing **engineering co-pilot**, forked/extended
from `ada_v2`. Voice + multimodal assistant that designs, dimensions, and prints
real parts.

- **Backend:** Python (FastAPI + Socket.IO). Conda env **`ada_v2`**, dev server on
  port **8237**. Branch: `feat/jarvis-engineering-copilot`.
- **Frontend:** Electron + React + Three.js (@react-three/fiber/drei) + Vite.
- **Brain:** Gemini Live API (voice/orchestration) + Anthropic **Claude (claude-opus-4-8)**
  for CAD code-gen & vision (`cad_agent.py`).
- **CAD kernels:** build123d (primary, OpenCascade) + CadQuery (alt). FreeCAD 1.0 for
  external conversion.

### Key backend files (`backend/`)
- `ada.py` — main AudioLoop + ~29 Gemini tools + dispatch (`consult_engineering_reference`,
  CAD/print/project/smart-home/system/Hermes tools).
- `cad_agent.py` — Claude CAD agent; `system_instruction` has the build123d/CadQuery
  cheat-sheet + the **ASME Y14.5-2018 GD&T reference** (injected from `references/`).
- `drawing.py` — procedural 2D engineering drawings (ASME Y14.5-2018-compliant GD&T:
  position@MMC; orientation/profile RFS per Rule #2).
- `references/` — PhD-level engineering knowledge library (12 docs: GD&T, manufacturing,
  materials, mechanical design, drafting, generative design, thermo/fluid, FEA, welding,
  hydraulics/pneumatics, tolerance stack-up, kinematics). Read on demand via the
  `consult_engineering_reference` tool.
- `server.py` (Socket.IO), `memory_store.py` (skills/jobs), `topopt.py` (SIMP topology
  opt), `lattice.py` (gyroid), `print_analysis.py`, `freecad_bridge.py`, `security.py`.

### Security rules (NON-NEGOTIABLE)
- **`.env` is gitignored and must NEVER be committed.** Before every commit, secret-scan
  the staged diff (`sk-ant-`, `sk_…`, `AIza`, `AQ.Ab`, `API_KEY=`); inline `.gitignore`
  comments don't work — already-tracked files need `git rm --cached`.
- Do NOT commit `settings.json` (runtime) or `jarvis_memory.json` or figure/voice assets.
- `security.py` blocklist (rm-rf, format, shutdown, del, fork-bomb, pipe-to-shell,
  reg delete), `.env`/secret read blocking, and secret redaction **must remain**.
- Every sensitive access/action/permission requires explicit confirmation.

### Run
- Backend: activate conda env `ada_v2`, run the FastAPI/Socket.IO server (port 8237).
- A dev-server restart is required to load new Gemini tools or reference files.

---

## Behavioral guidelines
*(Source: github.com/multica-ai/andrej-karpathy-skills — behavioral guidelines from
Andrej Karpathy's observations on LLM coding pitfalls. No license stated upstream.)*

**Tradeoff:** These guidelines bias toward caution over speed. For trivial tasks, use judgment.

### 1. Think Before Coding
**Don't assume. Don't hide confusion. Surface tradeoffs.**
Before implementing:
- State your assumptions explicitly. If uncertain, ask.
- If multiple interpretations exist, present them — don't pick silently.
- If a simpler approach exists, say so. Push back when warranted.
- If something is unclear, stop. Name what's confusing. Ask.

### 2. Simplicity First
**Minimum code that solves the problem. Nothing speculative.**
- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" or "configurability" that wasn't requested.
- No error handling for impossible scenarios.
- If you write 200 lines and it could be 50, rewrite it.

Ask yourself: "Would a senior engineer say this is overcomplicated?" If yes, simplify.

### 3. Surgical Changes
**Touch only what you must. Clean up only your own mess.**
When editing existing code:
- Don't "improve" adjacent code, comments, or formatting.
- Don't refactor things that aren't broken.
- Match existing style, even if you'd do it differently.
- If you notice unrelated dead code, mention it — don't delete it.

When your changes create orphans:
- Remove imports/variables/functions that YOUR changes made unused.
- Don't remove pre-existing dead code unless asked.

The test: Every changed line should trace directly to the user's request.

### 4. Goal-Driven Execution
**Define success criteria. Loop until verified.**
Transform tasks into verifiable goals:
- "Add validation" → "Write tests for invalid inputs, then make them pass"
- "Fix the bug" → "Write a test that reproduces it, then make it pass"
- "Refactor X" → "Ensure tests pass before and after"

For multi-step tasks, state a brief plan with a verify check per step. Strong success
criteria let you loop independently; weak criteria ("make it work") require constant
clarification.

---
**These guidelines are working if:** fewer unnecessary changes in diffs, fewer rewrites
due to overcomplication, and clarifying questions come before implementation rather than
after mistakes.
