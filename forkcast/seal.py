"""Score seals: portable, verifiable statement of a scoring run. Not an audit PASS."""
from __future__ import annotations

import hashlib
import json
from typing import Any, Dict


def _canonical(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def seal_payload(result: Dict[str, Any], *, rationale: str = "") -> Dict[str, Any]:
    prov = result.get("catalog_provenance") or {}
    body = {
        "format": "forkcast-seal/1",
        "catalog": result.get("catalog"),
        "catalog_version": result.get("catalog_version"),
        "catalog_hash": prov.get("catalog_hash"),
        "fileset_hash": result.get("fileset_hash"),
        "day": result.get("day"),
        "morph_sha": result.get("morph_sha"),
        "leader": result.get("leader"),
        "spread": result.get("spread"),
        "contested": result.get("contested"),
        "emerging": result.get("emerging"),
        "expired": result.get("expired"),
        "rationale": rationale or None,
        "remote": (
            {
                "slug": (result.get("remote") or {}).get("ref", {}).get("slug"),
                "ref": (result.get("remote") or {}).get("ref", {}).get("ref"),
                "method": (result.get("remote") or {}).get("method"),
            }
            if result.get("remote") else None
        ),
        "forks": [
            {
                "id": f["id"],
                "score": f["score"],
                "weighted": f["weighted"],
                "status": f["status"],
                "clauses_ok": f.get("clauses_ok"),
                "clause_count": f.get("clause_count"),
            }
            for f in result.get("forks", [])
        ],
        "note": "resemblance seal — not PASS / audit / production-ready",
    }
    digest = hashlib.sha256(_canonical(body).encode("utf-8")).hexdigest()
    body["seal"] = digest
    return body


def seal_allows_remote_catalog(result: Dict[str, Any], allow: bool) -> bool:
    prov = result.get("catalog_provenance") or {}
    if prov.get("remote_catalog") and not allow:
        return False
    return True


def verify_seal(payload: Dict[str, Any]) -> bool:
    if not isinstance(payload, dict) or "seal" not in payload:
        return False
    copy = dict(payload)
    expect = copy.pop("seal")
    got = hashlib.sha256(_canonical(copy).encode("utf-8")).hexdigest()
    return got == expect
