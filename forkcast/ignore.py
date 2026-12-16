"""`.forkcastignore` — path exclusion for morphometry (gitignore-ish globs)."""
from __future__ import annotations

import os
from typing import Iterable, List, Optional, Sequence, Set

from .morph import IGNORE_DIRS, match_any, normalize

DEFAULT_EXCLUDES = [
    ".git/**",
    ".forkcast/**",
    ".forkcast/remotes/**",
    "__pycache__/**",
    ".venv/**",
    "venv/**",
    "node_modules/**",
    "dist/**",
    "build/**",
    "target/**",
    "*.egg-info/**",
    ".mypy_cache/**",
    ".pytest_cache/**",
]


def load_forkcastignore(root: str) -> List[str]:
    path = os.path.join(root, ".forkcastignore")
    if not os.path.isfile(path):
        return []
    patterns: List[str] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            raw = line.strip()
            if not raw or raw.startswith("#"):
                continue
            patterns.append(normalize(raw))
    return patterns


def merge_ignores(
    root: str,
    catalog_ignore: Optional[Sequence[str]] = None,
    extra: Optional[Sequence[str]] = None,
) -> List[str]:
    """Resolve effective ignore patterns (dirs + globs)."""
    out: List[str] = list(DEFAULT_EXCLUDES)
    # Legacy dir-name ignores from morph
    out.extend(sorted(IGNORE_DIRS))
    out.extend(load_forkcastignore(root))
    if catalog_ignore:
        for p in catalog_ignore:
            out.append(str(p).strip())
    if extra:
        out.extend(str(p).strip() for p in extra if str(p).strip())
    # de-dupe preserve order
    seen: Set[str] = set()
    uniq: List[str] = []
    for p in out:
        if not p or p in seen:
            continue
        seen.add(p)
        uniq.append(p)
    return uniq


def dir_names_from_patterns(patterns: Sequence[str]) -> Set[str]:
    """Extract bare directory names for walk-time skipping (best-effort)."""
    dirs: Set[str] = set(IGNORE_DIRS)
    for p in patterns:
        n = normalize(p).rstrip("/")
        if "/" not in n and "*" not in n and "?" not in n:
            dirs.add(n)
        elif n.endswith("/**"):
            head = n[:-3]
            if "/" not in head and "*" not in head:
                dirs.add(head)
    return dirs


def path_excluded(path: str, patterns: Sequence[str]) -> bool:
    return match_any(normalize(path), patterns)
