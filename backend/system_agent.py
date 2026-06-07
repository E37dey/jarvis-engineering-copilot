"""
SystemAgent — desktop control + on-demand screen analysis (clean-room, not copied
from any external project). Powerful actions (launch_app, run_command, open_path)
are gated behind the existing tool-confirmation flow in the JARVIS UI.

- launch_app(name): open an application / file / URL by name or path.
- run_command(command): run a shell command, return its output (confirm first).
- open_path(path): reveal a file or folder in the OS file manager.
- analyze_screen(question): screenshot the primary monitor and have Claude read it.
"""
import os
import sys
import asyncio
import subprocess
import base64
import io

import mss
import mss.tools
from PIL import Image
import anthropic
from dotenv import load_dotenv
import security

load_dotenv()

_IS_WIN = sys.platform == "win32"


class SystemAgent:
    def __init__(self):
        self.client = anthropic.AsyncAnthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
        self.vision_model = os.getenv("CLAUDE_VISION_MODEL", "claude-opus-4-8")
        # Fast model for quick lookups (camera "what is this?", screen) — low latency.
        self.fast_vision_model = os.getenv("CLAUDE_FAST_VISION_MODEL", "claude-haiku-4-5")

    # ---- Desktop control -------------------------------------------------
    async def launch_app(self, name: str) -> str:
        name = (name or "").strip().strip('"')
        if not name:
            return "No application specified."
        # Never let launch_app become a shell: reject metacharacters outright.
        if any(ch in name for ch in ('&', '|', ';', '`', '\n', '\r', '>', '<', '%', '$')):
            return "Refused: application name contains shell metacharacters."
        # If it looks like a filesystem path, apply the same guard as open_path.
        if (os.sep in name) or ("/" in name) or (len(name) > 1 and name[1] == ":"):
            name = os.path.expandvars(os.path.expanduser(name))
            ok, reason = security.check_path(name)
            if not ok:
                return reason
        try:
            if _IS_WIN:
                # ShellExecute (no shell process): resolves registered apps, files,
                # and URLs without command-string injection. Fall back to PATH lookup.
                try:
                    os.startfile(name)  # noqa: P204 (Windows-only)
                except (FileNotFoundError, OSError):
                    import shutil
                    exe = shutil.which(name)
                    if not exe:
                        return f"Could not find an application named '{name}'."
                    subprocess.Popen([exe])
            elif sys.platform == "darwin":
                subprocess.Popen(["open", "-a", name])
            else:
                subprocess.Popen([name])
            return f"Launched '{name}', Sir."
        except Exception as e:
            return f"Failed to launch '{name}': {e}"

    async def open_path(self, path: str) -> str:
        path = os.path.expandvars(os.path.expanduser((path or "").strip()))
        ok, reason = security.check_path(path)
        if not ok:
            return reason
        if not os.path.exists(path):
            return f"Path not found: {path}"
        try:
            if _IS_WIN:
                os.startfile(path)  # noqa: P204 (Windows-only)
            elif sys.platform == "darwin":
                subprocess.Popen(["open", path])
            else:
                subprocess.Popen(["xdg-open", path])
            return f"Opened {path}."
        except Exception as e:
            return f"Failed to open {path}: {e}"

    async def run_command(self, command: str) -> str:
        command = (command or "").strip()
        if not command:
            return "No command provided."
        ok, reason = security.check_command(command)
        if not ok:
            return reason
        try:
            proc = await asyncio.to_thread(
                subprocess.run, command, shell=True, capture_output=True, text=True, timeout=30
            )
            out = (proc.stdout or "").strip()
            err = (proc.stderr or "").strip()
            result = out if out else "(no output)"
            if err:
                result += f"\n[stderr] {err}"
            if proc.returncode != 0:
                result = f"[exit {proc.returncode}] " + result
            return security.redact(result[:2000])  # scrub any leaked secrets
        except subprocess.TimeoutExpired:
            return "Command timed out after 30s."
        except Exception as e:
            return f"Command failed: {e}"

    # ---- Screen analysis -------------------------------------------------
    def capture_screen(self) -> bytes:
        """Grab the primary monitor as JPEG bytes (downscaled for the model)."""
        with mss.mss() as sct:
            mon = sct.monitors[1] if len(sct.monitors) > 1 else sct.monitors[0]
            shot = sct.grab(mon)
            img = Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")
        # downscale long edge to ~1600px to keep tokens reasonable
        w, h = img.size
        scale = min(1.0, 1600.0 / max(w, h))
        if scale < 1.0:
            img = img.resize((int(w * scale), int(h * scale)))
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=80)
        return buf.getvalue()

    async def spawn_subagent(self, task: str) -> str:
        """Delegate a self-contained task to an isolated Claude sub-agent and return its result."""
        task = (task or "").strip()
        if not task:
            return "No task given for the sub-agent."
        try:
            resp = await self.client.messages.create(
                model=self.vision_model, max_tokens=1500,
                system=("You are a focused sub-agent working for JARVIS. Complete the delegated task "
                        "thoroughly and concisely, then return only the result/answer."),
                messages=[{"role": "user", "content": task}],
            )
            return security.redact("".join(b.text for b in resp.content if b.type == "text").strip())
        except Exception as e:
            return f"Sub-agent failed: {e}"

    async def analyze_document(self, data_bytes: bytes, mime: str = "", question: str = "") -> str:
        """Analyse an uploaded document (PDF/image/text) with Claude. Returns a
        concise engineering-relevant summary JARVIS can speak and reason over."""
        mime = (mime or "").lower()
        b64 = base64.standard_b64encode(data_bytes).decode("utf-8")
        q = question.strip() or ("Summarise this document for an engineer. If it is a datasheet, "
                                 "extract key specs (dimensions, mounting hole pattern, shaft, voltage, "
                                 "tolerances) that would matter for designing a part around it.")
        if "pdf" in mime:
            content = [{"type": "document", "source": {"type": "base64", "media_type": "application/pdf", "data": b64}},
                       {"type": "text", "text": q}]
        elif mime.startswith("image"):
            mt = mime if mime in ("image/jpeg", "image/png", "image/gif", "image/webp") else "image/png"
            content = [{"type": "image", "source": {"type": "base64", "media_type": mt, "data": b64}},
                       {"type": "text", "text": q}]
        else:
            try:
                text = data_bytes.decode("utf-8", errors="ignore")[:50000]
            except Exception:
                return "Unsupported document type, Sir."
            content = [{"type": "text", "text": q + "\n\n--- DOCUMENT ---\n" + text}]
        try:
            resp = await self.client.messages.create(
                model=self.vision_model, max_tokens=1500,
                system="You are JARVIS, an engineering assistant. Be concise and extract what matters for CAD/printing. Address the user as 'Sir'.",
                messages=[{"role": "user", "content": content}],
            )
            return "".join(b.text for b in resp.content if b.type == "text").strip()
        except Exception as e:
            return f"Document analysis failed: {e}"

    async def identify(self, image_bytes: bytes, question: str = "") -> str:
        """Identify what's in a webcam frame (live camera vision)."""
        try:
            b64 = base64.standard_b64encode(image_bytes).decode("utf-8")
            q = question.strip() or ("Identify the main object held up to the camera. Be specific "
                                     "and concise. If it's a mechanical part, fastener, tool, or "
                                     "material, name it and note key details (size, type, condition).")
            resp = await self.client.messages.create(
                model=self.fast_vision_model, max_tokens=400,
                system=("You are JARVIS. The user is showing you something through their webcam. "
                        "Identify it specifically and concisely (1-2 sentences); address them as 'Sir'."),
                messages=[{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                    {"type": "text", "text": q}]}],
            )
            return "".join(b.text for b in resp.content if b.type == "text").strip()
        except Exception as e:
            return f"Camera identification failed: {e}"

    async def analyze_screen(self, question: str = "") -> str:
        try:
            img_bytes = await asyncio.to_thread(self.capture_screen)
            b64 = base64.standard_b64encode(img_bytes).decode("utf-8")
            q = question.strip() or "Describe what is on my screen and anything notable."
            resp = await self.client.messages.create(
                model=self.fast_vision_model,
                max_tokens=800,
                system=("You are JARVIS. The user shares a screenshot of their screen. "
                        "Answer concisely and helpfully as JARVIS would (address them as 'Sir'). "
                        "If you see an error, IDE, CAD app, or video editor, give specific, useful guidance."),
                messages=[{"role": "user", "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": b64}},
                    {"type": "text", "text": q},
                ]}],
            )
            return "".join(b.text for b in resp.content if b.type == "text").strip()
        except Exception as e:
            return f"Screen analysis failed: {e}"
