"""Catalog / fileset provenance for seals and CI trust boundaries."""
from __future__ import annotations

import hashlib
import os
from typing import Any, Dict, List, Optional, Sequence


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def catalog_hash(sources: Sequence[str]) -> str:
    """Stable hash of catalog source file bytes (sorted paths)."""
    h = hashlib.sha256()
    for path in sorted(os.path.abspath(p) for p in sources if p and os.path.isfile(p)):
        h.update(path.encode("utf-8"))
        h.update(b"\0")
        with open(path, "rb") as fh:
            h.update(fh.read())
        h.update(b"\0")
    # directory catalogs: hash all .forkcast files already expanded into sources
    return h.hexdigest()[:24]


def fileset_hash(paths: Sequence[str]) -> str:
    h = hashlib.sha256()
    for p in sorted(paths):
        h.update(p.encode("utf-8"))
        h.update(b"\0")
    return h.hexdigest()[:16]


def catalog_provenance(
    *,
    name: str,
    path: str,
    sources: Sequence[str],
    version: int,
    remote: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    src = [os.path.abspath(s) for s in sources if s]
    is_remote_tree = bool(remote)
    # Catalog is "remote-sourced" only if path sits under a remotes cache
    remote_catalog = any(
        (os.sep + ".forkcast" + os.sep + "remotes" + os.sep) in s.replace("/", os.sep)
        for s in src + [os.path.abspath(path)]
    )
    return {
        "name": name,
        "path": os.path.abspath(path),
        "sources": src,
        "catalog_hash": catalog_hash(src) if src else _sha256_text(name)[:24],
        "catalog_version": version,
        "remote_tree": is_remote_tree,
        "remote_catalog": remote_catalog,
        "note": "Provenance of catalog bytes — not authenticity / audit PASS.",
    }
