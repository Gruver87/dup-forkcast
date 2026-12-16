"""Compare two seals / rank results — which future is gaining ground."""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple


def _index(forks: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    return {f["id"]: f for f in forks if "id" in f}


def drift(current: Dict[str, Any], previous: Dict[str, Any]) -> Dict[str, Any]:
    """Compute per-fork score deltas and leadership changes."""
    cur = _index(current.get("forks") or [])
    prev = _index(previous.get("forks") or [])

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

    deltas = [abs(r["delta"]) for r in rows if r["delta"] is not None]
    max_abs_delta = round(max(deltas), 2) if deltas else 0.0
    clause_fail_delta = 0
    for fid in ids:
        c = cur.get(fid) or {}
        p = prev.get(fid) or {}
        cok = c.get("clauses_ok")
        pok = p.get("clauses_ok")
        if cok is not None and pok is not None:
            clause_fail_delta += abs(int(cok) - int(pok))

    leader_now = current.get("leader")
    leader_then = previous.get("leader")
    cur_prov = current.get("catalog_provenance") or {}
    prev_hash = previous.get("catalog_hash")
    if prev_hash is None and isinstance(previous.get("catalog_provenance"), dict):
        prev_hash = previous["catalog_provenance"].get("catalog_hash")
    baseline = {
        "seal": previous.get("seal"),
        "day": previous.get("day"),
        "morph_sha": previous.get("morph_sha"),
        "fileset_hash": previous.get("fileset_hash"),
        "catalog_hash": prev_hash,
        "leader": leader_then,
        "resolved_from": previous.get("_resolved_from"),
    }
    return {
        "day": current.get("day"),
        "previous_day": previous.get("day"),
        "previous_seal": previous.get("seal"),
        "baseline": baseline,
        "catalog_hash": cur_prov.get("catalog_hash"),
        "catalog_changed": bool(prev_hash and cur_prov.get("catalog_hash")
                                and prev_hash != cur_prov.get("catalog_hash")),
        "leader": leader_now,
        "previous_leader": leader_then,
        "leader_changed": leader_now != leader_then,
        "morph_sha": current.get("morph_sha"),
        "previous_morph_sha": previous.get("morph_sha"),
        "tree_changed": current.get("morph_sha") != previous.get("morph_sha"),
        "max_abs_delta": max_abs_delta,
        "clause_churn": clause_fail_delta,
        "contested_now": bool(current.get("contested")),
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
        f"max|Δ|    {d.get('max_abs_delta', 0)}  clause_churn={d.get('clause_churn', 0)}",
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


def resolve_seal(root: str, since: str) -> Tuple[str, Dict[str, Any]]:
    """Resolve --since to a seal path + payload (digest prefix, history filename, or path)."""
    root = os.path.abspath(root)
    needle = since.strip()
    candidates: List[str] = []

    if os.path.isfile(needle):
        candidates.append(needle)
    elif os.path.isfile(os.path.join(root, needle)):
        candidates.append(os.path.join(root, needle))

    hist = os.path.join(root, ".forkcast", "history")
    if os.path.isdir(hist):
        for name in sorted(os.listdir(hist), reverse=True):
            if not name.endswith(".json"):
                continue
            path = os.path.join(hist, name)
            if needle in name or name.startswith(needle) or needle in path:
                candidates.append(path)
            try:
                with open(path, encoding="utf-8") as fh:
                    payload = json.load(fh)
                digest = str(payload.get("seal") or "")
                if digest.startswith(needle) or needle.startswith(digest[:12]):
                    candidates.append(path)
            except (OSError, json.JSONDecodeError, TypeError):
                continue

    seal_default = os.path.join(root, ".forkcast", "seal.json")
    if needle in ("seal", "latest", ".") and os.path.isfile(seal_default):
        candidates.append(seal_default)

    seen = set()
    for path in candidates:
        ap = os.path.abspath(path)
        if ap in seen or not os.path.isfile(ap):
            continue
        seen.add(ap)
        with open(ap, encoding="utf-8") as fh:
            payload = json.load(fh)
        if not isinstance(payload, dict):
            continue
        return ap, payload
    raise FileNotFoundError(f"no seal matching --since {since!r} under {root}")


def gate_drift(d: Dict[str, Any], fail_on: Optional[float] = None,
               fail_on_leader: bool = False,
               fail_on_contested: bool = False,
               fail_on_catalog_change: bool = False) -> Tuple[bool, str]:
    """Return (ok, reason). ok=False means CI should fail."""
    if fail_on_leader and d.get("leader_changed"):
        return False, "leader changed"
    if fail_on_contested and d.get("contested_now"):
        return False, "leadership contested"
    if fail_on_catalog_change and d.get("catalog_changed"):
        return False, "catalog hash changed vs baseline"
    if fail_on is not None:
        max_d = float(d.get("max_abs_delta") or 0)
        if max_d > float(fail_on):
            return False, f"max_abs_delta {max_d} > fail-on {fail_on}"
    return True, "ok"
