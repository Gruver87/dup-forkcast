"""Explain how a catalog change alters rankings on a fixed tree."""
from __future__ import annotations

from typing import Any, Dict, List, Optional

from .engine import run_score
from .morph import Morph, scan


def diff_catalog(
    root: str,
    *,
    catalog_a: Optional[str],
    catalog_b: Optional[str],
    today: Optional[str] = None,
) -> Dict[str, Any]:
    """Score the same morph tree with two catalogs; report per-fork deltas."""
    ignore = None
    # Shared morph so only catalog differs
    morph: Morph = scan(root)
    left = run_score(root, catalog=catalog_a, today=today, morph=morph, explain=True)
    right = run_score(root, catalog=catalog_b, today=today, morph=morph, explain=True)
    lix = {f["id"]: f for f in (left.get("forks") or [])}
    rix = {f["id"]: f for f in (right.get("forks") or [])}
    rows: List[Dict[str, Any]] = []
    for fid in sorted(set(lix) | set(rix)):
        lf, rf = lix.get(fid), rix.get(fid)
        ls = float(lf["score"]) if lf else None
        rs = float(rf["score"]) if rf else None
        delta = None if ls is None or rs is None else round(rs - ls, 2)
        rows.append({
            "id": fid,
            "left_score": ls,
            "right_score": rs,
            "delta": delta,
            "left_status": (lf or {}).get("status"),
            "right_status": (rf or {}).get("status"),
            "new": lf is None and rf is not None,
            "removed": rf is None and lf is not None,
        })
    rows.sort(key=lambda r: (-abs(r["delta"] or 0), r["id"]))
    return {
        "root": left.get("root"),
        "morph_sha": left.get("morph_sha"),
        "left": {
            "catalog": left.get("catalog"),
            "catalog_hash": (left.get("catalog_provenance") or {}).get("catalog_hash"),
            "leader": left.get("leader"),
            "spread": left.get("spread"),
        },
        "right": {
            "catalog": right.get("catalog"),
            "catalog_hash": (right.get("catalog_provenance") or {}).get("catalog_hash"),
            "leader": right.get("leader"),
            "spread": right.get("spread"),
        },
        "leader_same": left.get("leader") == right.get("leader"),
        "forks": rows,
        "note": "Catalog diff on a fixed tree — separates catalog drift from architecture drift. Not PASS.",
    }
