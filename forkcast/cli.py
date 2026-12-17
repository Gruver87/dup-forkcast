"""CLI: python -m forkcast <command>"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Optional, Sequence

from . import __version__
from .drift import drift, format_drift, gate_drift, resolve_seal
from .engine import run_score, today_iso
from .lang import ForkError, load_catalog, parse, validate_catalog
from . import accel
from .morph import Morph, scan
from .remote import RemoteError, fetch_github, parse_github_ref, repo_info, resolve_repo_root
from .report import as_json, html_report, markdown, sarif, terminal
from .seal import seal_allows_remote_catalog, seal_payload, verify_seal


def _seal_path(root: str) -> str:
    return os.path.join(root, ".forkcast", "seal.json")


def _prepare_root(args: argparse.Namespace) -> Optional[dict]:
    """Resolve --repo into a local cache path; keep --catalog relative to original root."""
    repo = getattr(args, "repo", None)
    if not repo:
        return None
    origin = os.path.abspath(getattr(args, "root", ".") or ".")
    # Absolute catalog stays; relative catalog resolved against origin workspace
    if getattr(args, "catalog", None) and not os.path.isabs(args.catalog):
        cand = os.path.join(origin, args.catalog)
        if os.path.exists(cand):
            args.catalog = cand
        elif os.path.exists(os.path.join(origin, "forks.forkcast")) and args.catalog in (
            None, "forks.forkcast",
        ):
            pass
        else:
            # leave as-is — remote tree may carry its own catalog
            pass
    # If user did not pass --catalog, prefer local catalog when scoring a remote tree
    if not getattr(args, "catalog", None):
        for name in ("forks.forkcast", "catalog.forkcast", "forks"):
            local = os.path.join(origin, name)
            if os.path.exists(local):
                args.catalog = local
                break
    path, meta = resolve_repo_root(
        repo,
        root=origin,
        ref=getattr(args, "ref", None),
        force=bool(getattr(args, "refresh", False)),
    )
    args.root = path
    return meta


def _archive_seal(root: str, seal: dict) -> None:
    hist = os.path.join(root, ".forkcast", "history")
    os.makedirs(hist, exist_ok=True)
    day = seal.get("day") or today_iso()
    digest = (seal.get("seal") or "noseal")[:12]
    path = os.path.join(hist, f"{day}-{digest}.json")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(as_json(seal) + "\n")

STARTER = '''catalog "{name}"

# Competing futures for this repository.
# Scores measure resemblance — not readiness or audit PASS.

fork stdlib_core {{
    horizon: "2027-12-31"
    weight: 1.2
    owner: "architecture"
    claim: "Core stays dependency-free and presentation-free"
    require_present: ["{pkg}/**/*.py"]
    require_absent: ["vendor/**", "third_party/**"]
    forbid_edge: {{ from: ["{pkg}/morph.py", "{pkg}/engine.py", "{pkg}/lang.py"], to: ["{pkg}/cli.py", "{pkg}/report.py"] }}
    prefer_symbol: ["scan", "score", "parse"]
    avoid_symbol: ["requests", "numpy"]
    realize_at: 70
}}

fork batteries_included {{
    horizon: "2027-06-01"
    weight: 0.9
    owner: "product"
    claim: "Ship with rich third-party integrations early"
    require_present: ["integrations/**", "plugins/**"]
    require_absent: []
    prefer_symbol: ["Plugin", "Integration"]
    avoid_symbol: []
    realize_at: 65
}}
'''


def cmd_init(args: argparse.Namespace) -> int:
    root = os.path.abspath(args.root)
    path = os.path.join(root, args.out or "forks.forkcast")
    if os.path.exists(path) and not args.force:
        print(f"exists: {path} (use --force)")
        return 2
    name = args.name or os.path.basename(root)
    pkg = args.package or "src"
    os.makedirs(os.path.dirname(path) or root, exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(STARTER.format(name=name, pkg=pkg))
    os.makedirs(os.path.join(root, ".forkcast"), exist_ok=True)
    print(f"wrote {path}")
    print("next: python -m forkcast rank")
    return 0


def cmd_rank(args: argparse.Namespace) -> int:
    remote_meta = _prepare_root(args)
    root = os.path.abspath(args.root)
    morph = None
    if args.freeze:
        fpath = args.freeze if os.path.isabs(args.freeze) else os.path.join(root, args.freeze)
        with open(fpath, "r", encoding="utf-8") as fh:
            morph = Morph.from_freeze(json.load(fh))
    explain = bool(getattr(args, "explain_json", False) or args.format in ("explain-json", "brief"))
    allow_remote = bool(getattr(args, "allow_remote_catalog", False))
    result = run_score(
        root, catalog=args.catalog, today=args.today, morph=morph, explain=explain,
        remote=remote_meta, allow_remote_catalog=allow_remote,
    )
    if remote_meta:
        result["remote"] = remote_meta
    if not seal_allows_remote_catalog(result, allow_remote) and not args.dry_run:
        print("refusing to seal: catalog resolved from remote cache — pass --allow-remote-catalog")
        return 2
    rationale = getattr(args, "note", None) or ""
    seal = seal_payload(result, rationale=rationale)
    if not args.dry_run:
        os.makedirs(os.path.join(root, ".forkcast"), exist_ok=True)
        with open(_seal_path(root), "w", encoding="utf-8") as fh:
            fh.write(as_json(seal) + "\n")
        _archive_seal(root, seal)

    if args.format == "brief":
        from .brief import brief_explain
        brief = brief_explain(result)
        text = brief["text"]
        if args.out:
            out = args.out if os.path.isabs(args.out) else os.path.join(root, args.out)
            os.makedirs(os.path.dirname(out) or root, exist_ok=True)
            with open(out, "w", encoding="utf-8") as fh:
                fh.write(text if text.endswith("\n") else text + "\n")
            print(f"wrote {out}")
        else:
            print(text, end="")
        if args.strict:
            if not result.get("forks") or result.get("expired"):
                return 1
        return 0

    if args.format in ("json", "explain-json") or explain:
        payload = dict(result)
        payload["seal"] = seal
        if args.format == "explain-json" or explain:
            payload["explain"] = True
            payload["forks"] = [
                {
                    "id": f["id"],
                    "score": f["score"],
                    "weighted": f["weighted"],
                    "status": f["status"],
                    "scope": f.get("scope") or ["**"],
                    "contributions": f.get("contributions") or [
                        {
                            "rule_id": e.get("rule_id", e["kind"]),
                            "kind": e["kind"],
                            "weight": e.get("weight", 0),
                            "matched": e.get("matched", e["ok"]),
                            "delta": e["delta"],
                            "evidence": e["detail"],
                        }
                        for e in f.get("evidence") or []
                    ],
                }
                for f in result.get("forks") or []
            ]
        text = as_json(payload)
    elif args.format == "md":
        text = markdown(result)
    elif args.format == "html":
        text = html_report(result, seal)
    elif args.format == "sarif":
        text = sarif(result)
    else:
        text = terminal(result, limit_evidence=args.evidence)

    if args.out:
        out = args.out if os.path.isabs(args.out) else os.path.join(root, args.out)
        os.makedirs(os.path.dirname(out) or root, exist_ok=True)
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(text if text.endswith("\n") else text + "\n")
        if args.format != "text":
            print(f"wrote {out}")
    else:
        print(text)

    if args.strict:
        if not result.get("forks"):
            return 1
        if result.get("expired"):
            return 1
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    root = os.path.abspath(args.root)
    cat, path = load_catalog(root, args.catalog)
    if cat.fork(args.id) is not None:
        print(f"fork already exists: {args.id}")
        return 2
    if os.path.isdir(path):
        target = os.path.join(path, f"{args.id}.forkcast")
        header = f'catalog "{cat.name}"\n\n'
    else:
        target = path
        header = ""
    present = [p.strip() for p in (args.present or "").split(",") if p.strip()]
    absent = [p.strip() for p in (args.absent or "").split(",") if p.strip()]
    prefer = [p.strip() for p in (args.prefer or "").split(",") if p.strip()]
    block = [
        f"fork {args.id} {{",
        f'    horizon: "{args.horizon or "2099-01-01"}"',
        f"    weight: {args.weight}",
        f'    owner: "{args.owner}"',
        f'    claim: "{args.claim}"',
        f"    require_present: {json.dumps(present)}",
        f"    require_absent: {json.dumps(absent)}",
        f"    prefer_symbol: {json.dumps(prefer)}",
        f"    avoid_symbol: []",
        f"    realize_at: {args.realize_at}",
        "}\n",
    ]
    text = header + "\n".join(block)
    # validate before write
    if header:
        parse(text, target)
    else:
        with open(target, "r", encoding="utf-8") as fh:
            combined = fh.read() + "\n" + "\n".join(block)
        parse(combined, target)
        text = "\n".join(block)
        with open(target, "a", encoding="utf-8") as fh:
            fh.write("\n" + text)
        print(f"appended {args.id} -> {target}")
        return 0
    with open(target, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"wrote {args.id} -> {target}")
    return 0


def cmd_drift(args: argparse.Namespace) -> int:
    root = os.path.abspath(args.root)
    current = run_score(root, catalog=args.catalog, today=args.today)
    previous = None
    prev_path = None
    if getattr(args, "since", None):
        try:
            prev_path, previous = resolve_seal(root, args.since)
        except FileNotFoundError as exc:
            print(str(exc))
            return 2
    else:
        prev_path = args.against
        if not prev_path:
            prev_path = _seal_path(root)
        elif not os.path.isabs(prev_path):
            prev_path = os.path.join(root, prev_path)
        if not os.path.isfile(prev_path):
            print("no previous seal — run `forkcast rank` once first")
            return 2
        with open(prev_path, "r", encoding="utf-8") as fh:
            previous = json.load(fh)
    if isinstance(previous, dict):
        previous = dict(previous)
        previous["_resolved_from"] = prev_path
    d = drift(current, previous)
    d["against"] = prev_path
    if args.format == "json":
        print(as_json(d))
    else:
        print(format_drift(d))
        if prev_path:
            print(f"against   {prev_path}")
        base = d.get("baseline") or {}
        print(
            f"baseline  seal={(base.get('seal') or '')[:12]}  "
            f"catalog_hash={base.get('catalog_hash')}  "
            f"catalog_changed={d.get('catalog_changed')}"
        )
    fail_on = getattr(args, "fail_on", None)
    gate_ok, reason = gate_drift(
        d,
        fail_on=fail_on,
        fail_on_leader=bool(args.strict) or bool(getattr(args, "fail_on_leader", False)),
        fail_on_contested=bool(getattr(args, "fail_on_contested", False)),
        fail_on_catalog_change=bool(getattr(args, "fail_on_catalog_change", False)),
    )
    if not gate_ok:
        print(f"GATE FAIL  {reason}")
        return 1
    if args.strict and d.get("leader_changed"):
        return 1
    return 0


def cmd_show(args: argparse.Namespace) -> int:
    root = os.path.abspath(args.root)
    cat, path = load_catalog(root, args.catalog)
    result = run_score(root, catalog=args.catalog, today=args.today)
    fork = next((f for f in result["forks"] if f["id"] == args.fork), None)
    if fork is None:
        print(f"unknown fork: {args.fork}")
        print("known:", ", ".join(f.id for f in cat.forks))
        return 2
    print(as_json(fork))
    print(f"# catalog {path}")
    return 0


def cmd_bench(args: argparse.Namespace) -> int:
    """Compare Python vs Rust morph scan timings."""
    import time
    from .morph import _scan_python, IGNORE_DIRS

    root = os.path.abspath(args.root)
    cat, _ = load_catalog(root, args.catalog)
    ignore = cat.setting("ignore")
    if isinstance(ignore, str):
        ignore_dirs = set(IGNORE_DIRS) | {p.strip() for p in ignore.split(",") if p.strip()}
    elif isinstance(ignore, list):
        ignore_dirs = set(IGNORE_DIRS) | set(ignore)
    else:
        ignore_dirs = set(IGNORE_DIRS)

    rounds = max(1, args.rounds)
    # warm
    _scan_python(root, ignore_dirs)
    t0 = time.perf_counter()
    for _ in range(rounds):
        py = _scan_python(root, ignore_dirs)
    py_ms = (time.perf_counter() - t0) * 1000 / rounds

    info = accel.probe()
    rust_ms = None
    rust_files = None
    if info.get("ok"):
        # warm native
        scan(root, ignore=ignore_dirs)
        t1 = time.perf_counter()
        for _ in range(rounds):
            rs = scan(root, ignore=ignore_dirs)
        rust_ms = (time.perf_counter() - t1) * 1000 / rounds
        rust_files = len(rs.paths)

    payload = {
        "root": root,
        "rounds": rounds,
        "python_ms": round(py_ms, 3),
        "python_files": len(py.paths),
        "rust_available": bool(info.get("ok")),
        "rust_version": info.get("version"),
        "rust_ms": None if rust_ms is None else round(rust_ms, 3),
        "rust_files": rust_files,
        "speedup": None if not rust_ms else round(py_ms / rust_ms, 2),
        "note": "Benchmarks morph scan only (tree walk + AST enrich). Not an audit PASS.",
    }
    if args.format == "json":
        print(as_json(payload))
    else:
        print(f"BENCH     rounds={rounds}  root={root}")
        print(f"python    {payload['python_ms']:.3f} ms  files={payload['python_files']}")
        if payload["rust_available"]:
            print(f"rust      {payload['rust_ms']:.3f} ms  files={payload['rust_files']}  "
                  f"speedup={payload['speedup']}x  ver={payload['rust_version']}")
        else:
            print(f"rust      unavailable ({info.get('error')})")
        print(payload["note"])
    return 0


def cmd_freeze(args: argparse.Namespace) -> int:
    """Freeze morphometry snapshot for offline / regression scoring."""
    root = os.path.abspath(args.root)
    cat, _ = load_catalog(root, args.catalog)
    ignore = cat.setting("ignore")
    if isinstance(ignore, str):
        ignore = [p.strip() for p in ignore.split(",") if p.strip()]
    elif not isinstance(ignore, list):
        ignore = None
    morph = scan(root, ignore=ignore)
    payload = morph.to_freeze(with_texts=bool(args.with_texts))
    payload["day"] = args.today or today_iso()
    payload["catalog"] = cat.name
    out = args.out or os.path.join(root, ".forkcast", "morph-freeze.json")
    if not os.path.isabs(out):
        out = os.path.join(root, out)
    os.makedirs(os.path.dirname(out) or root, exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(as_json(payload) + "\n")
    print(f"froze morph sha={payload['sha']} files={payload['stats']['files']} "
          f"texts={'yes' if args.with_texts else 'no'} -> {out}")
    return 0


def cmd_history(args: argparse.Namespace) -> int:
    root = os.path.abspath(args.root)
    hist = os.path.join(root, ".forkcast", "history")
    if not os.path.isdir(hist):
        print("no history — run `forkcast rank` first")
        return 2
    files = sorted(
        (name for name in os.listdir(hist) if name.endswith(".json")),
        reverse=True,
    )[: max(1, args.limit)]
    rows = []
    for name in files:
        path = os.path.join(hist, name)
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        rows.append({
            "file": name,
            "day": payload.get("day"),
            "leader": payload.get("leader"),
            "spread": payload.get("spread"),
            "contested": payload.get("contested"),
            "morph_sha": payload.get("morph_sha"),
            "seal_ok": verify_seal(payload),
        })
    if args.format == "json":
        print(as_json({"history": rows}))
    else:
        print(f"HISTORY  ({len(rows)} seals)")
        print(f"  {'day':<12}{'leader':<22}{'spread':>8}  contested  seal  morph")
        for r in rows:
            print(
                f"  {str(r['day'] or ''):<12}{str(r['leader'] or '—'):<22}"
                f"{float(r['spread'] or 0):>8.1f}  "
                f"{'yes' if r['contested'] else 'no':<9}  "
                f"{'OK' if r['seal_ok'] else 'BAD':<4}  {r['morph_sha']}"
            )
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    root = os.path.abspath(args.root)
    if getattr(args, "determinism", False):
        from .determinism import check_all_fixtures, check_determinism

        if getattr(args, "fixtures", False):
            report = check_all_fixtures()
            if args.format == "json":
                print(as_json(report))
            else:
                print(f"DETERMINISM fixtures={report['count']}  "
                      f"{'OK' if report['ok'] else 'FAIL'}")
                for row in report.get("fixtures") or []:
                    print(f"  [{'ok' if row['ok'] else '!!'}] {row['fixture']:<20} "
                          f"leader={row.get('leader')}")
                print(report.get("note") or "")
            return 0 if report["ok"] else 1
        report = check_determinism(root, catalog=args.catalog)
        if args.format == "json":
            print(as_json(report))
        else:
            print(f"DETERMINISM  {'OK' if report['ok'] else 'FAIL'}  "
                  f"leader={report.get('leader')}  catalog={report.get('catalog')}")
            print(report.get("note") or "")
        return 0 if report["ok"] else 1

    path = args.seal
    if not os.path.isabs(path):
        path = os.path.join(root, path)
    if not os.path.isfile(path):
        path = os.path.join(root, ".forkcast", "seal.json")
    if not os.path.isfile(path):
        print("no seal found")
        return 2
    with open(path, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    ok = verify_seal(payload)
    print(f"seal {'OK' if ok else 'BROKEN'}  catalog={payload.get('catalog')}  "
          f"leader={payload.get('leader')}  day={payload.get('day')}  "
          f"catalog_hash={payload.get('catalog_hash')}")
    return 0 if ok else 1


def cmd_explain(args: argparse.Namespace) -> int:
    text = """Forkcast scores competing design futures against repository morphometry.

Clauses
  scope             optional globs limiting where this fork's rules apply (default **)
  require_present   paths/globs that must exist for this future
  require_absent    negative space — must stay empty
  forbid_edge       import edges that must not appear (from/to globs)
  require_edge      import edges that must exist
  prefer_path       soft path presence
  prefer_symbol     symbols the future wants to see
  avoid_symbol      symbols that contradict the future
  text_absent       regex must not appear in scoped files
  text_present      regex must appear in scoped files
  min_matches / max_matches   path-count gates
  horizon           ISO date; unrealized past horizon => status expired
  realize_at        score threshold for status emerging
  weight            multiplies score for ranking

Catalog
  catalog_version 1
  setting ignore = ["examples", "tests"]
  setting contested_at = 5
  A `forks/` directory of *.forkcast files merges into one catalog.
  `forkcast validate` type-checks the catalog before CI.

Attribution
  rank --format explain-json   per-clause contributions (rule_id, weight, matched)
  /api/rank?explain=1          same structure from the dashboard API

Drift gates
  drift --since <seal_prefix|path> --fail-on <max_abs_delta>
  Exits non-zero when score delta exceeds the threshold (CI control).

Serve
  Default bind 127.0.0.1. Pass --token SECRET to gate /api/* with Bearer auth.
  Dashboard can Rank GitHub via POST /api/remote {{"repo":"owner/name"}}.

GitHub (network)
  forkcast --repo owner/repo rank
  forkcast github fetch|info|rank owner/repo[@ref]
  Cache: .forkcast/remotes/  Auth: FORKCAST_GITHUB_TOKEN or GITHUB_TOKEN
  Only github.com hosts are accepted (SSRF-safe).

Install
  Windows: irm https://raw.githubusercontent.com/Gruver87/dup-forkcast/main/scripts/install.ps1 | iex
  Linux:   curl -fsSL https://raw.githubusercontent.com/Gruver87/dup-forkcast/main/scripts/install.sh | bash
  Or: pip install from GitHub Release wheel / git+https://github.com/Gruver87/dup-forkcast.git
  Check: forkcast update

Commands: init | add | rank | freeze | bench | drift | history | doctor | pack |
          watch | serve | github | compare | batch | update | show | verify |
          validate | mcp | explain | selftest

Optional Rust accel: .\\scripts\\build_native.ps1
Python fallback always works without Rust.

Statuses: emerging | contending | fading | expired

Honesty: a high score means resemblance to a declared future, not PASS / audit.
"""
    print(text)
    return 0


def cmd_validate(args: argparse.Namespace) -> int:
    root = os.path.abspath(args.root)
    cat, path = load_catalog(root, args.catalog)
    report = validate_catalog(cat, strict=bool(getattr(args, "strict", False)))
    report["path"] = path
    if args.format == "json":
        print(as_json(report))
    else:
        print(f"VALIDATE  catalog={report['catalog']}  v{report['catalog_version']}  "
              f"forks={report['forks']}  {'OK' if report['ok'] else 'FAIL'}"
              f"{'  strict' if report.get('strict') else ''}")
        for err in report.get("errors") or []:
            print(f"  !! {err}")
        for warn in report.get("warnings") or []:
            print(f"  .. {warn}")
        if report.get("codes"):
            print(f"  codes: {', '.join(report['codes'])}")
        print(report.get("note") or "")
    return 0 if report["ok"] else 1


def cmd_doctor(args: argparse.Namespace) -> int:
    from .doctor import doctor

    remote_meta = _prepare_root(args)
    report = doctor(
        os.path.abspath(args.root), args.catalog, ci=bool(getattr(args, "ci", False)),
    )
    if remote_meta:
        report["remote"] = remote_meta
    if args.format == "json":
        print(as_json(report))
    else:
        mode = " CI" if report.get("ci") else ""
        print(f"DOCTOR{mode}  root={report['root']}  version={report['version']}  "
              f"{'OK' if report['ok'] else 'ISSUES'}")
        for c in report["checks"]:
            mark = "ok" if c["ok"] else "!!"
            print(f"  [{mark}] {c['name']:<12} {c['detail']}")
        tips = report.get("tips") or []
        if tips:
            print("TIPS")
            for tip in tips[:10]:
                print(f"  - {tip}")
        print(report.get("note") or "")
    return 0 if report["ok"] else 1


def cmd_pack(args: argparse.Namespace) -> int:
    from .pack import pack_bundle

    out = pack_bundle(
        os.path.abspath(args.root), args.out, catalog=args.catalog,
        pr_md=bool(getattr(args, "pr_comment", False)),
    )
    print(f"packed {out}")
    return 0


def cmd_diff_catalog(args: argparse.Namespace) -> int:
    from .diff_catalog import diff_catalog

    report = diff_catalog(
        os.path.abspath(args.root),
        catalog_a=args.left or args.catalog,
        catalog_b=args.right,
        today=args.today,
    )
    if args.format == "json":
        print(as_json(report))
    else:
        print(f"DIFF-CATALOG  morph={report.get('morph_sha')}")
        print(f"left   {report['left']['catalog']}  leader={report['left']['leader']}  "
              f"hash={report['left']['catalog_hash']}")
        print(f"right  {report['right']['catalog']}  leader={report['right']['leader']}  "
              f"hash={report['right']['catalog_hash']}")
        print(f"  {'fork':<22}{'left':>7}{'right':>7}{'delta':>8}")
        for row in report["forks"]:
            ls = "—" if row["left_score"] is None else f"{row['left_score']:.1f}"
            rs = "—" if row["right_score"] is None else f"{row['right_score']:.1f}"
            d = "—" if row["delta"] is None else f"{row['delta']:+.1f}"
            print(f"  {row['id']:<22}{ls:>7}{rs:>7}{d:>8}")
        print(report.get("note") or "")
    return 0


def cmd_parity(args: argparse.Namespace) -> int:
    from .parity import check_accel_parity

    report = check_accel_parity(os.path.abspath(args.root), catalog=args.catalog)
    if args.format == "json":
        print(as_json(report))
    else:
        if report.get("skipped"):
            print(f"PARITY  SKIP  {report.get('reason')}")
        else:
            print(f"PARITY  {'OK' if report['ok'] else 'FAIL'}  "
                  f"py={report.get('python_leader')} rust={report.get('rust_leader')}")
            for m in report.get("mismatches") or []:
                print(f"  !! {m['id']}: python={m['python']} rust={m['rust']}")
        print(report.get("note") or "")
    return 0 if report.get("ok") else 1


def cmd_brief(args: argparse.Namespace) -> int:
    from .brief import brief_explain, pr_comment

    root = os.path.abspath(args.root)
    result = run_score(root, catalog=args.catalog, today=args.today, explain=True)
    prev = None
    if getattr(args, "since", None):
        _path, prev = resolve_seal(root, args.since)
    if getattr(args, "pr", False):
        text = pr_comment(result, prev)
    else:
        text = brief_explain(result, prev)["text"]
    print(text, end="" if text.endswith("\n") else "\n")
    return 0


def cmd_watch(args: argparse.Namespace) -> int:
    import time

    root = os.path.abspath(args.root)
    seconds = max(1, int(args.seconds))
    print(f"watching {root} every {seconds}s  Ctrl+C to stop")
    try:
        while True:
            code = cmd_rank(argparse.Namespace(
                root=root, catalog=args.catalog, today=args.today,
                format="text", out=None, evidence=3, dry_run=False,
                freeze=None, strict=False, explain_json=False,
            ))
            if args.strict and code != 0:
                return code
            time.sleep(seconds)
    except KeyboardInterrupt:
        print("\nstopped")
        return 0


def cmd_serve(args: argparse.Namespace) -> int:
    from .dashboard import serve

    serve(
        root=os.path.abspath(args.root),
        catalog=args.catalog,
        host=args.host,
        port=int(args.port),
        token=getattr(args, "token", None) or None,
    )
    return 0


def cmd_github(args: argparse.Namespace) -> int:
    """Fetch / inspect / rank a GitHub repository over the network."""
    action = args.github_cmd
    spec = args.repo_spec
    if action == "parse":
        print(as_json(parse_github_ref(spec, default_ref=args.ref or "HEAD").to_dict()))
        return 0
    if action == "info":
        gh = parse_github_ref(spec, default_ref=args.ref or "HEAD")
        print(as_json(repo_info(gh)))
        return 0
    if action == "fetch":
        meta = fetch_github(
            spec, ref=args.ref, force=bool(args.refresh), method=args.method or "auto",
        )
        if args.format == "json":
            print(as_json(meta))
        else:
            print(
                f"FETCH  {meta['ref']['slug']}@{meta['ref']['ref']}  "
                f"method={meta['method']}  cached={meta.get('cached')}  "
                f"-> {meta['path']}"
            )
            print(meta.get("note") or "")
        return 0
    # rank (default)
    args.repo = spec
    args.refresh = bool(args.refresh)
    if not getattr(args, "format", None):
        args.format = "text"
    for key, default in (
        ("out", None), ("evidence", 4), ("dry_run", False), ("freeze", None),
        ("explain_json", False), ("strict", False),
    ):
        if not hasattr(args, key):
            setattr(args, key, default)
    return cmd_rank(args)


def cmd_update(args: argparse.Namespace) -> int:
    from .update import check_update

    report = check_update()
    if args.format == "json":
        print(as_json(report))
        return 0 if report.get("ok") else 2
    if not report.get("ok"):
        print(f"UPDATE  current={report.get('current')}  error={report.get('error')}")
        return 2
    flag = "NEWER AVAILABLE" if report.get("newer") else "up to date"
    print(f"UPDATE  current={report['current']}  latest={report.get('latest_tag')}  ({flag})")
    if report.get("html_url"):
        print(f"release  {report['html_url']}")
    print("Windows:", report.get("install_windows"))
    print("Linux:  ", report.get("install_linux"))
    if report.get("wheels"):
        print(f"wheels  {len(report['wheels'])} on latest release")
        for w in report["wheels"][:6]:
            print(f"  - {w.get('name')}")
    print(report.get("note") or "")
    return 0


def cmd_batch(args: argparse.Namespace) -> int:
    from .batch import batch_rank, load_target_list

    targets: list[str] = []
    if args.file:
        targets.extend(load_target_list(args.file))
    if args.repos:
        targets.extend(args.repos)
    if not targets:
        print("pass --file repos.txt and/or repo specs")
        return 2
    report = batch_rank(
        targets,
        catalog=args.catalog,
        root=os.path.abspath(args.root),
        ref=args.ref,
        refresh=bool(args.refresh),
    )
    if args.format == "json":
        print(as_json(report))
    else:
        print(f"BATCH  {report['count']} ok  {len(report.get('errors') or [])} errors")
        print(f"  {'target':<36}{'leader':<22}{'score':>7}  files")
        for row in report["rows"]:
            print(
                f"  {str(row['label'])[:36]:<36}{str(row['leader'] or '—'):<22}"
                f"{float(row.get('top_score') or 0):>7.1f}  {row.get('files')}"
            )
        for err in report.get("errors") or []:
            print(f"  !! {err['target']}: {err['error']}")
        print(report.get("note") or "")
    return 1 if report.get("errors") else 0


def cmd_compare(args: argparse.Namespace) -> int:
    """Compare local (or left remote) vs right GitHub tree with the same catalog."""
    from .compare import compare_scores

    origin = os.path.abspath(args.root)
    catalog = args.catalog
    if catalog and not os.path.isabs(catalog):
        catalog = os.path.join(origin, catalog)

    if args.left:
        left_path, left_meta = resolve_repo_root(
            args.left, root=origin, ref=args.left_ref or args.ref,
            force=bool(args.refresh),
        )
        left = run_score(left_path, catalog=catalog or _local_catalog_path(origin), explain=True)
        if left_meta:
            left["remote"] = left_meta
        left_label = args.left
    else:
        left = run_score(origin, catalog=catalog, explain=True)
        left_label = "local"

    right_path, right_meta = resolve_repo_root(
        args.right, root=origin, ref=args.right_ref or args.ref,
        force=bool(args.refresh),
    )
    right = run_score(
        right_path,
        catalog=catalog or _local_catalog_path(origin),
        explain=True,
    )
    if right_meta:
        right["remote"] = right_meta
    cmp = compare_scores(left, right, left_label=left_label, right_label=args.right)
    if args.format == "json":
        print(as_json(cmp))
    else:
        print(f"COMPARE  {cmp['left']['label']} vs {cmp['right']['label']}")
        print(f"leaders  {cmp['left']['leader']} vs {cmp['right']['leader']}"
              + ("  (same)" if cmp["leader_same"] else "  (differ)"))
        print(f"  {'fork':<22}{'left':>7}{'right':>7}{'delta':>8}  prefer")
        for row in cmp["forks"]:
            ls = "—" if row["left_score"] is None else f"{row['left_score']:.1f}"
            rs = "—" if row["right_score"] is None else f"{row['right_score']:.1f}"
            if row["delta"] is None:
                d = "—"
            else:
                d = f"{row['delta']:+.1f}"
            print(f"  {row['id']:<22}{ls:>7}{rs:>7}{d:>8}  {row['prefer'] or '—'}")
        print(cmp.get("note") or "")
    return 0


def _local_catalog_path(origin: str) -> Optional[str]:
    for name in ("forks.forkcast", "catalog.forkcast", "forks"):
        path = os.path.join(origin, name)
        if os.path.exists(path):
            return path
    return None


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="forkcast",
        description="Forkcast — rank competing design futures by repository morphometry.",
    )
    p.add_argument("--version", action="version", version=f"forkcast {__version__}")
    p.add_argument("--root", default=".", help="project root (local workspace)")
    p.add_argument("--catalog", default=None, help="path to .forkcast catalog or directory")
    p.add_argument("--today", default=None, help="override date YYYY-MM-DD")
    p.add_argument(
        "--repo", default=None,
        help="GitHub repo owner/repo or URL — fetch over network, then run on the cache",
    )
    p.add_argument("--ref", default=None, help="git ref/branch/tag for --repo (default: repo default branch)")
    p.add_argument("--refresh", action="store_true", help="re-fetch --repo even if cached")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("init", help="write a starter catalog")
    s.add_argument("--name", default=None)
    s.add_argument("--package", default="forkcast")
    s.add_argument("--out", default="forks.forkcast")
    s.add_argument("--force", action="store_true")
    s.set_defaults(func=cmd_init)

    s = sub.add_parser("add", help="append a fork to the catalog")
    s.add_argument("--id", required=True)
    s.add_argument("--claim", default="")
    s.add_argument("--horizon", default="2099-01-01")
    s.add_argument("--weight", type=float, default=1.0)
    s.add_argument("--realize-at", dest="realize_at", type=float, default=70.0)
    s.add_argument("--owner", default="unassigned")
    s.add_argument("--present", default="", help="comma-separated globs")
    s.add_argument("--absent", default="", help="comma-separated globs")
    s.add_argument("--prefer", default="", help="comma-separated symbols")
    s.set_defaults(func=cmd_add)

    s = sub.add_parser("rank", help="score and rank all forks")
    s.add_argument(
        "--format",
        choices=("text", "json", "md", "html", "sarif", "explain-json", "brief"),
        default="text",
    )
    s.add_argument("--out", default=None)
    s.add_argument("--evidence", type=int, default=4)
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--freeze", default=None, help="score against a frozen morph snapshot")
    s.add_argument("--explain-json", action="store_true",
                   help="emit per-clause contributions (same as --format explain-json)")
    s.add_argument("--note", default="", help="rationale stored on the seal")
    s.add_argument("--allow-remote-catalog", action="store_true",
                   help="allow sealing when catalog came from a remote cache tree")
    s.add_argument("--strict", action="store_true",
                   help="exit 1 if any fork is expired unrealized")
    s.set_defaults(func=cmd_rank)

    s = sub.add_parser("freeze", help="freeze morphometry snapshot")
    s.add_argument("--out", default=None)
    s.add_argument("--with-texts", action="store_true",
                   help="embed file texts (needed for text_* clauses offline)")
    s.set_defaults(func=cmd_freeze)

    s = sub.add_parser("bench", help="benchmark python vs rust morph scan")
    s.add_argument("--rounds", type=int, default=5)
    s.add_argument("--format", choices=("text", "json"), default="text")
    s.set_defaults(func=cmd_bench)

    s = sub.add_parser("drift", help="compare current scores to a previous seal")
    s.add_argument("--against", default=None, help="previous seal path")
    s.add_argument("--since", default=None,
                   help="baseline seal id/prefix/path from .forkcast/history")
    s.add_argument("--fail-on", dest="fail_on", type=float, default=None,
                   help="exit 1 if max |score delta| exceeds this threshold")
    s.add_argument("--fail-on-leader", action="store_true",
                   help="exit 1 if leader changed")
    s.add_argument("--fail-on-contested", action="store_true",
                   help="exit 1 if current ranking is contested")
    s.add_argument("--fail-on-catalog-change", action="store_true",
                   help="exit 1 if catalog_hash differs from baseline")
    s.add_argument("--format", choices=("text", "json"), default="text")
    s.add_argument("--strict", action="store_true", help="exit 1 if leader changed")
    s.set_defaults(func=cmd_drift)

    s = sub.add_parser("history", help="list archived seals")
    s.add_argument("--limit", type=int, default=15)
    s.add_argument("--format", choices=("text", "json"), default="text")
    s.set_defaults(func=cmd_history)

    s = sub.add_parser("show", help="show one fork score as JSON")
    s.add_argument("fork")
    s.set_defaults(func=cmd_show)

    s = sub.add_parser("doctor", help="workspace health check")
    s.add_argument("--format", choices=("text", "json"), default="text")
    s.add_argument("--ci", action="store_true",
                   help="strict validate + determinism prerequisites")
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("pack", help="zip catalog + seals into a bundle")
    s.add_argument("--out", default="forkcast-bundle.zip")
    s.add_argument("--pr-comment", action="store_true",
                   help="include PR_COMMENT.md brief for CI bots")
    s.set_defaults(func=cmd_pack)

    s = sub.add_parser("watch", help="re-rank on an interval")
    s.add_argument("--seconds", type=int, default=10)
    s.add_argument("--strict", action="store_true")
    s.set_defaults(func=cmd_watch)

    s = sub.add_parser("serve", help="open local dashboard + JSON API")
    s.add_argument("--host", default="127.0.0.1",
                   help="bind address (default 127.0.0.1; non-localhost needs --token)")
    s.add_argument("--port", type=int, default=8766)
    s.add_argument("--token", default=None,
                   help="Bearer token required for /api/* (Authorization: Bearer …)")
    s.set_defaults(func=cmd_serve)

    s = sub.add_parser("verify", help="verify a seal or scoring determinism")
    s.add_argument("seal", nargs="?", default=".forkcast/seal.json")
    s.add_argument("--determinism", action="store_true",
                   help="run rank twice and compare canonical JSON")
    s.add_argument("--fixtures", action="store_true",
                   help="with --determinism: run golden fixtures")
    s.add_argument("--format", choices=("text", "json"), default="text")
    s.set_defaults(func=cmd_verify)

    s = sub.add_parser("validate", help="validate catalog shape / catalog_version")
    s.add_argument("--format", choices=("text", "json"), default="text")
    s.add_argument("--strict", action="store_true",
                   help="treat semantic warnings as errors")
    s.set_defaults(func=cmd_validate)

    s = sub.add_parser("brief", help="compact CI/PR explanation of current ranking")
    s.add_argument("--since", default=None, help="optional baseline seal for deltas")
    s.add_argument("--pr", action="store_true", help="emit markdown PR comment body")
    s.set_defaults(func=cmd_brief)

    d = sub.add_parser("diff-catalog", help="same tree, two catalogs — isolate catalog drift")
    d.add_argument("--left", default=None, help="left catalog (default: workspace catalog)")
    d.add_argument("--right", required=True, help="right catalog path")
    d.add_argument("--format", choices=("text", "json"), default="text")
    d.set_defaults(func=cmd_diff_catalog)

    s = sub.add_parser("parity", help="python vs rust accel score parity")
    s.add_argument("--format", choices=("text", "json"), default="text")
    s.set_defaults(func=cmd_parity)

    s = sub.add_parser("explain", help="explain the format")
    s.set_defaults(func=cmd_explain)

    g = sub.add_parser("github", help="fetch / rank a GitHub repository over the network")
    g.add_argument("github_cmd", nargs="?", default="rank",
                   choices=("rank", "fetch", "info", "parse"),
                   help="action (default: rank)")
    g.add_argument("repo_spec", help="owner/repo, owner/repo@ref, or https://github.com/…")
    g.add_argument("--format", choices=("text", "json", "md", "html", "sarif", "explain-json"),
                   default="text")
    g.add_argument("--out", default=None)
    g.add_argument("--evidence", type=int, default=4)
    g.add_argument("--dry-run", action="store_true")
    g.add_argument("--strict", action="store_true")
    g.add_argument("--method", choices=("auto", "tarball", "git"), default="auto")
    g.set_defaults(func=cmd_github)

    c = sub.add_parser("compare", help="compare local vs GitHub (or two remotes) with one catalog")
    c.add_argument("--left", default=None, help="optional left GitHub spec (default: local root)")
    c.add_argument("--right", required=True, help="right GitHub owner/repo")
    c.add_argument("--left-ref", default=None)
    c.add_argument("--right-ref", default=None)
    c.add_argument("--format", choices=("text", "json"), default="text")
    c.set_defaults(func=cmd_compare)

    u = sub.add_parser("update", help="check GitHub for newer release (does not auto-install)")
    u.add_argument("--format", choices=("text", "json"), default="text")
    u.set_defaults(func=cmd_update)

    b = sub.add_parser("batch", help="rank many GitHub repos / paths with one catalog")
    b.add_argument("repos", nargs="*", help="owner/repo specs")
    b.add_argument("--file", default=None, help="text file with one target per line")
    b.add_argument("--format", choices=("text", "json"), default="text")
    b.set_defaults(func=cmd_batch)

    s = sub.add_parser("mcp", help="MCP stdio server (3 tools) or --selftest")
    s.add_argument("--selftest", action="store_true", help="in-process MCP smoke test")
    s.set_defaults(func=cmd_mcp)

    s = sub.add_parser("selftest", help="run unit tests")
    s.set_defaults(func=cmd_selftest)
    return p


def cmd_mcp(args: argparse.Namespace) -> int:
    from .mcp_server import main as mcp_main

    argv = ["--selftest"] if getattr(args, "selftest", False) else []
    return int(mcp_main(argv))


def cmd_selftest(args: argparse.Namespace) -> int:
    import unittest
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    suite = unittest.defaultTestLoader.discover(
        os.path.join(here, "tests"), pattern="test_*.py", top_level_dir=here,
    )
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    try:
        return int(args.func(args))
    except ForkError as exc:
        print(f"forkcast error: {exc}", file=sys.stderr)
        return 2
    except RemoteError as exc:
        print(f"remote error: {exc}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
