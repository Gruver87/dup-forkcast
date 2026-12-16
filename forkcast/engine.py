"""Score forks against morphometry. High score = tree resembles that future."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .lang import Catalog, Fork, ForkError, load_catalog
from .morph import Morph, any_path_matches, edges_matching, paths_matching, scan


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
    status: str  # emerging | contending | fading | expired | unrealized
    horizon: str
    claim: str
    evidence: List[Evidence] = field(default_factory=list)
    realized: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "score": round(self.score, 2), "weighted": round(self.weighted, 2),
            "weight": self.weight, "status": self.status, "horizon": self.horizon,
            "claim": self.claim, "realized": self.realized,
            "evidence": [e.to_dict() for e in self.evidence],
        }


def _clamp(x: float, lo: float = 0.0, hi: float = 100.0) -> float:
    return max(lo, min(hi, x))


def score_fork(fork: Fork, morph: Morph, today: str) -> ForkScore:
    """Each clause contributes equal share of 100 points (empty clauses skipped)."""
    clauses: List[Tuple[str, float, bool, str]] = []  # kind, delta, ok, detail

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

    for edge in fork.forbid_edge:
        hits = edges_matching(morph, edge.frm, edge.to)
        ok = not hits
        detail = f"forbid {edge.frm} -> {edge.to}: {len(hits)} edge(s)"
        if hits:
            detail += f" e.g. {hits[0].src} -> {hits[0].dst}"
        clauses.append(("forbid_edge", 1.0 if ok else 0.0, ok, detail))

    for name in fork.prefer_symbol:
        hit = name in morph.symbols or any(name == s.split("::")[-1] for s in morph.symbols)
        # also allow substring in symbol set short names
        if not hit:
            hit = any(s == name or s.endswith("::" + name) for s in morph.symbols)
        clauses.append(("prefer_symbol", 1.0 if hit else 0.0, hit,
                        f"{'seen' if hit else 'missing'} symbol {name}"))

    for name in fork.avoid_symbol:
        hit = any(s == name or s.endswith("::" + name) for s in morph.symbols)
        ok = not hit
        clauses.append(("avoid_symbol", 1.0 if ok else 0.0, ok,
                        f"{'leaked' if hit else 'clear'}: {name}"))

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
            evidence.append(Evidence(kind, detail, delta if ok else -share, ok))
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
    )


def rank(scores: Sequence[ForkScore]) -> List[ForkScore]:
    return sorted(scores, key=lambda s: (-s.weighted, -s.score, s.id))


def run_score(root: str = ".", catalog: Optional[str] = None,
              today: Optional[str] = None) -> Dict[str, Any]:
    root = os.path.abspath(root)
    now = today or today_iso()
    cat, path = load_catalog(root, catalog)
    ignore = cat.setting("ignore")
    if isinstance(ignore, str):
        ignore = [p.strip() for p in ignore.split(",") if p.strip()]
    elif not isinstance(ignore, list):
        ignore = None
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
        "forks": [s.to_dict() for s in ordered],
        "leader": leader.id if leader else None,
        "spread": round(spread, 2),
        "contested_at": contested_at,
        "contested": spread < contested_at and len(ordered) >= 2,
        "emerging": [s.id for s in ordered if s.status == "emerging"],
        "expired": [s.id for s in ordered if s.status == "expired"],
        "note": "Scores measure resemblance to a declared future — not readiness or audit PASS.",
    }
