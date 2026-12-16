"""Determinism contract: same tree + catalog ⇒ identical canonical rank JSON."""
from __future__ import annotations

import json
import os
import tempfile
from typing import Any, Dict, List, Optional, Tuple

from .engine import run_score
from .report import as_json


def _canonical_rank(result: Dict[str, Any]) -> str:
    """Stable subset used for determinism (drop volatile paths if needed)."""
    body = {
        "catalog": result.get("catalog"),
        "catalog_hash": (result.get("catalog_provenance") or {}).get("catalog_hash"),
        "day": result.get("day"),
        "leader": result.get("leader"),
        "spread": result.get("spread"),
        "contested": result.get("contested"),
        "morph_sha": result.get("morph_sha"),
        "fileset_hash": result.get("fileset_hash"),
        "forks": [
            {
                "id": f["id"],
                "score": f["score"],
                "weighted": f["weighted"],
                "status": f["status"],
                "clauses_ok": f.get("clauses_ok"),
                "contributions": [
                    {
                        "rule_id": c.get("rule_id"),
                        "matched": c.get("matched"),
                        "delta": c.get("delta"),
                    }
                    for c in (f.get("contributions") or [])
                ],
            }
            for f in (result.get("forks") or [])
        ],
    }
    return json.dumps(body, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def run_twice(root: str, catalog: Optional[str] = None, today: str = "2026-12-16") -> Tuple[str, str, Dict[str, Any]]:
    a = run_score(root, catalog=catalog, today=today, explain=True)
    b = run_score(root, catalog=catalog, today=today, explain=True)
    return _canonical_rank(a), _canonical_rank(b), a


def check_determinism(root: str, catalog: Optional[str] = None, today: str = "2026-12-16") -> Dict[str, Any]:
    ca, cb, sample = run_twice(root, catalog=catalog, today=today)
    ok = ca == cb
    return {
        "ok": ok,
        "root": os.path.abspath(root),
        "catalog": sample.get("catalog"),
        "leader": sample.get("leader"),
        "canonical_a": ca,
        "match": ok,
        "note": "Determinism check — identical canonical JSON twice; not audit PASS.",
    }


def fixture_roots(base: Optional[str] = None) -> List[str]:
    here = base or os.path.join(os.path.dirname(os.path.dirname(__file__)), "tests", "fixtures", "determinism")
    if not os.path.isdir(here):
        return []
    return sorted(
        os.path.join(here, name)
        for name in os.listdir(here)
        if os.path.isdir(os.path.join(here, name)) and not name.startswith(".")
    )


def check_all_fixtures(base: Optional[str] = None) -> Dict[str, Any]:
    rows = []
    all_ok = True
    for root in fixture_roots(base):
        report = check_determinism(root)
        rows.append({"fixture": os.path.basename(root), "ok": report["ok"], "leader": report.get("leader")})
        all_ok = all_ok and bool(report["ok"])
    return {
        "ok": all_ok and bool(rows),
        "fixtures": rows,
        "count": len(rows),
        "note": "Golden fixture determinism — not audit PASS.",
    }
