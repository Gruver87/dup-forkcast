"""Renderers for Forkcast scores."""
from __future__ import annotations

import html
import json
from typing import Any, Dict, List


def as_json(payload: Dict[str, Any]) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True)


def _esc(value: Any) -> str:
    return html.escape("" if value is None else str(value))


def terminal(result: Dict[str, Any], limit_evidence: int = 4) -> str:
    lines: List[str] = []
    add = lines.append
    morph = result.get("morph") or {}
    add(f"FORKCAST  catalog={result.get('catalog')}  day={result.get('day')}")
    add(f"tree      {morph.get('files', 0)} files  {morph.get('loc', 0)} loc  "
        f"{morph.get('symbols', 0)} symbols  {morph.get('edges', 0)} edges  "
        f"sha={result.get('morph_sha')}  engine={result.get('morph_engine') or 'python'}")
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


def sarif(result: Dict[str, Any]) -> str:
    """Emit SARIF 2.1.0 where failing clauses become results (CI annotations)."""
    rules = {}
    results = []
    for fork in result.get("forks") or []:
        fid = fork.get("id") or "fork"
        for ev in fork.get("evidence") or []:
            if ev.get("ok"):
                continue
            kind = str(ev.get("kind") or "clause")
            rid = f"{fid}/{kind}"
            if rid not in rules:
                rules[rid] = {
                    "id": rid,
                    "name": rid,
                    "shortDescription": {"text": f"Forkcast clause {kind} on {fid}"},
                    "fullDescription": {"text": str(ev.get("detail") or kind)},
                    "defaultConfiguration": {"level": "warning"},
                }
            results.append({
                "ruleId": rid,
                "level": "warning",
                "message": {"text": f"[{fid}] {ev.get('detail')}"},
                "properties": {
                    "fork": fid,
                    "status": fork.get("status"),
                    "score": fork.get("score"),
                    "kind": kind,
                },
            })
    payload = {
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "version": "2.1.0",
        "runs": [{
            "tool": {
                "driver": {
                    "name": "forkcast",
                    "informationUri": "https://github.com/Gruver87/dup-forkcast",
                    "rules": list(rules.values()),
                }
            },
            "results": results,
            "properties": {
                "catalog": result.get("catalog"),
                "leader": result.get("leader"),
                "day": result.get("day"),
                "morph_sha": result.get("morph_sha"),
                "note": result.get("note"),
            },
        }],
    }
    return as_json(payload)


def html_report(result: Dict[str, Any], seal: Dict[str, Any] | None = None) -> str:
    morph = result.get("morph") or {}
    rows = []
    for f in result.get("forks") or []:
        ev = "".join(
            f"<li class=\"{'ok' if e.get('ok') else 'bad'}\">"
            f"[{_esc(e.get('kind'))}] {_esc(e.get('detail'))}</li>"
            for e in (f.get("evidence") or [])[:6]
        )
        score_s = f"{float(f.get('score') or 0):.1f}"
        weight_s = f"{float(f.get('weighted') or 0):.1f}"
        rows.append(
            f"<tr><td><code>{_esc(f.get('id'))}</code></td>"
            f"<td>{_esc(score_s)}</td>"
            f"<td>{_esc(weight_s)}</td>"
            f"<td>{_esc(f.get('status'))}</td>"
            f"<td>{_esc(f.get('claim'))}<ul>{ev}</ul></td></tr>"
        )
    seal_bit = ""
    if seal:
        seal_bit = (
            f"<p class=\"muted\">seal <code>{_esc((seal.get('seal') or '')[:16])}…</code> · "
            f"leader {_esc(seal.get('leader'))}</p>"
        )
    return f"""<!doctype html>
<meta charset="utf-8">
<title>Forkcast — {_esc(result.get('catalog'))}</title>
<style>
 body{{font:14px/1.45 ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;margin:2rem;color:#111;background:#fafafa}}
 h1{{font-size:1.25rem;margin:0 0 .5rem}}
 table{{border-collapse:collapse;width:100%;margin:1rem 0}}
 th,td{{border-bottom:1px solid #ddd;padding:.45rem .5rem;vertical-align:top;text-align:left}}
 .muted{{color:#666}}
 .ok{{color:#0a7}} .bad{{color:#b30}}
 ul{{margin:.35rem 0 0 1rem;padding:0}}
</style>
<h1>Forkcast — {_esc(result.get('catalog'))}</h1>
<p class="muted">day {_esc(result.get('day'))} · leader <strong>{_esc(result.get('leader') or '—')}</strong>
 · spread {_esc(result.get('spread'))}
 · {'contested' if result.get('contested') else 'decisive'}
 · tree {_esc(morph.get('files'))} files / {_esc(morph.get('loc'))} loc
 · sha {_esc(result.get('morph_sha'))}</p>
{seal_bit}
<table>
<tr><th>fork</th><th>score</th><th>weighted</th><th>status</th><th>claim / evidence</th></tr>
{''.join(rows)}
</table>
<p class="muted">{_esc(result.get('note'))}</p>
"""
