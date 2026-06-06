"""
BrokenPartAgent — JARVIS's mechanical diagnosis of a photographed part.

Uses Claude (Anthropic) vision + structured output. Given an image (and optional
note), it identifies the part, assesses the damage, and decides the fix path:
  - advice       : a verbal fix (glue, clamp, replace hardware) — no model needed
  - repair_aid   : design a small printable helper (splint/bracket/clamp/adapter)
  - replacement  : reconstruct the whole part for reprinting

When a CAD model is warranted it returns a `cad_prompt` that the CadAgent
(build123d) turns into an STL.
"""
import os
import base64
import anthropic
from pydantic import BaseModel
from typing import List, Optional
from dotenv import load_dotenv

load_dotenv()


class Diagnosis(BaseModel):
    part_name: str
    material_guess: str
    damage_type: str
    severity: str                 # low | medium | high
    approach: str                 # advice | repair_aid | replacement
    spoken_summary: str           # what JARVIS says aloud (concise, in-character)
    fix_steps: List[str]
    cad_prompt: Optional[str] = None   # build123d description, or null for advice-only


SYSTEM = (
    "You are JARVIS, a meticulous mechanical engineer assisting with repair and 3D printing. "
    "Analyse the photographed component and diagnose it for the user (address them as 'Sir'). "
    "Decide the smartest fix approach: 'advice' (trivial fix, no print — glue/clamp/replace a "
    "fastener), 'repair_aid' (design a small PRINTABLE helper: splint, bracket, clamp, adapter, "
    "gusset), or 'replacement' (reprint the whole part). "
    "If a print is warranted, write 'cad_prompt' as a precise, self-contained description for a "
    "build123d CAD engineer with concrete mm dimensions and geometry (assume reasonable sizes if "
    "unknown and say so). Otherwise set cad_prompt to null. "
    "Keep 'spoken_summary' to 1-2 concise, composed sentences as JARVIS would say them."
)


class BrokenPartAgent:
    def __init__(self, on_status=None):
        self.client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.model = os.getenv("CLAUDE_VISION_MODEL", "claude-opus-4-8")
        self.on_status = on_status

    async def diagnose(self, image_bytes: bytes, user_note: str = "") -> Optional[Diagnosis]:
        note = f"\n\nUser note: {user_note}" if user_note else ""
        b64 = base64.standard_b64encode(image_bytes).decode("utf-8")
        try:
            if self.on_status:
                self.on_status("analyzing")
            resp = await self.client.messages.parse(
                model=self.model,
                max_tokens=4000,
                thinking={"type": "adaptive"},
                system=SYSTEM,
                messages=[{
                    "role": "user",
                    "content": [
                        {"type": "image", "source": {
                            "type": "base64", "media_type": "image/jpeg", "data": b64}},
                        {"type": "text", "text": "Diagnose this component." + note},
                    ],
                }],
                output_format=Diagnosis,
            )
            return resp.parsed_output  # validated Diagnosis, or None on refusal
        except Exception as e:
            print(f"[BrokenPart] diagnose error: {type(e).__name__}: {e}", flush=True)
            if self.on_status:
                self.on_status("error")
            return None
