"""
JarvisVoice — ElevenLabs text-to-speech for JARVIS's spoken output.

The Gemini native-audio model is used only for real-time understanding + turn
taking; its generated speech is discarded. Instead we take the model's
output_transcription text and synthesize it here with a chosen ElevenLabs voice,
streaming raw PCM (24 kHz, 16-bit mono) so it drops straight into the existing
pyaudio playback queue (RECEIVE_SAMPLE_RATE = 24000, paInt16).
"""
import os
import re
import asyncio
import httpx

ELEVEN_BASE = "https://api.elevenlabs.io/v1"


def _normalize_for_speech(text):
    """Expand engineering notation into words so the TTS reads it naturally instead
    of garbling it (e.g. '80x50x5mm' -> '80 by 50 by 5 millimeters'). Affects only
    the SPOKEN audio, never the on-screen text."""
    t = text
    # Dimension chains: 80x50x5 -> "80 by 50 by 5" (run a few times for A x B x C)
    for _ in range(4):
        t = re.sub(r'(\d(?:\.\d+)?)\s*[x×]\s*(\d(?:\.\d+)?)', r'\1 by \2', t)
    t = t.replace('Ø', 'diameter ').replace('⌀', 'diameter ').replace('×', ' by ')
    t = t.replace('°', ' degrees').replace('±', ' plus or minus ')
    # Units immediately after a number -> spoken words
    t = re.sub(r'(\d(?:\.\d+)?)\s*mm\b', r'\1 millimeters', t, flags=re.IGNORECASE)
    t = re.sub(r'(\d(?:\.\d+)?)\s*cm\b', r'\1 centimeters', t, flags=re.IGNORECASE)
    t = re.sub(r'(\d(?:\.\d+)?)\s*kg\b', r'\1 kilograms', t, flags=re.IGNORECASE)
    t = re.sub(r'(\d(?:\.\d+)?)\s*g\b', r'\1 grams', t)
    t = re.sub(r'(\d(?:\.\d+)?)\s*N\b', r'\1 newtons', t)
    t = re.sub(r'(\d(?:\.\d+)?)\s*mph\b', r'\1 miles per hour', t, flags=re.IGNORECASE)
    t = re.sub(r'(\d(?:\.\d+)?)\s*Nm\b', r'\1 newton meters', t)
    return t

# Default premade voice: "Daniel" — British, deep, authoritative. A good JARVIS.
DEFAULT_VOICE_ID = "onwK4e9ZLuTAKqWW03F9"
# Turbo model: high clarity with still-low latency (Flash is faster but muddier).
DEFAULT_MODEL_ID = "eleven_turbo_v2_5"


class JarvisVoice:
    def __init__(self, api_key=None, voice_id=None, model_id=None):
        self.api_key = api_key or os.getenv("ELEVENLABS_API_KEY")
        self.voice_id = voice_id or os.getenv("ELEVENLABS_VOICE_ID", DEFAULT_VOICE_ID)
        self.model_id = model_id or os.getenv("ELEVENLABS_MODEL_ID", DEFAULT_MODEL_ID)
        self.enabled = bool(self.api_key)
        self.quota_exceeded = False  # set True on 401/quota so caller can fall back
        self.consecutive_failures = 0  # transient connect failures in a row -> caller can fall back to native
        if self.enabled:
            print(f"[VOICE] JarvisVoice ready (voice={self.voice_id}, model={self.model_id})")
        else:
            print("[VOICE] ELEVENLABS_API_KEY not set — JARVIS voice disabled, using native audio.")

    async def synthesize(self, text):
        """Async generator yielding raw PCM (24kHz, 16-bit mono) chunks for `text`."""
        if not self.enabled or not text or not text.strip():
            return
        # optimize_streaming_latency trades quality for faster first audio — level 3 was
        # muddy; 1 keeps speech clear while staying responsive.
        url = (f"{ELEVEN_BASE}/text-to-speech/{self.voice_id}/stream"
               f"?output_format=pcm_24000&optimize_streaming_latency=1")
        payload = {
            "text": _normalize_for_speech(text.strip()),
            "model_id": self.model_id,
            "voice_settings": {
                "stability": 0.45,        # a touch of expressiveness, still composed
                "similarity_boost": 0.8,
                "style": 0.0,
                "use_speaker_boost": True,
            },
        }
        headers = {"xi-api-key": self.api_key, "Content-Type": "application/json"}
        # Retry transient connection drops (network blips) up to MAX_ATTEMPTS,
        # but only while NO audio has been emitted yet — once streaming starts we
        # can't cleanly restart mid-utterance.
        # FAIL-FAST timeout: first audio byte normally arrives in 1-3s, so a short
        # read timeout means a hung ElevenLabs stream fails in ~10s (then native
        # fallback) instead of freezing JARVIS for a full minute.
        MAX_ATTEMPTS = 2
        timeout = httpx.Timeout(12.0, connect=8.0)
        for attempt in range(MAX_ATTEMPTS):
            produced = False
            try:
                async with httpx.AsyncClient(timeout=timeout) as client:
                    async with client.stream("POST", url, headers=headers, json=payload) as resp:
                        if resp.status_code != 200:
                            body = await resp.aread()
                            print(f"[VOICE] TTS error {resp.status_code}: {body[:200]}")
                            # Quota/auth exhaustion -> caller falls back to native voice. Don't retry.
                            if resp.status_code in (401, 429) and (b"quota" in body or b"unauthorized" in body.lower()):
                                self.quota_exceeded = True
                            return
                        self.consecutive_failures = 0  # a good connection resets the streak
                        async for chunk in resp.aiter_bytes():
                            if chunk:
                                produced = True
                                yield chunk
                return  # streamed successfully
            except (httpx.ConnectError, httpx.ConnectTimeout, httpx.ReadTimeout,
                    httpx.ReadError, httpx.RemoteProtocolError, httpx.PoolTimeout) as e:
                if produced:
                    print(f"[VOICE] TTS stream dropped mid-utterance: {type(e).__name__}: {e}")
                    return  # partial audio already played; don't duplicate it
                if attempt < MAX_ATTEMPTS - 1:
                    wait = 0.4 * (attempt + 1)
                    print(f"[VOICE] TTS connect failed ({type(e).__name__}); retry {attempt + 1}/{MAX_ATTEMPTS - 1} in {wait}s")
                    await asyncio.sleep(wait)
                    continue
                self.consecutive_failures += 1
                print(f"[VOICE] TTS request failed after {MAX_ATTEMPTS} attempts: {type(e).__name__}: {e}")
                return
            except Exception as e:
                self.consecutive_failures += 1
                print(f"[VOICE] TTS request failed: {type(e).__name__}: {e}")
                return
