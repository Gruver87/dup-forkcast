"""Bundle Forkcast evidence into a zip for sharing / archival."""
from __future__ import annotations

import os
import zipfile
from typing import List, Optional


def pack_bundle(root: str, out: str, catalog: Optional[str] = None) -> str:
    root = os.path.abspath(root)
    if not os.path.isabs(out):
        out = os.path.join(root, out)
    os.makedirs(os.path.dirname(out) or root, exist_ok=True)

    names: List[str] = []
    candidates = [
        "forks.forkcast",
        "catalog.forkcast",
        "forkcast.forkcast",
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
        manifest = "forkcast-pack\n" + "\n".join(sorted(set(names))) + "\n"
        zf.writestr("MANIFEST.txt", manifest)
    return out
