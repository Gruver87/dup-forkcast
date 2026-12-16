"""Compare two seals / rank results — which future is gaining ground."""
from __future__ import annotations

from typing import Any, Dict, List, Optional


def _index(forks: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {f["id"]: f for f in forks if "id" in f}


def drift(current: Dict[str, Any], previous: Dict[str, Any]) -> Dict[str, Any]:
    """Compute per-fork score deltas and leadership changes."""
    cur = _index(current.get("forks") or [])
    prev = _index(previous.get("forks") or previous.get("forks") or [])
    # seals store compact forks
    if not prev and "forks" in previous:
        prev = _index(previous["forks"])

    ids = sorted(set(cur) | set(prev))
    rows: List[Dict[str, Any]] = []
    for fid in ids:
        c = cur.get(fid)
        p = prev.get(fid)
        cscore = float(c["score"]) if c else None
        pscore = float(p["score"]) if p else None
        delta = None if cscore is None or pscore is None else round(cscore - pscore, 2)
        rows.append({
            "id": fid,
            "score": cscore,
            "previous": pscore,
            "delta": delta,
            "status": (c or {}).get("status"),
            "previous_status": (p or {}).get("status"),
            "new": p is None and c is not None,
            "gone": c is None and p is not None,
        })
    rows.sort(key=lambda r: (
        -(r["delta"] if r["delta"] is not None else -9999),
        r["id"],
    ))

    leader_now = current.get("leader")
    leader_then = previous.get("leader")
    return {
        "day": current.get("day"),
        "previous_day": previous.get("day"),
        "leader": leader_now,
        "previous_leader": leader_then,
        "leader_changed": leader_now != leader_then,
        "morph_sha": current.get("morph_sha"),
        "previous_morph_sha": previous.get("morph_sha"),
        "tree_changed": current.get("morph_sha") != previous.get("morph_sha"),
        "forks": rows,
        "note": "Drift is resemblance change between seals — not a quality grade.",
    }


def format_drift(d: Dict[str, Any]) -> str:
    lines = [
        f"DRIFT     day={d.get('day')}  vs  {d.get('previous_day')}",
        f"leader    {d.get('previous_leader') or '—'} -> {d.get('leader') or '—'}"
        + ("  (CHANGED)" if d.get("leader_changed") else ""),
        f"tree      {'changed' if d.get('tree_changed') else 'same'}  "
        f"sha={d.get('previous_morph_sha')} -> {d.get('morph_sha')}",
        "",
        f"  {'fork':<22}{'prev':>7}{'now':>7}{'delta':>8}  status",
    ]
    for row in d.get("forks") or []:
        prev = "—" if row["previous"] is None else f"{row['previous']:.1f}"
        now = "—" if row["score"] is None else f"{row['score']:.1f}"
        if row["delta"] is None:
            delta = "new" if row.get("new") else ("gone" if row.get("gone") else "—")
        else:
            sign = "+" if row["delta"] >= 0 else ""
            delta = f"{sign}{row['delta']:.1f}"
        st = row.get("status") or row.get("previous_status") or ""
        lines.append(f"  {row['id']:<22}{prev:>7}{now:>7}{delta:>8}  {st}")
    lines += ["", d.get("note") or "", ""]
    return "\n".join(lines)
