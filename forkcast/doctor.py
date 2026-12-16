"""Health checks for a Forkcast workspace."""
from __future__ import annotations

import os
from typing import Any, Dict, List

from . import __version__, accel
from .engine import run_score
from .lang import ForkError, load_catalog
from .morph import scan
from .seal import verify_seal


def doctor(root: str = ".", catalog: str | None = None) -> Dict[str, Any]:
    root = os.path.abspath(root)
    checks: List[Dict[str, Any]] = []
    ok = True

    def add(name: str, passed: bool, detail: str, **extra: Any) -> None:
        nonlocal ok
        ok = ok and passed
        row = {"name": name, "ok": passed, "detail": detail}
        row.update(extra)
        checks.append(row)

    add("version", True, __version__)
    accel_info = accel.probe()
    add("accel", True, accel_info.get("engine", "python"), **accel_info)

    try:
        cat, path = load_catalog(root, catalog)
        add("catalog", True, f"{cat.name} ({len(cat.forks)} forks)", path=path, sources=list(cat.sources))
    except ForkError as exc:
        add("catalog", False, str(exc))
        return {"ok": False, "root": root, "checks": checks}

    try:
        ignore = cat.setting("ignore")
        morph = scan(root, ignore=ignore if isinstance(ignore, list) else None)
        add("morph", True, f"{morph.stats()['files']} files engine={morph.engine}", sha=morph.sha())
    except OSError as exc:
        add("morph", False, str(exc))

    try:
        result = run_score(root, catalog=catalog)
        add(
            "rank",
            True,
            f"leader={result.get('leader')} spread={result.get('spread')}",
            emerging=result.get("emerging"),
            expired=result.get("expired"),
        )
    except Exception as exc:  # noqa: BLE001
        add("rank", False, str(exc))

    seal_path = os.path.join(root, ".forkcast", "seal.json")
    if os.path.isfile(seal_path):
        import json
        with open(seal_path, encoding="utf-8") as fh:
            payload = json.load(fh)
        add("seal", verify_seal(payload), seal_path, leader=payload.get("leader"))
    else:
        add("seal", True, "no seal yet (run rank)")

    hist = os.path.join(root, ".forkcast", "history")
    n_hist = 0
    if os.path.isdir(hist):
        n_hist = len([n for n in os.listdir(hist) if n.endswith(".json")])
    add("history", True, f"{n_hist} archived seals")

    return {
        "ok": ok,
        "root": root,
        "version": __version__,
        "checks": checks,
        "note": "Doctor reports workspace health — not audit PASS.",
    }
