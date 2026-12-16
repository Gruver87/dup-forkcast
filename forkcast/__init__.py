"""Forkcast — competing design futures scored against repository morphology.

Public API:
    from forkcast import score
    result = score(".", catalog="forks/")

Stdlib only. No network. No telemetry.
A high score means the tree looks like that future — not an audit PASS.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

__version__ = "0.1.3"
__all__ = ["__version__", "score", "load_catalog", "scan"]


def __getattr__(name: str) -> Any:
    if name == "load_catalog":
        from .lang import load_catalog
        return load_catalog
    if name == "scan":
        from .morph import scan
        return scan
    raise AttributeError(name)


def score(root: str = ".", catalog: Optional[str] = None,
          today: Optional[str] = None) -> Dict[str, Any]:
    """Score every fork in the catalog against the repository morphometry."""
    from .engine import run_score
    return run_score(root, catalog=catalog, today=today)
