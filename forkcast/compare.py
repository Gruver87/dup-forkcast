"""Compare the same catalog against two trees (local and/or GitHub)."""
from __future__ import annotations

from typing import Any, Dict, List, Optional


def compare_scores(
    left: Dict[str, Any],
    right: Dict[str, Any],
    *,
    left_label: str = "left",
    right_label: str = "right",
) -> Dict[str, Any]:
    """Side-by-side fork scores: which future fits which tree better."""
    lix = {f["id"]: f for f in (left.get("forks") or []) if "id" in f}
    rix = {f["id"]: f for f in (right.get("forks") or []) if "id" in f}
    ids = sorted(set(lix) | set(rix))
    rows: List[Dict[str, Any]] = []
    for fid in ids:
        lf = lix.get(fid)
        rf = rix.get(fid)
        ls = float(lf["score"]) if lf else None
        rs = float(rf["score"]) if rf else None
        delta = None if ls is None or rs is None else round(rs - ls, 2)
        prefer = None
        if delta is not None:
            if delta > 0.5:
                prefer = right_label
            elif delta < -0.5:
                prefer = left_label
            else:
                prefer = "tie"
        rows.append({
            "id": fid,
            "left_score": ls,
            "right_score": rs,
            "delta": delta,
            "prefer": prefer,
            "left_status": (lf or {}).get("status"),
            "right_status": (rf or {}).get("status"),
            "claim": (lf or rf or {}).get("claim") or "",
        })
    rows.sort(key=lambda r: (-abs(r["delta"] or 0), r["id"]))

    return {
        "left": {
            "label": left_label,
            "leader": left.get("leader"),
            "spread": left.get("spread"),
            "morph_sha": left.get("morph_sha"),
            "root": left.get("root"),
            "remote": left.get("remote"),
        },
        "right": {
            "label": right_label,
            "leader": right.get("leader"),
            "spread": right.get("spread"),
            "morph_sha": right.get("morph_sha"),
            "root": right.get("root"),
            "remote": right.get("remote"),
        },
        "leader_same": left.get("leader") == right.get("leader"),
        "forks": rows,
        "catalog": left.get("catalog") or right.get("catalog"),
        "note": "Compare is resemblance delta across trees — not which repo is better / PASS.",
    }
