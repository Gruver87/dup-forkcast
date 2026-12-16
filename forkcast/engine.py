"""Score forks against morphometry. High score = tree resembles that future."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .lang import Fork, load_catalog
from .morph import (
    Morph,
    any_path_matches,
    edges_matching,
    has_symbol,
    paths_matching,
    scan,
    text_hits,
)


def today_iso() -> str:
    return date.today().isoformat()


@dataclass
class Evidence:
    kind: str
    detail: str
    delta: float
    ok: bool

    def to_dict(self) -> Dict[str, Any]:
        return {"kind": self.kind, "detail": self.detail, "delta": round(self.delta, 3), "ok": self.ok}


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

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "score": round(self.score, 2), "weighted": round(self.weighted, 2),
            "weight": self.weight, "status": self.status, "horizon": self.horizon,
            "claim": self.claim, "realized": self.realized, "clause_count": self.clause_count,
            "evidence": [e.to_dict() for e in self.evidence],
        }


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def score_fork(fork: Fork, morph: Morph, today: str) -> ForkScore:
    """Each clause contributes equal share of 100 points (empty clauses skipped)."""
    clauses: List[Tuple[str, float, bool, str]] = []  # kind, frac 0..1, ok, detail

    for pat in fork.require_present:
        hit = any_path_matches(morph, [pat])
        clauses.append(("require_present", 1.0 if hit else 0.0, hit,
                        f"{'found' if hit else 'missing'}: {pat}"))

    for pat in fork.require_absent:
        present = any_path_matches(morph, [pat])
        ok = not present
        detail = f"{'still present' if present else 'absent (good)'}: {pat}"
        if present:
            found = paths_matching(morph, [pat])[:3]
            detail += f" -> {', '.join(found)}"
        clauses.append(("require_absent", 1.0 if ok else 0.0, ok, detail))

    for pat in fork.prefer_path:
        hit = any_path_matches(morph, [pat])
        # soft: half credit when missing (does not tank the future as hard as require)
        frac = 1.0 if hit else 0.35
        clauses.append(("prefer_path", frac, hit,
                        f"{'found' if hit else 'missing (soft)'}: {pat}"))

    for edge in fork.forbid_edge:
        hits = edges_matching(morph, edge.frm, edge.to)
        ok = not hits
        detail = f"forbid {edge.frm} -> {edge.to}: {len(hits)} edge(s)"
        if hits:
            detail += f" e.g. {hits[0].src} -> {hits[0].dst}"
        clauses.append(("forbid_edge", 1.0 if ok else 0.0, ok, detail))

    for edge in fork.require_edge:
        hits = edges_matching(morph, edge.frm, edge.to)
        ok = bool(hits)
        detail = f"require {edge.frm} -> {edge.to}: {len(hits)} edge(s)"
        if hits:
            detail += f" e.g. {hits[0].src} -> {hits[0].dst}"
        clauses.append(("require_edge", 1.0 if ok else 0.0, ok, detail))

    for name in fork.prefer_symbol:
        hit = has_symbol(morph, name)
        clauses.append(("prefer_symbol", 1.0 if hit else 0.0, hit,
                        f"{'seen' if hit else 'missing'} symbol {name}"))

    for name in fork.avoid_symbol:
        hit = has_symbol(morph, name)
        ok = not hit
        clauses.append(("avoid_symbol", 1.0 if ok else 0.0, ok,
                        f"{'leaked' if hit else 'clear'}: {name}"))

    for rule in fork.text_absent:
        hits = text_hits(morph, rule.scope, rule.pattern)
        ok = not hits
        detail = f"text_absent /{rule.pattern}/ in {rule.scope}: {len(hits)} hit(s)"
        if hits:
            detail += f" e.g. {hits[0][0]}:{hits[0][1]}"
        clauses.append(("text_absent", 1.0 if ok else 0.0, ok, detail))

    for rule in fork.text_present:
        hits = text_hits(morph, rule.scope, rule.pattern)
        ok = bool(hits)
        detail = f"text_present /{rule.pattern}/ in {rule.scope}: {len(hits)} hit(s)"
        if hits:
            detail += f" e.g. {hits[0][0]}:{hits[0][1]}"
        clauses.append(("text_present", 1.0 if ok else 0.0, ok, detail))

    for rule in fork.min_matches:
        n = len(paths_matching(morph, [rule.pattern]))
        ok = n >= rule.count
        clauses.append(("min_matches", 1.0 if ok else 0.0, ok,
                        f"min_matches {rule.pattern}: {n} >= {rule.count}"))

    for rule in fork.max_matches:
        n = len(paths_matching(morph, [rule.pattern]))
        ok = n <= rule.count
        clauses.append(("max_matches", 1.0 if ok else 0.0, ok,
                        f"max_matches {rule.pattern}: {n} <= {rule.count}"))

    if not clauses:
        raw = 0.0
        evidence: List[Evidence] = [Evidence("empty", "fork has no scorable clauses", 0.0, False)]
    else:
        share = 100.0 / len(clauses)
        evidence = []
        total = 0.0
        for kind, frac, ok, detail in clauses:
            delta = share * frac
            total += delta
            evidence.append(Evidence(kind, detail, delta if ok else -(share * (1.0 - frac) or share), ok))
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
    )


def rank(scores: Sequence[ForkScore]) -> List[ForkScore]:
    return sorted(scores, key=lambda s: (-s.weighted, -s.score, s.id))


def run_score(root: str = ".", catalog: Optional[str] = None,
              today: Optional[str] = None,
              morph: Optional[Morph] = None) -> Dict[str, Any]:
    root = os.path.abspath(root)
    now = today or today_iso()
    cat, path = load_catalog(root, catalog)
    ignore = cat.setting("ignore")
    if isinstance(ignore, str):
        ignore = [p.strip() for p in ignore.split(",") if p.strip()]
    elif not isinstance(ignore, list):
        ignore = None
    if morph is None:
        morph = scan(root, ignore=ignore)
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

    return {
        "catalog": cat.name,
        "catalog_path": path,
        "catalog_sources": list(cat.sources),
        "root": root,
        "day": now,
        "morph": morph.stats(),
        "morph_sha": morph.sha(),
        "morph_engine": morph.engine,
        "forks": [s.to_dict() for s in ordered],
        "leader": leader.id if leader else None,
        "spread": round(spread, 2),
        "contested_at": contested_at,
        "contested": spread < contested_at and len(ordered) >= 2,
        "emerging": [s.id for s in ordered if s.status == "emerging"],
        "expired": [s.id for s in ordered if s.status == "expired"],
        "note": "Scores measure resemblance to a declared future — not readiness or audit PASS.",
    }
