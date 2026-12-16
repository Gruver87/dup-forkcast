"""Optional Rust accelerator. Pure-Python morph remains the fallback."""
from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence, Tuple

_NATIVE = None
_ERR: Optional[str] = None


def probe() -> Dict[str, Any]:
    global _NATIVE, _ERR
    if _NATIVE is not None:
        return {"ok": True, "engine": "rust", "version": getattr(_NATIVE, "__version__", "?")}
    if _ERR is not None and _NATIVE is None:
        # already failed once
        pass
    try:
        import forkcast_native as native  # type: ignore
        _NATIVE = native
        _ERR = None
        return {"ok": True, "engine": "rust", "version": getattr(native, "__version__", "?")}
    except Exception as exc:  # noqa: BLE001 — optional accel
        _NATIVE = None
        _ERR = str(exc)
        return {"ok": False, "engine": "python", "error": _ERR}


def available() -> bool:
    return bool(probe().get("ok"))


def scan_tree(root: str, ignore: Optional[Sequence[str]] = None,
              max_bytes: int = 1_500_000, with_texts: bool = True) -> Optional[Dict[str, Any]]:
    info = probe()
    if not info.get("ok") or _NATIVE is None:
        return None
    return _NATIVE.scan_tree(
        root,
        list(ignore) if ignore else None,
        max_bytes,
        with_texts,
    )


def match_glob(path: str, pattern: str) -> Optional[bool]:
    if not available() or _NATIVE is None:
        return None
    return bool(_NATIVE.match_glob(path, pattern))


def paths_matching(paths: Sequence[str], patterns: Sequence[str]) -> Optional[List[str]]:
    if not available() or _NATIVE is None:
        return None
    return list(_NATIVE.paths_matching(list(paths), list(patterns)))


def text_search(files: Dict[str, str], scope: Sequence[str], pattern: str,
                limit: int = 50) -> Optional[List[Tuple[str, int]]]:
    if not available() or _NATIVE is None:
        return None
    hits = _NATIVE.text_search(dict(files), list(scope), pattern, limit)
    return [(str(p), int(n)) for p, n in hits]
