# ADA — JARVIS-Style Engineering Co-Pilot — Design

**Date:** 2026-06-06
**Status:** Approved — implementation started
**Base project:** Fork of [nazirlouis/ada_v2](https://github.com/nazirlouis/ada_v2)

---

## 1. Vision

A cloud-first, voice-driven JARVIS-style desktop assistant whose **core purpose is
mechanical design and 3D printing** — a co-pilot that improves the whole engineering
process, not just generates shapes. The JARVIS personality and holographic UI are the
*interface*; mechanical-engineering rigor (tolerances, DFM, print-readiness, diagnosis)
is the *substance*.

One sentence: *Talk to ADA; it helps you define, design, validate, manufacture, and
diagnose printable mechanical parts — and remembers every loop.*

## 2. Approach (decided)

- **Approach A — Fork & Layer.** Clone ada_v2, get it running, and add new powers as
  additional agents alongside its existing CAD / printer / web / kasa agents.
- **Escape hatch:** if ada_v2 will not launch cleanly on Windows within the first work
  session, pivot to **Approach C (Hybrid):** keep proven modules (build123d CAD agent,
  printer pipeline) and rebuild a clean shell around them.

### Why this works (codebase findings)
The backend is ~5,000 lines of clean, agent-based Python. Each agent is a class that
takes `on_thought` / `on_status` callbacks (to stream to the UI), holds a Gemini
`system_instruction`, and exposes async methods. New capabilities = new agent class +
a Gemini function-declaration in `backend/tools.py` + wiring in `backend/ada.py`.
CAD already uses the **"LLM writes build123d code → run locally → retry 3× on error"**
pattern. The project is already on `gemini-3-pro-preview`.

## 3. Constraints / environment

- **No local 3D printer (yet).** Manufacturing = STL/STEP/3MF export + slicing preview
  now; wireless submission (Moonraker/OctoPrint/PrusaLink — already in ada_v2) the day a
  printer arrives.
- **No NVIDIA GPU.** => **Cloud-first.** Heavy vision / image-to-3D / optimization run on
  cloud APIs, not local models.
- **Camera/webcam:** yes (broken-part capture, optional gesture/face).
- **API budget:** yes (Gemini, ElevenLabs, Meshy/Tripo).
- **Dev machine:** Windows 11, git + Node 25 + npm 11 present; Miniconda3 installed
  (conda not on PATH); system Python 3.14 (ada_v2 needs 3.11 via conda).
- **Working style:** build it, explain as we go (learning mode).

## 4. Architecture

```
Electron shell
 ├── React UI (JARVIS HUD): boot sequence, status rings, live 3D viewport (Three.js)
 └── spawns -> Python FastAPI backend
        Orchestrator (Gemini = the brain: hears, decides, dispatches)
        Agents:
          Voice (Gemini audio + ElevenLabs JARVIS voice + wake word)
          Broken-Part Triage  (camera -> diagnose -> advice / repair-aid / replacement)
          Failed-Print Post-Mortem (same vision pipeline)
          CAD (build123d: code -> geometry -> STL)  [exists]
          Generative Design (goal -> optimized model)
          Reference-to-Model (image -> 3D via Meshy/Tripo)
          Printer (export + slicing preview; wireless later) [exists]
          Memory (parts, prints, specs, design decisions)
        Socket.IO bridges backend <-> UI in real time
```

**Core principle: "LLM decides, code executes."** Gemini picks intent + parameters;
deterministic Python agents do the real work (build123d, API calls, file export).

## 5. The engineering loop (the spine)

```
DEFINE -> DESIGN -> VALIDATE -> MANUFACTURE -> DIAGNOSE -> (iterate)
specs    parametric  DFM/fits/   slice/cost/    failed-print
loads    CAD, voice  print-ready  time/export   + broken part
material iteration                              -> feeds next loop
```

Most "AI CAD" tools only do DESIGN. ADA's differentiator is **VALIDATE** and **DIAGNOSE**.

## 6. Phased roadmap (sequenced by value-per-effort)

| Phase | Name | Delivers |
|---|---|---|
| **0** | Liftoff | Fork cloned, launches on Windows, keys wired. Escape hatch -> C. |
| **1** | JARVIS Shell | HUD, boot sequence, wake word, ElevenLabs JARVIS voice, personality + proactive nudges |
| **2** | Memory | Remembers parts, prints, specs, design decisions across sessions |
| **3** | Diagnose | Broken-part triage (photo -> diagnose -> advice/repair-aid/replacement, measure-from-photo) + failed-print post-mortem |
| **4** | Design & Validate | Conversational parametric CAD; DFM + print-readiness (overhangs, walls, supports, tolerances/fits); material + cost + time estimator |
| **5** | Generative + Polish | Goal -> optimized design; reference-to-model; auto turntable render; full telemetry |

Folded-in features (confirmed): conversational design iteration, material/cost estimator,
failed-print post-mortem, proactive + personality, auto turntable render.

## 7. Cloud services

- **Gemini** — brain (voice + vision/diagnosis reasoning). Already integrated.
- **ElevenLabs** — JARVIS voice (calm British delivery).
- **Meshy or Tripo** — image -> 3D reconstruction (replacement parts, reference-to-model).

Keys added per phase, not all upfront.

## 8. Headline data flow — Broken-Part Triage

```
"ADA, what's wrong with this?" + hold part to webcam (coin/ruler in frame)
 -> capture frame
 -> Gemini Vision: identify part, material, break type, estimate size from scale ref
 -> Gemini decides path:
      trivial      -> spoken advice
      repair aid   -> CAD agent models splint/bracket -> STL preview
      replacement  -> Meshy image->3D -> clean model -> STL preview
 -> 3D viewport shows result; ADA explains in voice
 -> (later) export / send to printer
```

## 9. Error handling & guardrails

- **Graceful degradation:** image->3D fails -> fall back to repair-aid; cloud call fails
  -> ADA says so *in character*, never silently breaks.
- **Cost guardrails:** confirm before expensive image->3D calls.
- **Validation gate:** nothing exports/prints without a print-readiness check + preview.

## 10. Backlog (captured, pulled in as phases complete)

**Design intelligence:** reverse-engineer by calipers/voice; standard-parts library
(M3/bearings/heat-set inserts/ISO-DIN); thread & insert generation; tolerance stack-up;
design-intent parametrics; version history & design diffs.

**Validation & analysis:** print-orientation optimizer (anisotropy-aware);
load-case -> infill/wall advisor; stress/safety-factor estimate (FEA-lite; SimScale later);
overhang/draft heatmap; lightweighting (lattice/gyroid).

**Manufacturing & shop:** material selector advisor; calibration assistant; filament
inventory; slicer-profile management; BOM + print list.

**Documentation & knowledge:** 2D engineering drawings (basic GD&T); datasheet ingestion;
engineering knowledge base (RAG).

**Mesh & interop:** import + modify STL/STEP; mesh repair; **Fusion 360 interop**
(bridge to existing CAD-Assistant add-in).

**Printing integrations:** **Bambu Lab support** (user has occasional, non-owned access;
SimplyPrint Bambu connector already runs on this machine on port 8000). ada_v2 supports
Moonraker/OctoPrint/PrusaLink only — Bambu uses its own MQTT/cloud protocol, so this is a
real integration task. Promote when reliable printer access exists.

**Moonshots:** AR overlay (ghost the repair part onto the broken object); local model
fallback (when a GPU arrives); vendor sourcing (find/order an M3 bolt with approval);
mobile companion (snap broken part on phone -> lands in ADA).

**Top backlog picks to promote early:** reverse-engineer by calipers/voice;
print-orientation optimizer; material selector advisor; datasheet ingestion;
Fusion 360 interop.

## 11. Phase 0 outcome (2026-06-06)

Liftoff succeeded; **escape hatch not needed** (Approach A holds).
- Node deps installed (271 pkgs).
- Conda env `ada_v2` created from **conda-forge** (Anaconda ToS gate blocked default channels);
  Python 3.11.15. All backend imports load (MediaPipe, build123d/OCP, PyAudio).
- `electron/main.js`: backend interpreter now resolved from `ADA_PYTHON_PATH` in `.env`
  (was hardcoded `spawn('python')` -> would have used system Python 3.14).
- **Backend port relocated 8000 -> 8237** (SimplyPrint Bambu connector owns 8000).
  Updated: `backend/server.py`, `electron/main.js` (x3), `src/App.jsx`.
- Backend boots in ~3s and serves `/status` 200.
- Pending: real `GEMINI_API_KEY` in `.env`; first full Electron launch.

## 12. Risks

- ada_v2 Windows setup friction (MediaPipe/PyAudio/build123d/Electron) -> escape hatch to C.
- Cloud cost creep -> confirmation gates on expensive calls.
- Scope creep -> backlog discipline; build phase-by-phase.
