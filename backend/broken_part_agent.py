"""
BrokenPartAgent — JARVIS's mechanical diagnosis of a photographed part.

Given an image (and optional user note), it asks Gemini Vision to identify the
part, assess the damage, and decide the smartest fix path:
  - advice       : a verbal fix (glue, clamp, replace hardware) — no model needed
  - repair_aid   : design a small printable helper (splint/bracket/clamp/adapter)
  - replacement  : reconstruct the whole part for reprinting

When a CAD model is warranted it returns a `cad_prompt` that the existing
CadAgent (build123d) turns into an STL.
"""
import os
import json
from google import genai
from google.genai import types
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


class BrokenPartAgent:
    def __init__(self, on_status=None):
        self.client = genai.Client(http_options={"api_version": "v1beta"}, api_key=os.getenv("GEMINI_API_KEY"))
        # gemini-2.5-flash: multimodal + structured output, available on free tier
        # (gemini-3-pro is limit:0 on free tier -> 429). Override via GEMINI_VISION_MODEL.
        self.model = os.getenv("GEMINI_VISION_MODEL", "gemini-2.5-flash")
        self.on_status = on_status

    async def diagnose(self, image_bytes: bytes, user_note: str = "") -> Optional[Diagnosis]:
        note = f"\nUser note: {user_note}" if user_note else ""
        prompt = (
            "You are JARVIS, a meticulous mechanical engineer assisting with repair and 3D printing. "
            "Analyse the photographed component and diagnose it for the user (address them as 'Sir').\n"
            "Decide the smartest fix approach:\n"
            "- 'advice': trivial fix with no print needed (e.g. glue + clamp, tighten, replace a standard fastener).\n"
            "- 'repair_aid': design a small PRINTABLE helper that mends/reinforces it (splint, bracket, clamp, adapter, gusset).\n"
            "- 'replacement': the part should be reprinted whole.\n"
            "If a print is warranted, write 'cad_prompt' as a precise, self-contained description for a build123d CAD engineer "
            "(give concrete mm dimensions and geometry; assume reasonable sizes if unknown and say so). Otherwise set cad_prompt to null.\n"
            "Keep 'spoken_summary' to 1-2 concise, composed sentences as JARVIS would say them."
            f"{note}"
        )
        try:
            if self.on_status:
                self.on_status("analyzing")
            resp = self.client.models.generate_content(
                model=self.model,
                contents=[
                    types.Part.from_bytes(data=image_bytes, mime_type="image/jpeg"),
                    prompt,
                ],
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=Diagnosis,
                ),
            )
            # SDK parses into the schema when response_schema is a pydantic model
            if getattr(resp, "parsed", None):
                return resp.parsed
            return Diagnosis(**json.loads(resp.text))
        except Exception as e:
            print(f"[BrokenPart] diagnose error: {type(e).__name__}: {e}", flush=True)
            if self.on_status:
                self.on_status("error")
            return None
