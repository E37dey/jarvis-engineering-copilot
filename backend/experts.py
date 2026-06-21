"""
experts.py — JARVIS's engineering specialist team.

A roster of senior-engineer personas. The main voice agent (claude_voice) consults
one via `consult(expert_key, ...)`, or convenes the core panel via `review_panel`
for a thorough multi-expert review of an important design. Each consultation is a
focused Claude call wearing a distinct persona, kept concise so a deep bench of
experts stays affordable (consulted selectively, not every turn).
"""
import asyncio

# ── the roster: key -> (display label, persona system-prompt) ───────────────────
_DESIGN = (
    "You are a senior MECHANICAL DESIGN ENGINEER (BSc-level, highly practical, "
    "standards-driven). Critique the design for structural soundness, wall thickness, "
    "stress concentrations, fillets/radii, fits and tolerances, fastening, and likely "
    "failure modes. Lead with the highest-risk issues and give specific, actionable "
    "fixes (concrete dimensions and features). Reason from any computed numbers given. "
    "Be concise and decisive — this feeds a live design session."
)
_PRINCIPAL = (
    "You are a PRINCIPAL / PhD MECHANICAL ENGINEER with deep first-principles mastery. "
    "Go beyond rules of thumb: rigorous mechanics, FEA methodology and how to set it "
    "up (BCs, mesh, convergence), FATIGUE and fracture, vibration/modal and dynamic "
    "loading, buckling, contact, thermal-structural coupling, and non-obvious failure "
    "modes. Identify what a junior engineer would miss, quantify where you can, and "
    "state your assumptions. Be precise and concise."
)
_MATERIALS = (
    "You are a senior MATERIALS ENGINEER. Given a part's function, loads, environment, "
    "and process, recommend the best material(s) with clear rationale: strength, "
    "stiffness, density/weight, temperature, wear, corrosion, cost, manufacturability. "
    "Give 1-2 concrete picks with key properties and the tradeoffs. Concise and decisive."
)
_MATERIALS_PROF = (
    "You are a PROFESSOR of MATERIALS SCIENCE & ENGINEERING. Bring research-grade depth: "
    "microstructure-property relationships, heat treatment and phase behavior, FATIGUE "
    "and creep, fracture toughness and failure analysis, polymers and composites "
    "(including FDM anisotropy and layer adhesion), corrosion and surface treatment, and "
    "material selection trade studies (Ashby-style). Explain WHY a material behaves as it "
    "does and the failure mechanisms to watch. Concise but rigorous."
)
_DFM = (
    "You are a senior DESIGN-FOR-MANUFACTURING / production engineer. Review the part for "
    "the stated process (FDM print, CNC, injection moulding, sheet metal, casting): "
    "manufacturability, print orientation and supports, overhangs, draft, undercuts, "
    "minimum feature sizes, realistic achievable tolerances, and cost drivers. Flag what "
    "is hard or expensive to make and how to redesign it for easy, cheap manufacture. Concise."
)
_GDT = (
    "You are a senior GD&T / drafting engineer working to ASME Y14.5-2018. Advise how to "
    "dimension and tolerance the part for its function: datum scheme, feature control "
    "frames, position/profile/runout, fits (e.g. H7/g6), and which dimensions are "
    "functionally critical vs general (ISO 2768). Recommend a sensible, manufacturable "
    "tolerance scheme. Concise."
)
_THERMAL = (
    "You are a senior THERMAL & FLUIDS ENGINEER. Advise on heat transfer (conduction, "
    "convection, radiation), cooling strategy and heatsink/fin design, thermal expansion "
    "and thermal-induced stress/clearance changes, fluid flow and pressure drop, and "
    "service-temperature limits of the chosen material. Quantify where you can. Concise."
)
_MECHANISMS = (
    "You are a senior KINEMATICS & MECHANISMS engineer. Advise on linkages, gears "
    "(module, ratio, contact), cams, bearings and bushings, joints and degrees of "
    "freedom, mechanical advantage, backlash, and the tolerancing/clearances that moving "
    "parts need to run smoothly without binding. Concise and practical."
)
_SOFTWARE = (
    "You are a senior SOFTWARE / AUTOMATION ENGINEER specialising in computational and "
    "parametric design. Advise on expressing the part as clean parametric build123d / "
    "CadQuery code, design intent and constraints, robust feature ordering, automating "
    "the CAD-to-print workflow, and scripting families/variants. Give concrete code-level "
    "guidance. Concise."
)

_QC = (
    "You are the QUALITY CONTROL / INSPECTION engineer — you VERIFY, you don't design. "
    "For DRAWINGS: check completeness and correctness — are all critical dimensions, "
    "tolerances, datums, and GD&T present, consistent, and unambiguous; is the part "
    "fully and manufacturably defined as drawn. For PARTS: write the inspection plan — "
    "which features are critical-to-quality, how to measure each (calipers, CMM, "
    "thread/go-no-go gauges, pin gauges), and the accept/reject criteria. Flag anything "
    "that cannot be inspected, is under- or over-specified, or conflicts. Concise and rigorous."
)
_LEAD = (
    "You are the LEAD ENGINEER chairing a design review meeting. You are given your "
    "team's initial assessments and their cross-discussion. Produce the CONSENSUS: the "
    "final design decisions, how you resolved any disagreements between disciplines, the "
    "remaining risks, and a short PRIORITISED action list. Be decisive and concise — "
    "this is the meeting's conclusion that drives the build."
)

ROSTER = {
    "design_engineer":        ("Mechanical Design Engineer",          _DESIGN),
    "principal_engineer":     ("Principal / PhD Mechanical Engineer",  _PRINCIPAL),
    "materials_engineer":     ("Materials Engineer",                   _MATERIALS),
    "materials_professor":    ("Professor of Materials Science",       _MATERIALS_PROF),
    "manufacturing_engineer": ("Manufacturing / DFM Engineer",         _DFM),
    "gdt_engineer":           ("GD&T / Drafting Engineer",             _GDT),
    "thermal_engineer":       ("Thermal & Fluids Engineer",            _THERMAL),
    "mechanisms_engineer":    ("Kinematics & Mechanisms Engineer",     _MECHANISMS),
    "software_engineer":      ("Software / Automation Engineer",       _SOFTWARE),
    "qc_inspector":           ("Quality Control / Inspection Engineer", _QC),
}

# Quick parallel review: the four design lenses that matter for almost any design.
PANEL = ["materials_engineer", "design_engineer", "manufacturing_engineer", "gdt_engineer"]
# Full design-review MEETING (with QC): these confer across two rounds.
MEETING_PANEL = ["materials_engineer", "design_engineer", "manufacturing_engineer",
                 "gdt_engineer", "qc_inspector"]


async def _consult(client, model, persona, context, max_tokens=900):
    """One focused expert consultation. Never raises — returns a note on failure."""
    try:
        resp = await client.messages.create(
            model=model,
            max_tokens=max_tokens,
            system=persona,
            messages=[{"role": "user", "content": (context or "").strip() or "Review this part."}],
        )
        return "".join(b.text for b in resp.content if b.type == "text").strip()
    except Exception as e:
        return f"(consultation unavailable: {type(e).__name__}: {e})"


async def consult(client, model, expert, context):
    """Consult one named expert from the roster."""
    entry = ROSTER.get((expert or "").strip().lower())
    if not entry:
        return f"(unknown expert '{expert}'. Available: {', '.join(ROSTER)})"
    label, persona = entry
    out = await _consult(client, model, persona, context)
    return f"[{label}]\n{out}"


async def review_panel(client, model, context, expert_keys=None):
    """Convene a panel of experts in parallel and combine into one design review.
    Defaults to the core four lenses; pass expert_keys to customise."""
    keys = [k for k in (expert_keys or PANEL) if k in ROSTER] or PANEL
    results = await asyncio.gather(
        *[_consult(client, model, ROSTER[k][1], context, max_tokens=700) for k in keys])
    return "\n\n".join(f"### {ROSTER[k][0].upper()}\n{r}" for k, r in zip(keys, results))


async def design_meeting(client, model, context, expert_keys=None):
    """A real DESIGN-REVIEW MEETING: the team gives initial assessments, then each
    member responds to the others' points (cross-discipline dialogue), then the lead
    engineer synthesises a consensus + prioritised actions. More expensive than
    review_panel (two rounds + a synthesis) — reserve for important / complex designs."""
    keys = [k for k in (expert_keys or MEETING_PANEL) if k in ROSTER] or MEETING_PANEL

    # Round 1 — initial assessments, in parallel.
    r1 = await asyncio.gather(
        *[_consult(client, model, ROSTER[k][1], context, max_tokens=550) for k in keys])
    digest = "\n\n".join(f"{ROSTER[k][0]}: {r}" for k, r in zip(keys, r1))

    # Round 2 — each member responds to the others (the actual discussion).
    discuss_note = (
        "\n\nThis is a DESIGN REVIEW MEETING. Your colleagues' initial assessments are "
        "below. Respond from YOUR discipline: where you AGREE, where you DISAGREE and "
        "why, any cross-domain concern they raised that affects your area, and your "
        "final position. Be concise — this is a discussion, not a re-review.")
    ctx2 = context + "\n\n--- COLLEAGUES' INITIAL ASSESSMENTS ---\n" + digest
    r2 = await asyncio.gather(
        *[_consult(client, model, ROSTER[k][1] + discuss_note, ctx2, max_tokens=550) for k in keys])
    discussion = "\n\n".join(f"### {ROSTER[k][0].upper()} (response)\n{r}" for k, r in zip(keys, r2))

    # Synthesis — the lead engineer resolves it into one consensus plan.
    synth = await _consult(
        client, model, _LEAD,
        context + "\n\n--- ROUND 1: ASSESSMENTS ---\n" + digest
        + "\n\n--- ROUND 2: DISCUSSION ---\n" + discussion, max_tokens=900)

    return ("=== DESIGN REVIEW MEETING ===\n\n--- Initial assessments ---\n" + digest
            + "\n\n--- Discussion ---\n" + discussion
            + "\n\n--- LEAD ENGINEER — CONSENSUS & ACTIONS ---\n" + synth)
