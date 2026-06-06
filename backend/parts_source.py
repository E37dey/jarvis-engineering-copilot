"""
parts_source.py — off-the-shelf component sourcing via the open step.parts
catalog (12,000+ real STEP models: bearings, fasteners, motors, MCUs, rails).

text-to-cad inspired: rather than guess a standard part's dimensions, JARVIS
looks up the real component and can drop its manufacturer STEP straight into
the project to design around it.

Public REST API (no key):  https://api.step.parts/v1/parts?q=<query>
Each hit carries a direct stepUrl / glbUrl / pngUrl plus attributes.

All network + disk work is synchronous here; callers run it via
asyncio.to_thread so the audio loop never blocks. Downloads are constrained to
the caller-supplied project directory (never arbitrary paths).
"""
import os
import json
import urllib.parse
import urllib.request

API = "https://api.step.parts/v1/parts"
_UA = {"User-Agent": "JARVIS-EngineeringCopilot/1.0"}
_TIMEOUT = 20
# Only fetch STEP bytes from these hosts (the catalog's known storage).
_ALLOWED_HOSTS = ("media.githubusercontent.com", "raw.githubusercontent.com",
                  "github.com", "api.step.parts", "public.blob.vercel-storage.com")


def search(query, limit=5):
    """Search the catalog. Returns a list of compact dicts (may be empty).
    Never raises — on failure returns [] and the reason is in the 'error' key
    of a single-element list so the caller can surface it."""
    q = (query or "").strip()
    if not q:
        return []
    url = f"{API}?{urllib.parse.urlencode({'q': q, 'limit': max(1, min(int(limit), 12))})}"
    try:
        req = urllib.request.Request(url, headers=_UA)
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
            data = json.load(r)
    except Exception as e:
        return [{"error": f"step.parts lookup failed: {type(e).__name__}: {e}"}]
    out = []
    for it in data.get("items", []):
        out.append({
            "id": it.get("id"),
            "name": it.get("name"),
            "description": it.get("description", ""),
            "category": it.get("category", ""),
            "family": it.get("family", ""),
            "standard": it.get("standard", ""),
            "attributes": it.get("attributes", {}),
            "step_url": it.get("stepUrl"),
            "glb_url": it.get("glbUrl"),
            "png_url": it.get("pngUrl"),
            "page_url": it.get("pageUrl"),
        })
    return out


def _host_ok(url):
    try:
        host = urllib.parse.urlparse(url).hostname or ""
    except Exception:
        return False
    return any(host == h or host.endswith("." + h) for h in _ALLOWED_HOSTS)


def download_step(item, dest_dir):
    """Download a hit's STEP file into dest_dir. `item` is a dict from search()
    (or one with a 'step_url'/'id'). Returns the saved path, or None on failure.
    The write is constrained to dest_dir; the source host is allow-listed."""
    if not isinstance(item, dict):
        return None
    url = item.get("step_url")
    pid = (item.get("id") or "part").replace("/", "_").replace("\\", "_")
    if not url or not _host_ok(url):
        print(f"[parts] refusing download (bad/blocked url): {url}", flush=True)
        return None
    try:
        os.makedirs(dest_dir, exist_ok=True)
        dest = os.path.join(dest_dir, f"{pid}.step")
        req = urllib.request.Request(url, headers=_UA)
        with urllib.request.urlopen(req, timeout=_TIMEOUT) as r:
            raw = r.read(20 * 1024 * 1024)  # 20 MB cap
        # Basic sanity: STEP files start with "ISO-10303" in their header.
        if b"ISO-10303" not in raw[:512]:
            print(f"[parts] downloaded data isn't a STEP file: {pid}", flush=True)
            return None
        with open(dest, "wb") as f:
            f.write(raw)
        print(f"[parts] saved {pid}.step ({len(raw)} bytes) -> {dest}", flush=True)
        return dest
    except Exception as e:
        print(f"[parts] download failed for {pid}: {type(e).__name__}: {e}", flush=True)
        return None


def format_results(results):
    """One-line-per-hit human summary for JARVIS to speak/show."""
    if not results:
        return "No matching off-the-shelf parts found."
    if len(results) == 1 and results[0].get("error"):
        return results[0]["error"]
    lines = []
    for r in results:
        attrs = r.get("attributes") or {}
        key_attrs = ", ".join(f"{k}={v}" for k, v in list(attrs.items())[:4])
        std = f" [{r['standard']}]" if r.get("standard") else ""
        lines.append(f"- {r.get('name', r.get('id'))}{std}: {r.get('description', '')}"
                     + (f" ({key_attrs})" if key_attrs else ""))
    return "\n".join(lines)
