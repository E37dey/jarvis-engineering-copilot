"""
voice_loop.py — JARVIS's Gemini-free voice loop.

Half-duplex push-to-talk on the local machine's mic + speakers:

    [hold PTT] mic (16 kHz pyaudio)
        -> whisper_stt.transcribe_pcm        (local, free, offline)
        -> ClaudeVoiceAgent.respond          (claude-opus-4-8 + engineering tools)
        -> JarvisVoice.synthesize            (ElevenLabs, pcm_24000)
        -> speakers (24 kHz pyaudio)

No Gemini, no quota. Mic 16 kHz feeds Whisper natively; ElevenLabs' 24 kHz PCM
feeds the output stream natively — no resampling in the path.

Run standalone:  python voice_loop.py   (ENTER to talk, ENTER to stop)
Later, server.py drives the same class via ptt_start()/ptt_stop().
"""
import os
import re
import time
import asyncio

import pyaudio

import whisper_stt
from claude_voice import ClaudeVoiceAgent
from voice_agent import JarvisVoice

FORMAT = pyaudio.paInt16
CHANNELS = 1
SEND_RATE = 16000      # mic — Whisper's native rate
RECEIVE_RATE = 24000   # speakers — ElevenLabs pcm_24000
CHUNK = 1024
MIN_UTTERANCE_S = 0.3  # ignore sub-300ms blips (accidental taps)
MAX_UTTERANCE_S = 30.0 # safety cap on a single press

pya = pyaudio.PyAudio()


# ─────────────────────────────────────────────────────────────────────────────
#  TTS FLUSH POLICY — this is YOURS to tune.
#
#  Claude streams its reply token-by-token. This function decides WHEN to hand a
#  span of text to ElevenLabs. The tradeoff:
#     • flush eagerly  -> JARVIS starts speaking sooner, but choppier prosody
#                         and more (smaller) TTS calls
#     • flush at sentence boundaries -> natural speech, slightly later first audio
#
#  Contract: called once per streamed delta. Return (chunks_to_speak, remaining
#  buffer). Chunks are synthesized in order, overlapping with generation.
#
#  The default below flushes whole sentences (good prosody). Tune it: e.g. flush
#  the FIRST clause fast for a snappy start, then sentence-buffer the rest; or
#  flush on commas once the buffer is long enough.
# ─────────────────────────────────────────────────────────────────────────────
# Lazy `.*?` + a lookahead so a real sentence end is punctuation FOLLOWED by
# whitespace/end. This crosses decimals ('3.3 mm' — no space after the dot) yet,
# unlike a negated class, never lets a decimal block later sentence boundaries.
_SENTENCE_END = re.compile(r'.*?[.!?]+(?:["\')\]]+)?(?=\s|$)', re.DOTALL)

def flush_chunks(buffer, delta):
    """Pull every complete sentence off the front of the accumulated text and
    return (chunks_to_speak, remaining_buffer)."""
    buffer += delta
    chunks = []
    while True:
        m = _SENTENCE_END.match(buffer)
        if not m:
            break
        chunks.append(m.group(0).strip())
        buffer = buffer[m.end():].lstrip()
    return chunks, buffer


class JarvisVoiceLoop:
    """Owns the mic, the speakers, Whisper, the Claude brain, and ElevenLabs.

    Callbacks (all optional, fired on the event loop):
      on_transcription({"sender","text"})  -> live captions (You / JARVIS)
      on_cad_data(full_cad_dict)           -> the 3D viewer
      on_status(text)                      -> short status line
      on_audio_data(pcm_bytes)             -> outgoing audio (waveform viz)
    """

    def __init__(self, input_device_index=None, output_device_index=None,
                 on_transcription=None, on_cad_data=None, on_status=None,
                 on_audio_data=None, on_cad_status=None, on_cad_thought=None,
                 cad_output_dir=None):
        self.input_device_index = input_device_index
        self.output_device_index = output_device_index
        self.on_transcription = on_transcription
        self.on_cad_data = on_cad_data
        self.on_status = on_status
        self.on_audio_data = on_audio_data

        # Brain + voice. Claude streams text into our TTS chunker via on_text.
        # CadAgent's on_thought/on_status stream the live generation process to the
        # frontend (cad_thought / cad_status), restoring the "watch it build" view.
        from cad_agent import CadAgent
        self._last_uploaded_image = None   # set by server's analyze_document handler
        # Long-term memory continuum — the SAME jarvis_memory.json the Gemini loop
        # used, so JARVIS remembers preferences/facts/parts/skills across sessions
        # and learns over time.
        self.memory = None
        try:
            from memory_store import MemoryStore
            self.memory = MemoryStore(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        except Exception as e:
            print(f"[VOICE_LOOP] no MemoryStore ({e})")
        self.cad_agent = CadAgent(on_thought=on_cad_thought, on_status=on_cad_status)
        self.agent = ClaudeVoiceAgent(
            cad_agent=self.cad_agent,
            on_text=self._on_reply_delta,
            on_status=on_status,
            on_cad_data=on_cad_data,
            image_provider=lambda: self._last_uploaded_image,
            memory=self.memory,
        )
        self.voice = JarvisVoice()

        # Project workspace — the SAME manager AudioLoop uses, so server.py's
        # generate_cad / iterate_cad / chat-log handlers (which reach for
        # audio_loop.project_manager and audio_loop.cad_agent) work against this
        # loop with no changes.
        self.project_manager = None
        if cad_output_dir is None:
            try:
                from project_manager import ProjectManager
                root = os.path.dirname(os.path.abspath(__file__))
                self.project_manager = ProjectManager(os.path.dirname(root))
                cad_output_dir = str(self.project_manager.get_current_project_path() / "cad")
            except Exception as e:
                print(f"[VOICE_LOOP] no ProjectManager ({e}); using local CAD dir")
        self.agent.cad_output_dir = cad_output_dir or os.path.join(
            os.path.dirname(__file__), "voice_cad_out")
        os.makedirs(self.agent.cad_output_dir, exist_ok=True)

        # Shims so handlers written for AudioLoop no-op cleanly here instead of
        # crashing (printers/system-agent aren't part of the voice tool set).
        self.printer_agent = None
        self.system_agent = None

        # Audio plumbing
        self.playback_q = asyncio.Queue()   # PCM bytes -> speakers
        self._speak_q = asyncio.Queue()     # text chunks -> ElevenLabs
        self._mic_frames = []
        self._recording = False
        # True from the moment a reply starts synthesising until playback fully drains.
        # The mic gate trusts THIS, not queue-emptiness — a multi-second blocking
        # stream.write() leaves both queues empty mid-speech, which let JARVIS hear and
        # answer himself (feedback loop).
        self._speaking = False
        # Wall-clock time when the queued audio finishes leaving the speaker. pyaudio's
        # blocking write returns before the OS buffer drains, so the flag alone misses
        # the tail — mute the mic until this deadline too. Computed from the exact PCM
        # length, so it can't under-count the real playback duration.
        self._speaking_until = 0.0
        # Open-mic mode (default ON): listen continuously with energy-VAD instead of
        # push-to-talk, gated so JARVIS never hears its own TTS. Set JARVIS_OPEN_MIC=0
        # to fall back to push-to-talk.
        # Default OFF = push-to-talk: JARVIS is muted and only listens while you hold the
        # mic button (no open-mic feedback loop on speakers). Set JARVIS_OPEN_MIC=1 for
        # hands-free open mic (use headphones).
        self._open_mic = os.getenv("JARVIS_OPEN_MIC", "0").lower() not in ("0", "false", "no")
        # None => auto-calibrate from the ambient noise floor at mic start (mic input
        # levels vary hugely between devices). Set JARVIS_VAD_THRESHOLD to force a value.
        _thr = os.getenv("JARVIS_VAD_THRESHOLD")
        self._vad_threshold = int(_thr) if _thr else None
        # Barge-in (cutting JARVIS off mid-sentence) only works cleanly on HEADPHONES;
        # on speakers the mic hears his own voice and he interrupts/answers himself, so
        # it is OFF by default. Enable with JARVIS_BARGE_IN=1 when wearing headphones.
        self._barge_in = os.getenv("JARVIS_BARGE_IN", "0").lower() in ("1", "true", "yes")
        self._barge_factor = float(os.getenv("JARVIS_BARGE_FACTOR", "3.0"))
        self._tts_buffer = ""
        self._running = False
        self._pending_doc = None  # uploaded-doc context, injected into the next turn
        self._tasks = set()       # retain turn tasks so their exceptions aren't lost

    def _track(self, coro):
        """Run a coroutine as a retained task — keeps a strong ref (so it can't be
        GC'd mid-flight) and lets its exception surface instead of vanishing."""
        t = asyncio.create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)
        return t

    def _interrupt(self):
        """User barged in while JARVIS was speaking — cancel the in-flight reply and
        cut the audio at once so he stops and listens."""
        for t in list(self._tasks):
            if not t.done():
                t.cancel()
        self._drain(self.playback_q)
        self._drain(self._speak_q)
        self._tts_buffer = ""
        self._speaking = False
        self._status("Listening…")

    def update_permissions(self, perms):
        """No-op: the voice tool set (CAD + engineering analysis) has no
        destructive system tools, so there is nothing to gate here."""
        pass

    # ── PTT control (called from the console harness or socket handlers) ──
    def ptt_start(self):
        """User pressed talk: barge in (stop current speech) and start buffering."""
        self._drain(self.playback_q)
        self._drain(self._speak_q)
        self._mic_frames = []
        self._recording = True
        self._status("Listening…")

    def ptt_stop(self):
        """User released: stop buffering and process the utterance."""
        self._recording = False
        pcm = b"".join(self._mic_frames)
        self._mic_frames = []
        if len(pcm) < int(MIN_UTTERANCE_S * SEND_RATE) * 2:
            self._status("(too short)")
            return
        self._track(self._handle_turn(pcm))

    def submit_text(self, text):
        """Typed input: run the same brain + TTS pipeline, skipping STT."""
        if text and text.strip():
            self._track(self._process_text(text.strip()))

    async def ingest_document(self, summary, name=""):
        """An uploaded document / drawing landed. Stash its analysis for the next
        turn (injected safely inside the turn, not mid-flight) and SPEAK a short
        confirmation so the user knows the upload was received."""
        self._pending_doc = f"[The user just uploaded: {name}]\n{summary}".strip()
        self._emit_transcription("JARVIS", "Drawing received, Sir.")
        self._speak_q.put_nowait("Received the file, Sir. Say the word and I'll build it.")

    # ── the turn pipeline ──
    async def _handle_turn(self, pcm):
        self._status("Transcribing…")
        text, lang = await asyncio.to_thread(
            whisper_stt.transcribe_pcm, pcm, SEND_RATE)
        if not text:
            self._status("(heard nothing)")
            return
        await self._process_text(text)

    async def _process_text(self, text):
        """Heard/typed user text -> Claude (streamed to TTS) -> spoken reply."""
        self._emit_transcription("You", text)
        if self._pending_doc:   # fold in a freshly-uploaded doc's context, once
            text = self._pending_doc + "\n\n" + text
            self._pending_doc = None
        self._tts_buffer = ""
        self._status("Thinking…")
        try:
            reply = await self.agent.respond(text)
        except asyncio.CancelledError:
            raise
        except Exception as e:
            print(f"[VOICE_LOOP] turn failed: {type(e).__name__}: {e}")
            self._status("")
            self._speak_q.put_nowait("My apologies, Sir — something went wrong with that request.")
            self._emit_transcription("System", f"Error: {e}")
            return

        # Speak whatever's still buffered after the stream ends.
        leftover = self._tts_buffer.strip()
        self._tts_buffer = ""
        if leftover:
            self._speak_q.put_nowait(leftover)
        self._emit_transcription("JARVIS", reply)
        self._status("")

    def _on_reply_delta(self, delta):
        """Claude streamed some reply text — flush any complete sentences to TTS."""
        chunks, self._tts_buffer = flush_chunks(self._tts_buffer, delta)
        for c in chunks:
            self._speak_q.put_nowait(c)

    # ── long-running tasks (started by run()) ──
    async def _synth_task(self):
        """Synthesize each queued sentence fully, then push it as ONE PCM blob.
        Buffering a whole sentence means each playback write is sample-aligned and
        gap-free (no odd-byte boundaries, no inter-chunk underrun -> no static)."""
        while self._running:
            chunk = await self._speak_q.get()
            if chunk is None:        # stop() sentinel — unpark and exit
                break
            self._speaking = True    # a reply is being produced — mute the mic
            try:
                audio = bytearray()
                async for pcm in self.voice.synthesize(chunk):
                    audio.extend(pcm)
                if audio:
                    await self.playback_q.put(bytes(audio))
            except Exception as e:
                print(f"[VOICE_LOOP] synth failed: {type(e).__name__}: {e}")

    async def _playback_task(self):
        stream = await asyncio.to_thread(
            pya.open, format=FORMAT, channels=CHANNELS, rate=RECEIVE_RATE,
            output=True, output_device_index=self.output_device_index)
        # ElevenLabs streams raw 16-bit PCM in network-sized chunks that can end
        # on an odd byte, splitting a sample. Writing an odd-length buffer to a
        # paInt16 stream misaligns every following sample -> white noise. Carry
        # the leftover byte to the next write so we only ever emit whole samples.
        carry = b""
        try:
            while self._running:
                item = await self.playback_q.get()
                if item is None:     # stop() sentinel — unpark and exit
                    break
                self._speaking = True
                pcm = carry + item
                if self.on_audio_data:
                    self.on_audio_data(pcm)
                cut = len(pcm) - (len(pcm) % 2)   # whole 16-bit samples only
                carry = pcm[cut:]
                if cut:
                    # Extend the mute deadline by this blob's real playback duration,
                    # chained off whichever is later (now, or the previous deadline).
                    dur = cut / 2 / RECEIVE_RATE
                    self._speaking_until = max(time.time(), self._speaking_until) + dur
                    await asyncio.to_thread(stream.write, pcm[:cut])
                # Done talking only when nothing more is queued or mid-synthesis.
                if self.playback_q.empty() and self._speak_q.empty():
                    self._speaking = False
        finally:
            await asyncio.to_thread(stream.stop_stream)
            await asyncio.to_thread(stream.close)

    async def _mic_task(self):
        import audioop
        stream = await asyncio.to_thread(
            pya.open, format=FORMAT, channels=CHANNELS, rate=SEND_RATE,
            input=True, input_device_index=self.input_device_index,
            frames_per_buffer=CHUNK)
        max_frames = int(MAX_UTTERANCE_S * SEND_RATE / CHUNK)
        end_silence = int(0.6 * SEND_RATE / CHUNK)    # ~0.6 s of silence ends an utterance
        cooldown_frames = int(0.8 * SEND_RATE / CHUNK)  # ignore mic ~0.8 s AFTER he stops
        speaking, silent, utter, barge, cooldown, peak = False, 0, [], 0, 0, 0

        # Auto-calibrate the speech threshold from the room's noise floor — a fixed
        # value either misses a quiet mic ("can't hear me") or trips on a loud one.
        if self._open_mic and self._vad_threshold is None:
            calib = []
            for _ in range(int(0.7 * SEND_RATE / CHUNK)):
                d = await asyncio.to_thread(stream.read, CHUNK, exception_on_overflow=False)
                calib.append(audioop.rms(d, 2))
            noise = sorted(calib)[len(calib) // 2] if calib else 0   # median ambient
            self._vad_threshold = max(int(noise * 2.2), 250)          # above room tone
            print(f"[mic] ambient noise ~{noise} -> auto VAD threshold = {self._vad_threshold}", flush=True)
        elif self._vad_threshold is None:
            self._vad_threshold = 500

        if self._open_mic:
            self._status("Listening…")
        try:
            while self._running:
                data = await asyncio.to_thread(
                    stream.read, CHUNK, exception_on_overflow=False)
                rms = audioop.rms(data, 2)

                if not self._open_mic:
                    # Push-to-talk fallback: only buffer while the button is held.
                    if self._recording and len(self._mic_frames) < max_frames:
                        self._mic_frames.append(data)
                    continue

                # While JARVIS is speaking, DON'T listen — on speakers he would hear his
                # own voice and answer himself. (Optional barge-in for headphone users.)
                if (self._speaking or time.time() < self._speaking_until
                        or (not self.playback_q.empty()) or (not self._speak_q.empty())):
                    cooldown = cooldown_frames        # keep ignoring the mic after he stops
                    if self._barge_in and rms >= self._vad_threshold * self._barge_factor:
                        barge += 1
                        if barge >= 3:                # ~0.2 s of real, louder speech
                            self._interrupt()
                            speaking, silent, utter, barge, cooldown = True, 0, [data], 0, 0
                    else:
                        barge = 0
                    continue

                # Cooldown — let the speaker tail / room echo die before re-opening,
                # so the last word JARVIS spoke isn't captured as if it were the user.
                if cooldown > 0:
                    cooldown -= 1
                    speaking, silent, utter, barge = False, 0, [], 0
                    continue
                barge = 0

                # Energy VAD: accumulate while there's voice, end on a silence gap.
                if rms >= self._vad_threshold:
                    speaking, silent = True, 0
                    peak = max(peak, rms)
                    utter.append(data)
                    if len(utter) >= max_frames:        # runaway safety cap
                        speaking = False
                        utter = []
                elif speaking:
                    silent += 1
                    utter.append(data)
                    if silent >= end_silence:
                        pcm = b"".join(utter)
                        dur = len(pcm) / 2 / SEND_RATE
                        print(f"[mic] captured {dur:.1f}s peak_rms={peak} thr={self._vad_threshold}", flush=True)
                        speaking, silent, utter, peak = False, 0, [], 0
                        if len(pcm) >= int(MIN_UTTERANCE_S * SEND_RATE) * 2:
                            self._track(self._handle_turn(pcm))
        finally:
            await asyncio.to_thread(stream.stop_stream)
            await asyncio.to_thread(stream.close)

    async def run(self):
        """Open the audio streams and run the loop until stop()."""
        self._running = True
        await asyncio.to_thread(whisper_stt.warm_up)  # load model off the event loop
        self._status("JARVIS online.")
        await asyncio.gather(self._mic_task(), self._playback_task(), self._synth_task())

    def stop(self):
        self._running = False
        # Wake the queue-parked tasks so their pyaudio streams actually close
        # (otherwise each start/stop cycle leaks an output stream + device handle).
        try:
            self._speak_q.put_nowait(None)
            self.playback_q.put_nowait(None)
        except Exception:
            pass

    # ── helpers ──
    @staticmethod
    def _drain(q):
        while not q.empty():
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                break

    def _status(self, text):
        if self.on_status:
            self.on_status(text)

    def _emit_transcription(self, sender, text):
        if self.on_transcription:
            self.on_transcription({"sender": sender, "text": text})


# ── standalone console harness (ENTER to talk / ENTER to stop) ──
async def _console_ptt(loop):
    print("\n  ┌─ JARVIS voice (Claude) ─────────────────────────────┐")
    print("  │  ENTER → start talking, ENTER → stop.  Ctrl+C quits. │")
    print("  └─────────────────────────────────────────────────────┘\n")
    while loop._running:
        await asyncio.to_thread(input)
        loop.ptt_start()
        await asyncio.to_thread(input)
        loop.ptt_stop()


async def _main():
    from dotenv import load_dotenv, find_dotenv
    load_dotenv(find_dotenv())

    def cap(d):   print(f"  [{d['sender']}] {d['text']}")
    def status(s):
        if s: print(f"  · {s}")
    def cad(d):   print(f"  [CAD] {d.get('file_path', d)}")

    mic = os.getenv("JARVIS_MIC_INDEX")    # optional: override default devices
    out = os.getenv("JARVIS_OUT_INDEX")
    loop = JarvisVoiceLoop(
        input_device_index=int(mic) if mic else None,
        output_device_index=int(out) if out else None,
        on_transcription=cap, on_status=status, on_cad_data=cad)
    await asyncio.gather(loop.run(), _console_ptt(loop))


if __name__ == "__main__":
    try:
        asyncio.run(_main())
    except KeyboardInterrupt:
        print("\n  JARVIS offline.")
