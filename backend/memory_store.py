"""
MemoryStore — JARVIS's long-term, cross-session memory.

A single JSON file at the project root (NOT cleared on startup, unlike the temp
project). Holds the user's preferences, free-form remembered facts, and a log of
designed parts. On each connection its summary() is injected into JARVIS's
context so he "remembers"; the `remember` voice tool and the CAD agent write to it.
"""
import json
import time
from pathlib import Path


class MemoryStore:
    def __init__(self, root):
        self.path = Path(root) / "jarvis_memory.json"
        self.data = {"preferences": {}, "facts": [], "parts": []}
        self._load()

    def _load(self):
        if self.path.exists():
            try:
                self.data = json.loads(self.path.read_text(encoding="utf-8"))
            except Exception as e:
                print(f"[Memory] load error: {e}", flush=True)
        self.data.setdefault("preferences", {})
        self.data.setdefault("facts", [])
        self.data.setdefault("parts", [])
        self.data.setdefault("skills", {})   # name -> {description, procedure, uses}
        self.data.setdefault("jobs", [])     # scheduled tasks [{task, due_ts}]

    def _save(self):
        try:
            self.path.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as e:
            print(f"[Memory] save error: {e}", flush=True)

    def set_preference(self, key, value):
        self.data["preferences"][str(key).strip().lower()] = str(value).strip()
        self._save()

    def add_fact(self, text):
        text = (text or "").strip()
        if text and text not in self.data["facts"]:
            self.data["facts"].append(text)
            self.data["facts"] = self.data["facts"][-50:]  # cap
            self._save()
            return True
        return False

    def log_part(self, name):
        name = (name or "").strip()
        if not name:
            return
        self.data["parts"].append({"name": name[:120], "ts": time.time()})
        self.data["parts"] = self.data["parts"][-50:]  # cap
        self._save()

    # --- Self-improving skills (learned reusable procedures) ---
    def save_skill(self, name, description, procedure):
        name = (name or "").strip()
        if not name:
            return False
        existing = self.data["skills"].get(name, {})
        self.data["skills"][name] = {
            "description": (description or "").strip(),
            "procedure": (procedure or "").strip(),
            "uses": existing.get("uses", 0) + 1,
        }
        self._save()
        return True

    # --- Scheduled jobs (cron) ---
    def add_job(self, task, due_ts):
        self.data["jobs"].append({"task": (task or "").strip(), "due_ts": float(due_ts)})
        self._save()

    def pop_due_jobs(self, now_ts):
        due = [j for j in self.data["jobs"] if j.get("due_ts", 0) <= now_ts]
        if due:
            self.data["jobs"] = [j for j in self.data["jobs"] if j.get("due_ts", 0) > now_ts]
            self._save()
        return due

    def get_jobs(self):
        return list(self.data.get("jobs", []))

    def _all_text(self):
        return " ".join(self.data.get("facts", []) +
                        [f"{k} {v}" for k, v in self.data.get("preferences", {}).items()]).lower()

    def get_material(self, default="petg"):
        """Best-guess filament material from remembered facts/preferences."""
        text = self._all_text()
        for m in ("petg", "pla", "abs", "asa", "tpu", "nylon"):
            if m in text:
                return m
        return default

    def get_bed(self, default=(220.0, 220.0)):
        """Best-guess printer bed size (mm) from remembered facts/preferences."""
        import re
        m = re.search(r'(\d{2,3})\s*(?:x|by|×|\*)\s*(\d{2,3})', self._all_text())
        if m:
            return (float(m.group(1)), float(m.group(2)))
        return default

    def summary(self):
        """Concise text block for injection into JARVIS's startup context."""
        lines = []
        prefs = self.data.get("preferences", {})
        if prefs:
            lines.append("Known preferences: " + "; ".join(f"{k} = {v}" for k, v in prefs.items()))
        facts = self.data.get("facts", [])
        if facts:
            lines.append("Remembered facts:")
            lines += [f"  - {f}" for f in facts[-15:]]
        parts = self.data.get("parts", [])
        if parts:
            names = [p.get("name", "?") for p in parts[-8:]]
            lines.append("Recently designed parts: " + ", ".join(names))
        skills = self.data.get("skills", {})
        if skills:
            lines.append("Learned skills (reuse when relevant):")
            for n, s in list(skills.items())[-10:]:
                lines.append(f"  - {n}: {s.get('description', '')}")
        return "\n".join(lines) if lines else ""
