"""Score forks against morphometry. High score = tree resembles that future."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .ignore import dir_names_from_patterns, merge_ignores
from .lang import Fork, load_catalog, validate_catalog
from .morph import (
    Morph,
    any_path_matches,
    edges_matching,
    has_symbol,
    paths_matching,
    scan,
    scope_morph,
    text_hits,
)
from .provenance import catalog_provenance, fileset_hash


def today_iso() -> str:
    return date.today().isoformat()


@dataclass
class Evidence:
    kind: str
    detail: str
    delta: float
    ok: bool
    rule_id: str = ""
    weight: float = 0.0
    matched: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "kind": self.kind,
            "detail": self.detail,
            "delta": round(self.delta, 3),
            "ok": self.ok,
            "rule_id": self.rule_id or self.kind,
            "weight": round(self.weight, 3),
            "matched": bool(self.matched or self.ok),
        }

    def contribution(self) -> Dict[str, Any]:
        return {
            "rule_id": self.rule_id or self.kind,
            "kind": self.kind,
            "weight": round(self.weight, 3),
            "matched": self.ok,
            "delta": round(self.delta, 3),
            "evidence": self.detail,
        }


@dataclass
class ForkScore:
    id: str
    score: float
    weighted: float
    weight: float
    status: str
    horizon: str
    claim: str
    evidence: List[Evidence] = field(default_factory=list)
    realized: bool = False
    clause_count: int = 0
    scope: List[str] = field(default_factory=list)
    clauses_ok: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "score": round(self.score, 2), "weighted": round(self.weighted, 2),
            "weight": self.weight, "status": self.status, "horizon": self.horizon,
            "claim": self.claim, "realized": self.realized, "clause_count": self.clause_count,
            "clauses_ok": self.clauses_ok,
            "scope": list(self.scope) if self.scope else ["**"],
            "evidence": [e.to_dict() for e in self.evidence],
            "contributions": [e.contribution() for e in self.evidence],
        }


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def score_fork(fork: Fork, morph: Morph, today: str) -> ForkScore:
    """Each clause contributes equal share of 100 points (empty clauses skipped)."""
    view = scope_morph(morph, fork.scope)
    clauses: List[Tuple[str, str, float, bool, str]] = []
    counters: Dict[str, int] = {}

    def _rid(kind: str) -> str:
        n = counters.get(kind, 0)
        counters[kind] = n + 1
        return f"{kind}:{n}" if n else kind

    for pat in fork.require_present:
        hit = any_path_matches(view, [pat])
        clauses.append(("require_present", _rid("require_present"), 1.0 if hit else 0.0, hit,
                        f"{'found' if hit else 'missing'}: {pat}"))

    for pat in fork.require_absent:
        present = any_path_matches(view, [pat])
        ok = not present
        detail = f"{'still present' if present else 'absent (good)'}: {pat}"
        if present:
            found = paths_matching(view, [pat])[:3]
            detail += f" -> {', '.join(found)}"
        clauses.append(("require_absent", _rid("require_absent"), 1.0 if ok else 0.0, ok, detail))

    for pat in fork.prefer_path:
        hit = any_path_matches(view, [pat])
        frac = 1.0 if hit else 0.35
        clauses.append(("prefer_path", _rid("prefer_path"), frac, hit,
                        f"{'found' if hit else 'missing (soft)'}: {pat}"))

    for edge in fork.forbid_edge:
        hits = edges_matching(view, edge.frm, edge.to)
        ok = not hits
        detail = f"forbid {edge.frm} -> {edge.to}: {len(hits)} edge(s)"
        if hits:
            detail += f" e.g. {hits[0].src} -> {hits[0].dst}"
        clauses.append(("forbid_edge", _rid("forbid_edge"), 1.0 if ok else 0.0, ok, detail))

    for edge in fork.require_edge:
        hits = edges_matching(view, edge.frm, edge.to)
        ok = bool(hits)
        detail = f"require {edge.frm} -> {edge.to}: {len(hits)} edge(s)"
        if hits:
            detail += f" e.g. {hits[0].src} -> {hits[0].dst}"
        clauses.append(("require_edge", _rid("require_edge"), 1.0 if ok else 0.0, ok, detail))

    for name in fork.prefer_symbol:
        hit = has_symbol(view, name)
        clauses.append(("prefer_symbol", _rid("prefer_symbol"), 1.0 if hit else 0.0, hit,
                        f"{'seen' if hit else 'missing'} symbol {name}"))

    for name in fork.avoid_symbol:
        hit = has_symbol(view, name)
        ok = not hit
        clauses.append(("avoid_symbol", _rid("avoid_symbol"), 1.0 if ok else 0.0, ok,
                        f"{'leaked' if hit else 'clear'}: {name}"))

    for rule in fork.text_absent:
        hits = text_hits(view, rule.scope, rule.pattern)
        ok = not hits
        detail = f"text_absent /{rule.pattern}/ in {rule.scope}: {len(hits)} hit(s)"
        if hits:
            detail += f" e.g. {hits[0][0]}:{hits[0][1]}"
        clauses.append(("text_absent", _rid("text_absent"), 1.0 if ok else 0.0, ok, detail))

    for rule in fork.text_present:
        hits = text_hits(view, rule.scope, rule.pattern)
        ok = bool(hits)
        detail = f"text_present /{rule.pattern}/ in {rule.scope}: {len(hits)} hit(s)"
        if hits:
            detail += f" e.g. {hits[0][0]}:{hits[0][1]}"
        clauses.append(("text_present", _rid("text_present"), 1.0 if ok else 0.0, ok, detail))

    for rule in fork.min_matches:
        n = len(paths_matching(view, [rule.pattern]))
        ok = n >= rule.count
        clauses.append(("min_matches", _rid("min_matches"), 1.0 if ok else 0.0, ok,
                        f"min_matches {rule.pattern}: {n} >= {rule.count}"))

    for rule in fork.max_matches:
        n = len(paths_matching(view, [rule.pattern]))
        ok = n <= rule.count
        clauses.append(("max_matches", _rid("max_matches"), 1.0 if ok else 0.0, ok,
                        f"max_matches {rule.pattern}: {n} <= {rule.count}"))

    if not clauses:
        raw = 0.0
        evidence: List[Evidence] = [Evidence(
            "empty", "fork has no scorable clauses", 0.0, False,
            rule_id="empty", weight=0.0, matched=False,
        )]
        clauses_ok = 0
    else:
        share = 100.0 / len(clauses)
        evidence = []
        total = 0.0
        clauses_ok = 0
        for kind, rule_id, frac, ok, detail in clauses:
            delta = share * frac
            total += delta
            if ok:
                clauses_ok += 1
            evidence.append(Evidence(
                kind, detail,
                delta if ok else -(share * (1.0 - frac) or share),
                ok,
                rule_id=rule_id,
                weight=share,
                matched=ok,
            ))
        raw = _clamp(total)

    expired = bool(fork.horizon and fork.horizon < today)
    realized = raw >= fork.realize_at
    if expired and not realized:
        status = "expired"
    elif realized:
        status = "emerging"
    elif raw >= 45:
        status = "contending"
    else:
        status = "fading"

    return ForkScore(
        id=fork.id,
        score=raw,
        weighted=raw * fork.weight,
        weight=fork.weight,
        status=status,
        horizon=fork.horizon,
        claim=fork.claim,
        evidence=evidence,
        realized=realized,
        clause_count=len(clauses),
        scope=list(fork.scope),
        clauses_ok=clauses_ok,
    )


def rank(scores: Sequence[ForkScore]) -> List[ForkScore]:
    return sorted(scores, key=lambda s: (-s.weighted, -s.score, s.id))


def run_score(root: str = ".", catalog: Optional[str] = None,
              today: Optional[str] = None,
              morph: Optional[Morph] = None,
              explain: bool = False,
              remote: Optional[Dict[str, Any]] = None,
              allow_remote_catalog: bool = False) -> Dict[str, Any]:
    root = os.path.abspath(root)
    now = today or today_iso()
    cat, path = load_catalog(root, catalog)
    validation = validate_catalog(cat)
    cat_ignore = cat.setting("ignore")
    if isinstance(cat_ignore, str):
        cat_ignore = [p.strip() for p in cat_ignore.split(",") if p.strip()]
    elif not isinstance(cat_ignore, list):
        cat_ignore = None
    patterns = merge_ignores(root, cat_ignore)
    dir_skip = dir_names_from_patterns(patterns)
    if morph is None:
        morph = scan(root, ignore=sorted(dir_skip), exclude_globs=patterns)
    scores = [score_fork(f, morph, now) for f in cat.forks]
    ordered = rank(scores)
    leader = ordered[0] if ordered else None
    spread = 0.0
    if len(ordered) >= 2:
        spread = ordered[0].weighted - ordered[1].weighted
    contested_at = cat.setting("contested_at", 5.0)
    try:
        contested_at = float(contested_at)
    except (TypeError, ValueError):
        contested_at = 5.0

    prov = catalog_provenance(
        name=cat.name, path=path, sources=cat.sources,
        version=cat.catalog_version, remote=remote,
    )
    if prov.get("remote_catalog") and not allow_remote_catalog:
        # Still score, but mark for seal gate
        pass

    payload = {
        "catalog": cat.name,
        "catalog_path": path,
        "catalog_sources": list(cat.sources),
        "catalog_version": cat.catalog_version,
        "catalog_warnings": list(validation.get("warnings") or []),
        "catalog_provenance": prov,
        "root": root,
        "day": now,
        "morph": morph.stats(),
        "morph_sha": morph.sha(),
        "morph_engine": morph.engine,
        "fileset_hash": fileset_hash(sorted(morph.paths)),
        "ignore_patterns": patterns,
        "ignored_defaults": True,
        "forks": [s.to_dict() for s in ordered],
        "leader": leader.id if leader else None,
        "spread": round(spread, 2),
        "contested_at": contested_at,
        "contested": spread < contested_at and len(ordered) >= 2,
        "emerging": [s.id for s in ordered if s.status == "emerging"],
        "expired": [s.id for s in ordered if s.status == "expired"],
        "note": "Scores measure resemblance to a declared future — not readiness or audit PASS.",
    }
    if remote:
        payload["remote"] = remote
    if explain:
        payload["explain"] = True
    return payload
