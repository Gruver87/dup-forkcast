"""Bundle Forkcast evidence into a zip for sharing / archival."""
from __future__ import annotations

import os
import zipfile
from typing import List, Optional

from .brief import pr_comment
from .engine import run_score
from .report import as_json
from .seal import seal_payload


def pack_bundle(root: str, out: str, catalog: Optional[str] = None,
                *, pr_md: bool = False) -> str:
    root = os.path.abspath(root)
    if not os.path.isabs(out):
        out = os.path.join(root, out)
    os.makedirs(os.path.dirname(out) or root, exist_ok=True)

    names: List[str] = []
    candidates = [
        "forks.forkcast",
        "catalog.forkcast",
        "forkcast.forkcast",
        ".forkcastignore",
        "README.md",
        "CHANGELOG.md",
        "pyproject.toml",
    ]
    if catalog:
        candidates.insert(0, catalog)

    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        for name in candidates:
            path = name if os.path.isabs(name) else os.path.join(root, name)
            if os.path.isfile(path):
                arc = os.path.relpath(path, root)
                zf.write(path, arc.replace("\\", "/"))
                names.append(arc)
        forks_dir = os.path.join(root, "forks")
        if os.path.isdir(forks_dir):
            for dirpath, _, files in os.walk(forks_dir):
                for fn in files:
                    if not fn.endswith(".forkcast"):
                        continue
                    full = os.path.join(dirpath, fn)
                    arc = os.path.relpath(full, root)
                    zf.write(full, arc.replace("\\", "/"))
                    names.append(arc)
        fc = os.path.join(root, ".forkcast")
        if os.path.isdir(fc):
            for dirpath, _, files in os.walk(fc):
                for fn in files:
                    if fn.endswith((".json", ".html", ".sarif", ".md")):
                        full = os.path.join(dirpath, fn)
                        arc = os.path.relpath(full, root)
                        zf.write(full, arc.replace("\\", "/"))
                        names.append(arc)
        if pr_md:
            result = run_score(root, catalog=catalog, explain=True)
            md = pr_comment(result)
            zf.writestr("PR_COMMENT.md", md)
            names.append("PR_COMMENT.md")
            zf.writestr("brief.json", as_json({"leader": result.get("leader"),
                                               "spread": result.get("spread"),
                                               "catalog_hash": (result.get("catalog_provenance") or {}).get("catalog_hash")}) + "\n")
            names.append("brief.json")
        manifest = "forkcast-pack\n" + "\n".join(sorted(set(names))) + "\n"
        zf.writestr("MANIFEST.txt", manifest)
    return out
