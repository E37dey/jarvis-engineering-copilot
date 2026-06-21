"""
whisper_stt.py — local speech-to-text via faster-whisper.

Replaces Gemini's audio-input understanding with a FREE, offline transcriber so
the voice loop no longer depends on the Gemini Live API (and its quota). The
model is loaded once on first use; PTT audio clips are short so CPU int8 is
near real-time. Handles English + Hebrew (auto language detection).
"""
import os
import numpy as np

_MODEL = None


def _get_model():
    global _MODEL
    if _MODEL is None:
        from faster_whisper import WhisperModel
        size = os.getenv("WHISPER_MODEL", "base")       # tiny/base/small/medium
        device = os.getenv("WHISPER_DEVICE", "cpu")     # cpu | cuda
        compute = os.getenv("WHISPER_COMPUTE", "int8")  # int8 (cpu) | float16 (cuda)
        print(f"[STT] Loading faster-whisper '{size}' on {device}/{compute} (first run downloads the model)…")
        _MODEL = WhisperModel(size, device=device, compute_type=compute)
        print("[STT] Whisper ready.")
    return _MODEL


def _run(audio, language=None):
    model = _get_model()
    lang = language or os.getenv("WHISPER_LANG") or None   # None = auto-detect; set e.g. "en"
    segments, info = model.transcribe(
        audio,
        beam_size=5,                       # 5 > 1: noticeably better accuracy on short clips
        language=lang,
        vad_filter=False,                  # PTT already gates speech — don't let VAD trim it
        condition_on_previous_text=False)  # short commands: avoid carry-over hallucination
    text = " ".join(s.text for s in segments).strip()
    detected = getattr(info, "language", None)
    print(f"[STT] heard: '{text}'  (lang={detected})", flush=True)
    return text, detected


def transcribe_file(path, language=None):
    """Transcribe an audio file (wav/mp3/etc.). Returns (text, detected_language)."""
    return _run(path, language=language)


def transcribe_pcm(pcm_bytes, sample_rate=16000, language=None):
    """Transcribe raw 16-bit mono PCM. Whisper wants 16 kHz float32; if the input
    is a different rate, pass sample_rate and we linearly resample. Returns
    (text, detected_language)."""
    audio = np.frombuffer(pcm_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    if sample_rate != 16000 and len(audio) > 1:
        # cheap linear resample to 16 kHz
        n_out = int(round(len(audio) * 16000 / sample_rate))
        if n_out > 1:
            audio = np.interp(np.linspace(0, len(audio) - 1, n_out),
                              np.arange(len(audio)), audio).astype(np.float32)
    return _run(audio, language=language)


def warm_up():
    """Load the model ahead of time (call at startup so the first utterance is fast)."""
    try:
        _get_model()
        return True
    except Exception as e:
        print(f"[STT] warm-up failed: {e}")
        return False
