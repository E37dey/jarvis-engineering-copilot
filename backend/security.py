"""
security.py — JARVIS guardrails for desktop control & data protection.

Layers:
  1. Command blocklist  — destructive shell commands are refused outright.
  2. Path protection    — secrets (.env, keys) and OS-critical dirs are off-limits.
  3. Secret redaction   — API keys / secrets are scrubbed from any command output.
  4. Action audit log   — every sensitive action is recorded for review.

The UI confirmation gate (always-ask) sits ON TOP of this: even an allowed
command still requires the user's explicit OK before it runs.
"""
import re
import time

# --- 1. Destructive command patterns (refused before they ever run) ---
_BLOCKED_PATTERNS = [
    r"\brm\s+-rf\b", r"\brm\s+-fr\b", r"\brmdir\s+/s\b",
    r"\bdel\s+/[sfq]", r"\bformat\b", r"\bmkfs\b", r"\bdiskpart\b",
    r"\bshutdown\b", r"\breboot\b", r"\bhalt\b",
    r"\breg\s+delete\b", r"\breg\s+add\b",
    r":\(\)\s*\{.*\};:",                      # fork bomb
    r"\bdd\s+if=", r">\s*/dev/sd", r"\bchmod\s+-R\s+777\s+/",
    r"\bschtasks\b", r"\bnet\s+user\b.*\/add",
    r"\b(curl|wget|iwr|invoke-webrequest).+\|\s*(sh|bash|iex|powershell)\b",  # pipe-to-shell
    r"\bremove-item\b.+-recurse.+-force",
]
_BLOCKED_RE = [re.compile(p, re.IGNORECASE) for p in _BLOCKED_PATTERNS]

# --- 2. Protected paths / secret files ---
_PROTECTED_SUBSTR = [".env", ".cadassist_config", "id_rsa", ".ssh", "credentials",
                     "secrets", ".aws", ".gnupg", "ntuser.dat", "\\windows\\system32"]
_SECRET_NAME_RE = re.compile(r"(api[_-]?key|secret|token|password|passwd)", re.IGNORECASE)

# --- 3. Secret value patterns to redact from output ---
_SECRET_VALUE_RE = re.compile(
    r"(sk-ant-[A-Za-z0-9_\-]{8,}|sk_[A-Za-z0-9]{16,}|AIza[A-Za-z0-9_\-]{20,}|AQ\.[A-Za-z0-9_\-]{20,}|gh[pousr]_[A-Za-z0-9]{20,})"
)

_audit_log = []  # list of {ts, kind, detail, allowed}


def record(kind, detail, allowed):
    _audit_log.append({"ts": time.time(), "kind": kind,
                       "detail": (detail or "")[:200], "allowed": bool(allowed)})
    del _audit_log[:-200]  # cap


def get_audit_log():
    return list(_audit_log)


def check_command(cmd: str):
    """Return (ok, reason). ok=False => refuse the command outright."""
    c = (cmd or "").strip()
    if not c:
        return False, "Empty command."
    for rx in _BLOCKED_RE:
        if rx.search(c):
            record("command_blocked", c, False)
            return False, "That command is blocked for safety, Sir (potentially destructive)."
    # reading secret files
    low = c.lower()
    if any(s in low for s in (".env", "id_rsa", ".cadassist_config")) and \
       re.search(r"\b(cat|type|more|get-content|less|head|tail|copy|cp)\b", low):
        record("secret_read_blocked", c, False)
        return False, "I won't read secret/credential files, Sir."
    record("command_allowed", c, True)
    return True, ""


def check_path(path: str):
    """Return (ok, reason). Blocks secrets and OS-critical locations."""
    p = (path or "").strip().lower().replace("/", "\\")
    if not p:
        return False, "No path given."
    if any(s in p for s in _PROTECTED_SUBSTR):
        record("path_blocked", path, False)
        return False, "That path is protected (secrets / system), Sir — access denied."
    record("path_allowed", path, True)
    return True, ""


def redact(text: str) -> str:
    """Scrub any secret-looking values from text before it leaves the system."""
    if not text:
        return text
    return _SECRET_VALUE_RE.sub("[REDACTED]", text)
