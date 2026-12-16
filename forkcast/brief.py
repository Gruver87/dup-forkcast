"""Compact PR / CI explanations — deterministic, no network."""
from __future__ import annotations

from typing import Any, Dict, List, Optional


def brief_explain(
    result: Dict[str, Any],
    previous: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    forks = result.get("forks") or []
    leader = forks[0] if forks else None
    contribs: List[Dict[str, Any]] = []
    regressions: List[Dict[str, Any]] = []
    if leader:
        for c in leader.get("contributions") or leader.get("evidence") or []:
            row = {
                "rule_id": c.get("rule_id") or c.get("kind"),
                "matched": c.get("matched", c.get("ok")),
                "delta": c.get("delta"),
                "evidence": c.get("evidence") or c.get("detail"),
            }
            if row["matched"]:
                contribs.append(row)
            else:
                regressions.append(row)
        contribs.sort(key=lambda r: -abs(float(r.get("delta") or 0)))
        regressions.sort(key=lambda r: abs(float(r.get("delta") or 0)), reverse=True)

    delta_leader = None
    if previous and leader:
        prev_forks = {f["id"]: f for f in (previous.get("forks") or [])}
        prev = prev_forks.get(leader["id"])
        if prev and prev.get("score") is not None:
            delta_leader = round(float(leader["score"]) - float(prev["score"]), 2)

    lines = [
        f"Forkcast brief · catalog={result.get('catalog')} · day={result.get('day')}",
        f"leader={result.get('leader') or '—'} score="
        f"{(leader or {}).get('score', '—')} weighted={(leader or {}).get('weighted', '—')} "
        f"status={(leader or {}).get('status', '—')}",
        f"spread={result.get('spread')} contested={result.get('contested')} "
        f"morph={result.get('morph_sha')} engine={result.get('morph_engine')}",
    ]
    if delta_leader is not None:
        sign = "+" if delta_leader >= 0 else ""
        lines.append(f"delta_vs_baseline={sign}{delta_leader}")
    prov = result.get("catalog_provenance") or {}
    if prov:
        lines.append(
            f"catalog_hash={prov.get('catalog_hash')} remote_catalog={prov.get('remote_catalog')}"
        )
    lines.append("top_contributors:")
    for c in contribs[:3]:
        lines.append(f"  + {c['rule_id']} Δ{c.get('delta')}")
    if not contribs[:3]:
        lines.append("  (none)")
    lines.append("top_regressions:")
    for c in regressions[:3]:
        lines.append(f"  - {c['rule_id']} Δ{c.get('delta')}")
    if not regressions[:3]:
        lines.append("  (none)")
    contested = [f["id"] for f in forks[1:3] if result.get("contested")]
    lines.append(
        "contested_near: " + (", ".join(contested) if contested else "—")
    )
    lines.append("note: resemblance ≠ audit PASS")
    text = "\n".join(lines) + "\n"
    return {
        "text": text,
        "leader": result.get("leader"),
        "delta_vs_baseline": delta_leader,
        "top_contributors": contribs[:3],
        "top_regressions": regressions[:3],
        "catalog_hash": prov.get("catalog_hash"),
        "note": "Brief explanation for CI/PR — not PASS.",
    }


def pr_comment(
    result: Dict[str, Any],
    previous: Optional[Dict[str, Any]] = None,
) -> str:
    b = brief_explain(result, previous)
    lines = [
        "### Forkcast",
        "",
        f"- **Leader:** `{b.get('leader') or '—'}`",
        f"- **Spread:** `{result.get('spread')}` · contested=`{result.get('contested')}`",
        f"- **Morph:** `{result.get('morph_sha')}` · engine=`{result.get('morph_engine')}`",
    ]
    if b.get("delta_vs_baseline") is not None:
        lines.append(f"- **Δ vs baseline:** `{b['delta_vs_baseline']}`")
    if b.get("catalog_hash"):
        lines.append(f"- **Catalog hash:** `{b['catalog_hash']}`")
    lines += ["", "**Top contributors**", ""]
    for c in b.get("top_contributors") or []:
        lines.append(f"- `{c['rule_id']}` Δ{c.get('delta')}")
    if not b.get("top_contributors"):
        lines.append("- _(none)_")
    lines += ["", "**Top regressions**", ""]
    for c in b.get("top_regressions") or []:
        lines.append(f"- `{c['rule_id']}` Δ{c.get('delta')}")
    if not b.get("top_regressions"):
        lines.append("- _(none)_")
    lines += [
        "",
        "> Scores measure resemblance to a declared future — not audit PASS.",
        "",
    ]
    return "\n".join(lines)
