"""Check GitHub releases for newer Forkcast versions. Never auto-upgrades silently."""
from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Any, Dict, Optional

from . import __version__

REPO = "Gruver87/dup-forkcast"
USER_AGENT = f"dup-forkcast-update/{__version__}"


def _get(url: str, timeout: float = 20.0) -> Dict[str, Any]:
    req = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/vnd.github+json"},
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def parse_version(tag: str) -> tuple:
    t = tag.strip()
    if t.startswith("v"):
        t = t[1:]
    parts = []
    for p in t.split("."):
        try:
            parts.append(int(p))
        except ValueError:
            parts.append(0)
    while len(parts) < 3:
        parts.append(0)
    return tuple(parts[:3])


def latest_release() -> Dict[str, Any]:
    data = _get(f"https://api.github.com/repos/{REPO}/releases/latest")
    tag = data.get("tag_name") or ""
    assets = [
        {
            "name": a.get("name"),
            "url": a.get("browser_download_url"),
            "size": a.get("size"),
        }
        for a in (data.get("assets") or [])
    ]
    return {
        "tag": tag,
        "name": data.get("name"),
        "html_url": data.get("html_url"),
        "published_at": data.get("published_at"),
        "assets": assets,
        "wheels": [a for a in assets if (a.get("name") or "").endswith(".whl")],
    }


def check_update(current: Optional[str] = None) -> Dict[str, Any]:
    cur = current or __version__
    try:
        latest = latest_release()
    except urllib.error.URLError as exc:
        return {
            "ok": False,
            "current": cur,
            "error": str(exc.reason if hasattr(exc, "reason") else exc),
            "note": "Could not reach GitHub — offline or rate-limited.",
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "current": cur, "error": str(exc)}

    tag = latest.get("tag") or ""
    newer = parse_version(tag) > parse_version(cur)
    return {
        "ok": True,
        "current": cur,
        "latest_tag": tag,
        "newer": newer,
        "html_url": latest.get("html_url"),
        "published_at": latest.get("published_at"),
        "wheels": latest.get("wheels") or [],
        "install_windows": (
            "irm https://raw.githubusercontent.com/Gruver87/dup-forkcast/main/scripts/install.ps1 | iex"
        ),
        "install_linux": (
            "curl -fsSL https://raw.githubusercontent.com/Gruver87/dup-forkcast/main/scripts/install.sh | bash"
        ),
        "note": "Update check only — does not install. Scores ≠ audit PASS.",
    }
