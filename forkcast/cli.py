"""CLI: python -m forkcast <command>"""
from __future__ import annotations

import argparse
import json
import os
import sys
from typing import Optional, Sequence

from . import __version__
from .drift import drift, format_drift
from .engine import run_score, today_iso
from .lang import ForkError, load_catalog, parse
from . import accel
from .morph import Morph, scan
from .report import as_json, html_report, markdown, sarif, terminal
from .seal import seal_payload, verify_seal


def _seal_path(root: str) -> str:
    return os.path.join(root, ".forkcast", "seal.json")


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
    root = os.path.abspath(args.root)
    morph = None
    if args.freeze:
        fpath = args.freeze if os.path.isabs(args.freeze) else os.path.join(root, args.freeze)
        with open(fpath, "r", encoding="utf-8") as fh:
            morph = Morph.from_freeze(json.load(fh))
    result = run_score(root, catalog=args.catalog, today=args.today, morph=morph)
    seal = seal_payload(result)
    if not args.dry_run:
        os.makedirs(os.path.join(root, ".forkcast"), exist_ok=True)
        with open(_seal_path(root), "w", encoding="utf-8") as fh:
            fh.write(as_json(seal) + "\n")
        _archive_seal(root, seal)

    if args.format == "json":
        payload = dict(result)
        payload["seal"] = seal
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
    # Normalize seal shape to look like a result for drift()
    if "forks" in previous and previous.get("format", "").startswith("forkcast-seal"):
        pass
    d = drift(current, previous)
    if args.format == "json":
        print(as_json(d))
    else:
        print(format_drift(d))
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
          f"leader={payload.get('leader')}  day={payload.get('day')}")
    return 0 if ok else 1


def cmd_explain(args: argparse.Namespace) -> int:
    text = """Forkcast scores competing design futures against repository morphometry.

Clauses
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
  setting ignore = ["examples", "tests"]
  setting contested_at = 5
  A `forks/` directory of *.forkcast files merges into one catalog.

Commands: init | add | rank | freeze | bench | drift | history | doctor | pack |
          watch | serve | show | verify | explain | selftest

Optional Rust accel: .\\scripts\\build_native.ps1
Python fallback always works without Rust.

Statuses: emerging | contending | fading | expired

Honesty: a high score means resemblance to a declared future, not PASS / audit.
"""
    print(text)
    return 0


def cmd_doctor(args: argparse.Namespace) -> int:
    from .doctor import doctor

    report = doctor(os.path.abspath(args.root), args.catalog)
    if args.format == "json":
        print(as_json(report))
    else:
        print(f"DOCTOR  root={report['root']}  version={report['version']}  "
              f"{'OK' if report['ok'] else 'ISSUES'}")
        for c in report["checks"]:
            mark = "ok" if c["ok"] else "!!"
            print(f"  [{mark}] {c['name']:<10} {c['detail']}")
        print(report.get("note") or "")
    return 0 if report["ok"] else 1


def cmd_pack(args: argparse.Namespace) -> int:
    from .pack import pack_bundle

    out = pack_bundle(os.path.abspath(args.root), args.out, catalog=args.catalog)
    print(f"packed {out}")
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
                freeze=None, strict=False,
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
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="forkcast",
        description="Forkcast — rank competing design futures by repository morphometry.",
    )
    p.add_argument("--version", action="version", version=f"forkcast {__version__}")
    p.add_argument("--root", default=".", help="project root")
    p.add_argument("--catalog", default=None, help="path to .forkcast catalog or directory")
    p.add_argument("--today", default=None, help="override date YYYY-MM-DD")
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
    s.add_argument("--format", choices=("text", "json", "md", "html", "sarif"), default="text")
    s.add_argument("--out", default=None)
    s.add_argument("--evidence", type=int, default=4)
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--freeze", default=None, help="score against a frozen morph snapshot")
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
    s.set_defaults(func=cmd_doctor)

    s = sub.add_parser("pack", help="zip catalog + seals into a bundle")
    s.add_argument("--out", default="forkcast-bundle.zip")
    s.set_defaults(func=cmd_pack)

    s = sub.add_parser("watch", help="re-rank on an interval")
    s.add_argument("--seconds", type=int, default=10)
    s.add_argument("--strict", action="store_true")
    s.set_defaults(func=cmd_watch)

    s = sub.add_parser("serve", help="open local dashboard + JSON API")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8766)
    s.set_defaults(func=cmd_serve)

    s = sub.add_parser("verify", help="verify a seal")
    s.add_argument("seal", nargs="?", default=".forkcast/seal.json")
    s.set_defaults(func=cmd_verify)

    s = sub.add_parser("explain", help="explain the format")
    s.set_defaults(func=cmd_explain)

    s = sub.add_parser("selftest", help="run unit tests")
    s.set_defaults(func=cmd_selftest)
    return p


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
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
