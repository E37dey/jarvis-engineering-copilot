"""
JarvisVoice — ElevenLabs text-to-speech for JARVIS's spoken output.

The Gemini native-audio model is used only for real-time understanding + turn
taking; its generated speech is discarded. Instead we take the model's
output_transcription text and synthesize it here with a chosen ElevenLabs voice,
streaming raw PCM (24 kHz, 16-bit mono) so it drops straight into the existing
pyaudio playback queue (RECEIVE_SAMPLE_RATE = 24000, paInt16).
"""
import os
import httpx

ELEVEN_BASE = "https://api.elevenlabs.io/v1"

# Default premade voice: "Daniel" — British, deep, authoritative. A good JARVIS.
DEFAULT_VOICE_ID = "onwK4e9ZLuTAKqWW03F9"
# Flash model: lowest latency (good for snappy conversation). Override via env.
DEFAULT_MODEL_ID = "eleven_flash_v2_5"


class JarvisVoice:
    def __init__(self, api_key=None, voice_id=None, model_id=None):
        self.api_key = api_key or os.getenv("ELEVENLABS_API_KEY")
        self.voice_id = voice_id or os.getenv("ELEVENLABS_VOICE_ID", DEFAULT_VOICE_ID)
        self.model_id = model_id or os.getenv("ELEVENLABS_MODEL_ID", DEFAULT_MODEL_ID)
        self.enabled = bool(self.api_key)
        self.quota_exceeded = False  # set True on 401/quota so caller can fall back
        if self.enabled:
            print(f"[VOICE] JarvisVoice ready (voice={self.voice_id}, model={self.model_id})")
        else:
            print("[VOICE] ELEVENLABS_API_KEY not set — JARVIS voice disabled, using native audio.")

    async def synthesize(self, text):
        """Async generator yielding raw PCM (24kHz, 16-bit mono) chunks for `text`."""
        if not self.enabled or not text or not text.strip():
            return
        # optimize_streaming_latency trades a little quality for faster first audio.
        url = (f"{ELEVEN_BASE}/text-to-speech/{self.voice_id}/stream"
               f"?output_format=pcm_24000&optimize_streaming_latency=3")
        payload = {
            "text": text.strip(),
            "model_id": self.model_id,
            "voice_settings": {
                "stability": 0.45,        # a touch of expressiveness, still composed
                "similarity_boost": 0.8,
                "style": 0.0,
                "use_speaker_boost": True,
            },
        }
        headers = {"xi-api-key": self.api_key, "Content-Type": "application/json"}
        try:
            async with httpx.AsyncClient(timeout=60) as client:
                async with client.stream("POST", url, headers=headers, json=payload) as resp:
                    if resp.status_code != 200:
                        body = await resp.aread()
                        print(f"[VOICE] TTS error {resp.status_code}: {body[:200]}")
                        # Flag quota/auth exhaustion so the caller can fall back to native voice.
                        if resp.status_code in (401, 429) and (b"quota" in body or b"unauthorized" in body.lower()):
                            self.quota_exceeded = True
                        return
                    async for chunk in resp.aiter_bytes():
                        if chunk:
                            yield chunk
        except Exception as e:
            print(f"[VOICE] TTS request failed: {type(e).__name__}: {e}")
