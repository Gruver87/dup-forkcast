"""Batch-rank many GitHub repos (or local paths) with one catalog."""
from __future__ import annotations

import os
from typing import Any, Dict, List, Optional

from .engine import run_score
from .remote import RemoteError, fetch_github


def _looks_remote(spec: str) -> bool:
    s = spec.strip()
    if "://" in s or s.startswith("git@"):
        return True
    if "/" in s and not os.path.exists(s):
        return True
    return False


def batch_rank(
    targets: List[str],
    *,
    catalog: Optional[str] = None,
    root: str = ".",
    ref: Optional[str] = None,
    refresh: bool = False,
) -> Dict[str, Any]:
    """Score each target; return summary table + per-target payloads (compact)."""
    root = os.path.abspath(root)
    if catalog and not os.path.isabs(catalog):
        cand = os.path.join(root, catalog)
        if os.path.exists(cand):
            catalog = cand
    if not catalog:
        for name in ("forks.forkcast", "catalog.forkcast", "forks"):
            path = os.path.join(root, name)
            if os.path.exists(path):
                catalog = path
                break

    rows: List[Dict[str, Any]] = []
    errors: List[Dict[str, str]] = []
    cache_base = os.path.join(root, ".forkcast", "remotes")

    for raw in targets:
        spec = raw.strip()
        if not spec or spec.startswith("#"):
            continue
        try:
            if _looks_remote(spec):
                meta = fetch_github(
                    spec, ref=ref, force=refresh, cache_base=cache_base,
                )
                result = run_score(str(meta["path"]), catalog=catalog, explain=False)
                result["remote"] = meta
                label = meta["ref"]["slug"]
            else:
                path = spec if os.path.isabs(spec) else os.path.join(root, spec)
                result = run_score(path, catalog=catalog, explain=False)
                label = path
            rows.append({
                "target": spec,
                "label": label,
                "leader": result.get("leader"),
                "spread": result.get("spread"),
                "contested": result.get("contested"),
                "morph_sha": result.get("morph_sha"),
                "files": (result.get("morph") or {}).get("files"),
                "top_score": (result.get("forks") or [{}])[0].get("score"),
                "emerging": result.get("emerging"),
            })
        except (RemoteError, OSError, ValueError) as exc:
            errors.append({"target": spec, "error": str(exc)})

    return {
        "catalog": catalog,
        "count": len(rows),
        "errors": errors,
        "rows": rows,
        "note": "Batch resemblance scores across targets — not audit PASS.",
    }


def load_target_list(path: str) -> List[str]:
    with open(path, encoding="utf-8") as fh:
        return [ln.strip() for ln in fh if ln.strip() and not ln.strip().startswith("#")]
