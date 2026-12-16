"""Repository morphometry: paths, imports, symbols — the body that futures are scored against."""
from __future__ import annotations

import ast
import hashlib
import os
import re
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Sequence, Set, Tuple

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

    def sha(self) -> str:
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
    pkg = module.rpartition(".")[0] if module else ""
    out: List[Tuple[str, int]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                out.append((alias.name, node.lineno))
        elif isinstance(node, ast.ImportFrom):
            base = pkg
            if node.level:
                parts = base.split(".") if base else []
                up = node.level - 1
                if up:
                    parts = parts[:-up] if up <= len(parts) else []
                base = ".".join(parts)
            full = ".".join(x for x in (base, node.module or "") if x)
            out.append((full, node.lineno))
    return out


def scan(root: str, ignore: Optional[Iterable[str]] = None) -> Morph:
    root = os.path.abspath(root)
    ignore_dirs = set(IGNORE_DIRS)
    if ignore:
        ignore_dirs.update(ignore)
    morph = Morph(root=root)

    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in ignore_dirs and not d.endswith(".egg-info"))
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
            if ext in (".py", ".pyi"):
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
                    # resolve later
                    morph.edges.append(ImportEdge(rel, "", lineno, mod_name))

    # resolve edges
    resolved: List[ImportEdge] = []
    for edge in morph.edges:
        hit = morph.modules.get(edge.module)
        if not hit:
            # try parent packages
            parts = edge.module.split(".")
            for i in range(len(parts), 0, -1):
                hit = morph.modules.get(".".join(parts[:i]))
                if hit:
                    break
        if hit and hit != edge.src:
            resolved.append(ImportEdge(edge.src, hit, edge.lineno, edge.module))
    morph.edges = resolved
    return morph


def paths_matching(morph: Morph, patterns: Sequence[str]) -> List[str]:
    return sorted(p for p in morph.paths if match_any(p, patterns))


def any_path_matches(morph: Morph, patterns: Sequence[str]) -> bool:
    return any(match_any(p, patterns) for p in morph.paths)


def edges_matching(morph: Morph, frm: Sequence[str], to: Sequence[str]) -> List[ImportEdge]:
    return [e for e in morph.edges if match_any(e.src, frm) and match_any(e.dst, to)]
