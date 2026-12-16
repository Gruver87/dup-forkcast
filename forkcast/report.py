"""Renderers for Forkcast scores."""
from __future__ import annotations

import json
from typing import Any, Dict, List


def as_json(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True)


def terminal(result: Dict[str, Any], limit_evidence: int = 4) -> str:
    lines: List[str] = []
    add = lines.append
    morph = result.get("morph") or {}
    add(f"FORKCAST  catalog={result.get('catalog')}  day={result.get('day')}")
    add(f"tree      {morph.get('files', 0)} files  {morph.get('loc', 0)} loc  "
        f"{morph.get('symbols', 0)} symbols  {morph.get('edges', 0)} edges  "
        f"sha={result.get('morph_sha')}")
    add("")
    contested = "CONTESTED" if result.get("contested") else "decisive"
    add(f"RANKING   leader={result.get('leader') or '—'}  "
        f"spread={result.get('spread')}  ({contested})")
    add(f"  {'fork':<22}{'score':>7}{'wscore':>8}  status")
    for f in result.get("forks") or []:
        add(f"  {f['id']:<22}{f['score']:>7.1f}{f['weighted']:>8.1f}  {f['status']}")
        if f.get("claim"):
            add(f"    claim: {f['claim']}")
        for ev in (f.get("evidence") or [])[:limit_evidence]:
            mark = "+" if ev.get("ok") else "-"
            add(f"    {mark} [{ev.get('kind')}] {ev.get('detail')}")
        if len(f.get("evidence") or []) > limit_evidence:
            add(f"    … {len(f['evidence']) - limit_evidence} more")
        add("")
    if result.get("emerging"):
        add(f"EMERGING  {', '.join(result['emerging'])}")
    if result.get("expired"):
        add(f"EXPIRED   {', '.join(result['expired'])}")
    add("")
    add(result.get("note") or "")
    return "\n".join(lines).rstrip() + "\n"


def markdown(result: Dict[str, Any]) -> str:
    lines = [
        f"# Forkcast — {result.get('catalog')}",
        "",
        f"Day `{result.get('day')}` · leader **{result.get('leader') or '—'}** · "
        f"spread `{result.get('spread')}`",
        "",
        "| fork | score | weighted | status | claim |",
        "| --- | ---: | ---: | --- | --- |",
    ]
    for f in result.get("forks") or []:
        claim = (f.get("claim") or "").replace("|", "/")
        lines.append(
            f"| `{f['id']}` | {f['score']:.1f} | {f['weighted']:.1f} | {f['status']} | {claim} |"
        )
    lines += ["", f"> {result.get('note')}", ""]
    return "\n".join(lines)
