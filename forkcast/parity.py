"""Python vs Rust morph accel score parity check."""
from __future__ import annotations

import os
from typing import Any, Dict, Optional

from . import accel
from .engine import run_score
from .ignore import dir_names_from_patterns, merge_ignores
from .lang import load_catalog
from .morph import _scan_python, filter_paths


def check_accel_parity(root: str = ".", catalog: Optional[str] = None,
                       today: str = "2026-12-16") -> Dict[str, Any]:
    root = os.path.abspath(root)
    cat, _ = load_catalog(root, catalog)
    cat_ignore = cat.setting("ignore")
    if isinstance(cat_ignore, str):
        cat_ignore = [p.strip() for p in cat_ignore.split(",") if p.strip()]
    elif not isinstance(cat_ignore, list):
        cat_ignore = None
    patterns = merge_ignores(root, cat_ignore)
    dirs = dir_names_from_patterns(patterns)

    py = filter_paths(_scan_python(root, dirs), patterns)
    py.engine = "python"
    left = run_score(root, catalog=catalog, today=today, morph=py, explain=True)

    probe = accel.probe()
    if not probe.get("ok"):
        return {
            "ok": True,
            "skipped": True,
            "reason": "rust accel unavailable — parity N/A",
            "python_leader": left.get("leader"),
            "python_scores": {f["id"]: f["score"] for f in left.get("forks") or []},
            "note": "Accel parity skipped — not FAIL / not PASS.",
        }

    # Force rust path via normal scan (uses accel when available)
    right = run_score(root, catalog=catalog, today=today, explain=True)
    if right.get("morph_engine") != "rust":
        return {
            "ok": True,
            "skipped": True,
            "reason": "scan did not use rust engine",
            "note": "Accel parity skipped — not FAIL / not PASS.",
        }

    lscores = {f["id"]: round(float(f["score"]), 2) for f in (left.get("forks") or [])}
    rscores = {f["id"]: round(float(f["score"]), 2) for f in (right.get("forks") or [])}
    mismatches = []
    for fid in sorted(set(lscores) | set(rscores)):
        if lscores.get(fid) != rscores.get(fid):
            mismatches.append({"id": fid, "python": lscores.get(fid), "rust": rscores.get(fid)})
    ok = left.get("leader") == right.get("leader") and not mismatches
    return {
        "ok": ok,
        "skipped": False,
        "python_leader": left.get("leader"),
        "rust_leader": right.get("leader"),
        "python_morph_sha": left.get("morph_sha"),
        "rust_morph_sha": right.get("morph_sha"),
        "mismatches": mismatches,
        "note": "Accel parity — scores must match; not audit PASS.",
    }
