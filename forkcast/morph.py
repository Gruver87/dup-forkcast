"""Repository morphometry: paths, imports, symbols — the body that futures are scored against."""
from __future__ import annotations

import ast
import hashlib
import os
import re
from dataclasses import dataclass, field
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

TEXT_EXT = {".py", ".pyi", ".js", ".ts", ".tsx", ".go", ".rs", ".java", ".md", ".toml", ".json"}
IGNORE_DIRS = {".git", ".forkcast", "__pycache__", ".venv", "venv", "node_modules",
               "dist", "build", ".mypy_cache", ".pytest_cache", "*.egg-info",
               "dup_forkcast.egg-info"}
MAX_BYTES = 1_500_000
_GLOB_CACHE: Dict[str, re.Pattern[str]] = {}


def normalize(path: str) -> str:
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def _translate(pattern: str) -> str:
    out: List[str] = []
    i, n = 0, len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "*":
            if pattern[i:i + 2] == "**":
                i += 2
                if pattern[i:i + 1] == "/":
                    out.append("(?:.*/)?")
                    i += 1
                else:
                    out.append(".*")
            else:
                out.append("[^/]*")
                i += 1
        elif ch == "?":
            out.append("[^/]")
            i += 1
        else:
            out.append(re.escape(ch))
            i += 1
    return "".join(out)


def compile_glob(pattern: str) -> re.Pattern[str]:
    pat = normalize(pattern)
    cached = _GLOB_CACHE.get(pat)
    if cached is None:
        cached = re.compile(_translate(pat), re.DOTALL)
        _GLOB_CACHE[pat] = cached
    return cached


def match(path: str, pattern: str) -> bool:
    p = normalize(path)
    pat = normalize(pattern)
    if compile_glob(pat).fullmatch(p):
        return True
    if not any(c in pat for c in "*?["):
        return p == pat or p.startswith(pat.rstrip("/") + "/")
    return False


def match_any(path: str, patterns: Sequence[str]) -> bool:
    return any(match(path, p) for p in patterns)


@dataclass
class ImportEdge:
    src: str
    dst: str
    lineno: int
    module: str


@dataclass
class Morph:
    root: str
    paths: Set[str] = field(default_factory=set)
    files: Dict[str, str] = field(default_factory=dict)  # path -> text
    symbols: Set[str] = field(default_factory=set)
    edges: List[ImportEdge] = field(default_factory=list)
    modules: Dict[str, str] = field(default_factory=dict)
    frozen_sha: str = ""
    engine: str = "python"  # python | rust | freeze

    def sha(self) -> str:
        if self.frozen_sha:
            return self.frozen_sha
        h = hashlib.sha1()
        for p in sorted(self.paths):
            h.update(p.encode())
            h.update(b"\0")
            h.update(hashlib.sha1(self.files.get(p, "").encode("utf-8", "replace")).digest())
        return h.hexdigest()[:16]

    def stats(self) -> Dict[str, int]:
        return {
            "files": len(self.paths),
            "symbols": len(self.symbols),
            "edges": len(self.edges),
            "loc": sum(text.count("\n") + 1 for text in self.files.values() if text),
        }

    def to_freeze(self, with_texts: bool = False) -> Dict[str, Any]:
        payload: Dict[str, Any] = {
            "format": "forkcast-morph/1",
            "root": self.root,
            "sha": self.sha(),
            "stats": self.stats(),
            "paths": sorted(self.paths),
            "symbols": sorted(self.symbols),
            "modules": dict(sorted(self.modules.items())),
            "edges": [
                {"src": e.src, "dst": e.dst, "lineno": e.lineno, "module": e.module}
                for e in sorted(self.edges, key=lambda x: (x.src, x.dst, x.lineno))
            ],
            "with_texts": bool(with_texts),
        }
        if with_texts:
            payload["files"] = {p: self.files[p] for p in sorted(self.files)}
        return payload

    @classmethod
    def from_freeze(cls, payload: Dict[str, Any], texts: Optional[Dict[str, str]] = None) -> "Morph":
        morph = cls(root=str(payload.get("root") or ""))
        morph.paths = set(payload.get("paths") or [])
        morph.symbols = set(payload.get("symbols") or [])
        morph.modules = dict(payload.get("modules") or {})
        morph.files = dict(payload.get("files") or texts or {})
        morph.frozen_sha = str(payload.get("sha") or "")
        morph.engine = "freeze"
        for raw in payload.get("edges") or []:
            morph.edges.append(ImportEdge(
                str(raw.get("src") or ""), str(raw.get("dst") or ""),
                int(raw.get("lineno") or 0), str(raw.get("module") or ""),
            ))
        return morph


def _module_name(rel: str) -> str:
    body = rel[:-3] if rel.endswith(".py") else rel
    if body.endswith("/__init__"):
        body = body[: -len("/__init__")]
    if body == "__init__":
        return ""
    return body.replace("/", ".")


def _walk_symbols(tree: ast.AST) -> List[str]:
    names: List[str] = []
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.append(node.name)
    return names


def _imports(tree: ast.Module, module: str) -> List[Tuple[str, int]]:
    """Resolve absolute and relative imports to dotted module candidates."""
    pkg_parts = module.split(".")[:-1] if module else []
    out: List[Tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.append((alias.name, node.lineno))
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                up = node.level - 1
                if up > len(pkg_parts):
                    base_parts: List[str] = []
                else:
                    base_parts = pkg_parts[: len(pkg_parts) - up]
                base = ".".join(base_parts)
            else:
                base = ""
            full = ".".join(x for x in (base, node.module or "") if x)
            if full:
                out.append((full, node.lineno))
            elif node.names:
                # from . import name  -> package itself + child
                for alias in node.names:
                    if alias.name == "*":
                        continue
                    cand = ".".join(x for x in (base, alias.name) if x)
                    if cand:
                        out.append((cand, node.lineno))
    return out


def _enrich_ast(morph: Morph) -> None:
    """Python AST pass: symbols + unresolved import edges (then resolve)."""
    for rel, text in morph.files.items():
        ext = os.path.splitext(rel)[1].lower()
        if ext not in (".py", ".pyi"):
            continue
        mod = _module_name(rel)
        if mod:
            morph.modules[mod] = rel
        try:
            tree = ast.parse(text, filename=rel)
        except SyntaxError:
            continue
        for sym in _walk_symbols(tree):
            morph.symbols.add(sym)
            morph.symbols.add(f"{rel}::{sym}")
        for mod_name, lineno in _imports(tree, mod):
            morph.edges.append(ImportEdge(rel, "", lineno, mod_name))

    resolved: List[ImportEdge] = []
    for edge in morph.edges:
        hit = morph.modules.get(edge.module)
        if not hit:
            parts = edge.module.split(".")
            for i in range(len(parts), 0, -1):
                hit = morph.modules.get(".".join(parts[:i]))
                if hit:
                    break
        if hit and hit != edge.src:
            resolved.append(ImportEdge(edge.src, hit, edge.lineno, edge.module))
    morph.edges = resolved


def _scan_python(root: str, ignore_dirs: Set[str]) -> Morph:
    morph = Morph(root=root, engine="python")
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(
            d for d in dirnames if d not in ignore_dirs and not d.endswith(".egg-info")
        )
        for name in sorted(filenames):
            ext = os.path.splitext(name)[1].lower()
            if ext not in TEXT_EXT:
                continue
            full = os.path.join(dirpath, name)
            rel = normalize(os.path.relpath(full, root))
            try:
                if os.path.getsize(full) > MAX_BYTES:
                    continue
                with open(full, "r", encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
            except OSError:
                continue
            if "\x00" in text:
                continue
            morph.paths.add(rel)
            morph.files[rel] = text
    _enrich_ast(morph)
    return morph


def filter_paths(morph: Morph, exclude_globs: Optional[Sequence[str]] = None) -> Morph:
    """Drop paths matching exclude globs (post-scan). Mutates a shallow copy view."""
    if not exclude_globs:
        return morph
    keep = {p for p in morph.paths if not match_any(p, exclude_globs)}
    if keep == morph.paths:
        return morph
    view = Morph(root=morph.root, engine=morph.engine, frozen_sha="")
    view.paths = keep
    view.files = {p: morph.files[p] for p in keep if p in morph.files}
    view.modules = {m: p for m, p in morph.modules.items() if p in keep}
    view.edges = [e for e in morph.edges if e.src in keep]
    view.symbols = set(morph.symbols)  # best-effort; path clauses already filtered
    return view


def scan(root: str, ignore: Optional[Iterable[str]] = None,
         exclude_globs: Optional[Sequence[str]] = None) -> Morph:
    root = os.path.abspath(root)
    ignore_dirs = set(IGNORE_DIRS)
    if ignore:
        # bare names go to walk skip; globs handled via exclude_globs
        for item in ignore:
            s = str(item).strip().replace("\\", "/")
            if "/" not in s.rstrip("/") and "*" not in s and "?" not in s:
                ignore_dirs.add(s)
            elif s.endswith("/**") and "/" not in s[:-3] and "*" not in s[:-3]:
                ignore_dirs.add(s[:-3])

    from . import accel

    native = accel.scan_tree(root, ignore=sorted(ignore_dirs), max_bytes=MAX_BYTES, with_texts=True)
    if native and native.get("files") is not None:
        morph = Morph(root=root, engine="rust")
        morph.paths = set(native.get("paths") or [])
        morph.files = dict(native.get("files") or {})
        _enrich_ast(morph)
    else:
        morph = _scan_python(root, ignore_dirs)
    return filter_paths(morph, exclude_globs)


def paths_matching(morph: Morph, patterns: Sequence[str]) -> List[str]:
    from . import accel

    native = accel.paths_matching(sorted(morph.paths), list(patterns))
    if native is not None:
        return native
    return sorted(p for p in morph.paths if match_any(p, patterns))


def any_path_matches(morph: Morph, patterns: Sequence[str]) -> bool:
    return bool(paths_matching(morph, patterns))


def scope_is_all(scope: Optional[Sequence[str]]) -> bool:
    if not scope:
        return True
    return any(s in ("**", "*", "**/*") for s in scope)


def scope_morph(morph: Morph, scope: Optional[Sequence[str]]) -> Morph:
    """Return a morph view limited to paths matching scope globs (default: all)."""
    if scope_is_all(scope):
        return morph
    assert scope is not None
    keep = {p for p in morph.paths if match_any(p, scope)}
    if keep == morph.paths:
        return morph
    view = Morph(root=morph.root, engine=morph.engine, frozen_sha=morph.frozen_sha)
    view.paths = keep
    view.files = {p: morph.files[p] for p in keep if p in morph.files}
    view.modules = {m: p for m, p in morph.modules.items() if p in keep}
    view.edges = [e for e in morph.edges if e.src in keep]
    # Re-derive symbols from kept files only via AST would be expensive;
    # keep symbols that appear in kept file texts (best-effort) plus full set
    # filtered by presence in kept paths' content is approximate — use full
    # symbol table but path/edge/text clauses already scoped. Prefer symbols
    # still checked against full morph unless we rebuild; rebuild lightly:
    view.symbols = set()
    for p, text in view.files.items():
        if not p.endswith((".py", ".pyi")) or not text:
            continue
        try:
            tree = ast.parse(text)
        except SyntaxError:
            continue
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                view.symbols.add(node.name)
            elif isinstance(node, ast.Assign):
                for t in node.targets:
                    if isinstance(t, ast.Name):
                        view.symbols.add(t.id)
    return view


def edges_matching(morph: Morph, frm: Sequence[str], to: Sequence[str]) -> List[ImportEdge]:
    return [e for e in morph.edges if match_any(e.src, frm) and match_any(e.dst, to)]


def text_hits(morph: Morph, scope: Sequence[str], pattern: str) -> List[Tuple[str, int]]:
    """Return (path, lineno) for regex matches within scoped files."""
    from . import accel

    native = accel.text_search(morph.files, list(scope), pattern, 50)
    if native is not None:
        return native
    rx = re.compile(pattern, re.MULTILINE)
    hits: List[Tuple[str, int]] = []
    for path in paths_matching(morph, scope):
        text = morph.files.get(path)
        if text is None:
            continue
        for m in rx.finditer(text):
            lineno = text.count("\n", 0, m.start()) + 1
            hits.append((path, lineno))
            if len(hits) >= 50:
                return hits
    return hits


def has_symbol(morph: Morph, name: str) -> bool:
    if name in morph.symbols:
        return True
    suffix = "::" + name
    return any(s == name or s.endswith(suffix) for s in morph.symbols)
