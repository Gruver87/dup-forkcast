"""Health checks for a Forkcast workspace."""
from __future__ import annotations

import os
from typing import Any, Dict, List

from . import __version__, accel
from .determinism import check_determinism
from .engine import run_score
from .ignore import load_forkcastignore, merge_ignores
from .lang import ForkError, load_catalog, validate_catalog
from .morph import scan
from .seal import verify_seal


def doctor(root: str = ".", catalog: str | None = None, *, ci: bool = False) -> Dict[str, Any]:
    root = os.path.abspath(root)
    checks: List[Dict[str, Any]] = []
    tips: List[str] = []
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
    if not accel_info.get("ok"):
        tips.append("Optional: build Rust accel with .\\scripts\\build_native.ps1 for faster morph scans.")
    else:
        native_ver = str(accel_info.get("version") or "")
        if native_ver and native_ver not in ("?", __version__) and native_ver != __version__:
            tips.append(
                f"forkcast-native {native_ver} != dup-forkcast {__version__}; "
                f"prefer `pip install 'dup-forkcast[native]=={__version__}'` "
                f"or `pip install forkcast-native=={__version__}`."
            )

    try:
        cat, path = load_catalog(root, catalog)
        validation = validate_catalog(cat, strict=ci)
        add(
            "catalog",
            validation["ok"],
            f"{cat.name} v{cat.catalog_version} ({len(cat.forks)} forks)",
            path=path,
            sources=list(cat.sources),
            errors=validation.get("errors"),
            warnings=validation.get("warnings"),
            codes=validation.get("codes"),
        )
        if not validation["ok"]:
            tips.extend(f"Fix catalog: {e}" for e in (validation.get("errors") or []))
        for w in validation.get("warnings") or []:
            tips.append(f"Catalog warning: {w}")
        scoped = sum(1 for f in cat.forks if f.scope)
        if scoped == 0 and len(cat.forks) > 1:
            tips.append("Add fork `scope: [\"src/**\"]` to limit rules to a subtree (avoids false positives).")
        if any(not f.claim for f in cat.forks):
            tips.append("Set `claim:` on every fork so scores stay interpretable.")
    except ForkError as exc:
        add("catalog", False, str(exc))
        return {
            "ok": False, "root": root, "checks": checks, "tips": [str(exc)], "ci": ci,
            "note": "Doctor reports workspace health — not audit PASS.",
        }

    ignore_file = load_forkcastignore(root)
    patterns = merge_ignores(root, cat.setting("ignore") if isinstance(cat.setting("ignore"), list) else None)
    add(
        "ignore",
        True,
        f"{len(patterns)} patterns ({len(ignore_file)} from .forkcastignore)",
        has_forkcastignore=bool(ignore_file),
    )
    if not ignore_file:
        tips.append("Add `.forkcastignore` to exclude vendor/generated noise from morphometry.")

    try:
        morph = scan(root, ignore=patterns, exclude_globs=patterns)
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
            catalog_hash=(result.get("catalog_provenance") or {}).get("catalog_hash"),
            fileset_hash=result.get("fileset_hash"),
        )
        if result.get("expired"):
            tips.append(
                f"Expired unrealized forks: {', '.join(result['expired'])} — "
                "extend horizon, realize, or drop them; use `rank --strict` in CI."
            )
        if result.get("contested"):
            tips.append("Leadership contested (spread < contested_at) — futures are neck-and-neck.")
    except Exception as exc:  # noqa: BLE001
        add("rank", False, str(exc))

    seal_path = os.path.join(root, ".forkcast", "seal.json")
    if os.path.isfile(seal_path):
        import json
        with open(seal_path, encoding="utf-8") as fh:
            payload = json.load(fh)
        add("seal", verify_seal(payload), seal_path, leader=payload.get("leader"),
            catalog_hash=payload.get("catalog_hash"))
        if not verify_seal(payload):
            tips.append("Seal digest broken — re-run `forkcast rank` to rewrite.")
    else:
        add("seal", True, "no seal yet (run rank)")
        tips.append("Run `forkcast rank` once to create a baseline seal for drift gates.")

    hist = os.path.join(root, ".forkcast", "history")
    n_hist = 0
    if os.path.isdir(hist):
        n_hist = len([n for n in os.listdir(hist) if n.endswith(".json")])
    add("history", True, f"{n_hist} archived seals")
    if n_hist:
        tips.append(
            "Gate CI with `forkcast drift --since <seal_prefix> --fail-on 15` "
            "(exits non-zero when score delta exceeds threshold)."
        )

    add(
        "serve",
        True,
        "default bind 127.0.0.1; use --token when exposing API",
        bind_policy="127.0.0.1 by default; require --token for non-localhost",
    )
    tips.append(
        "`forkcast serve` binds 127.0.0.1; pass `--token SECRET` to gate /api/* "
        "(Authorization: Bearer). Non-localhost without a token prints a warning."
    )
    tips.append("`forkcast validate --strict` fails on semantic catalog warnings.")
    tips.append(
        "Install / upgrade: Windows "
        "`irm https://raw.githubusercontent.com/Gruver87/dup-forkcast/main/scripts/install.ps1 | iex` · "
        "Linux `curl -fsSL …/scripts/install.sh | bash` · check `forkcast update`."
    )
    tips.append("Batch many repos: `forkcast batch --file repos.txt` or `forkcast batch owner/a owner/b`.")

    if ci:
        det = check_determinism(root, catalog=catalog)
        add("determinism", det["ok"], "canonical JSON stable across two runs" if det["ok"] else "NON-DETERMINISTIC")
        if not det["ok"]:
            tips.append("Determinism failed — fix scanner/catalog before trusting CI drift gates.")
        tips.append("CI mode: validate --strict + determinism + provenance fields required.")

    seen = set()
    uniq_tips = []
    for t in tips:
        if t not in seen:
            seen.add(t)
            uniq_tips.append(t)

    return {
        "ok": ok,
        "root": root,
        "version": __version__,
        "ci": ci,
        "checks": checks,
        "tips": uniq_tips,
        "note": "Doctor reports workspace health — not audit PASS.",
    }
