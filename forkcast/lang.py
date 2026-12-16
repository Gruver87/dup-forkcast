"""Forkcast language (.forkcast): competing design futures as first-class artifacts.

Example:

    catalog "payments-futures"

    fork edge_cache {
        horizon: "2027-06-01"
        weight: 1.2
        claim: "Edge cache replaces legacy sessions"
        require_present: ["src/cache/edge.py"]
        require_absent: ["src/legacy/sessions/**"]
        forbid_edge: { from: "src/api/**", to: "src/db/**" }
        prefer_symbol: ["EdgeCache", "CachePolicy"]
        avoid_symbol: ["LegacySession"]
        realize_at: 75
    }
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple


class ForkError(Exception):
    def __init__(self, message: str, line: int = 0, path: str = "<forkcast>"):
        self.message = message
        self.line = line
        self.path = path
        super().__init__(f"{path}:{line}: {message}")


@dataclass
class Token:
    kind: str
    value: str
    line: int


_TOKEN = re.compile(
    r"""
      (?P<ws>\s+)
    | (?P<comment>(?:\#|//)[^\n]*)
    | (?P<string>"(?:[^"\\\n]|\\.)*")
    | (?P<number>-?\d+(?:\.\d+)?)
    | (?P<ident>[A-Za-z_][A-Za-z0-9_.\-]*)
    | (?P<punct>[{}\[\],:=])
    """,
    re.VERBOSE,
)


def tokenize(src: str, path: str = "<forkcast>") -> List[Token]:
    tokens: List[Token] = []
    pos, line, n = 0, 1, len(src)
    while pos < n:
        m = _TOKEN.match(src, pos)
        if not m:
            raise ForkError(f"unexpected character {src[pos]!r}", line, path)
        kind = m.lastgroup or ""
        text = m.group()
        if kind not in ("ws", "comment"):
            tokens.append(Token(kind, text, line))
        line += text.count("\n")
        pos = m.end()
    tokens.append(Token("eof", "", line))
    return tokens


def _unescape(raw: str) -> str:
    body = raw[1:-1]
    out, i = [], 0
    while i < len(body):
        if body[i] == "\\" and i + 1 < len(body):
            nxt = body[i + 1]
            out.append({"n": "\n", "t": "\t", "r": "\r", '"': '"', "\\": "\\"}.get(nxt, nxt))
            i += 2
        else:
            out.append(body[i])
            i += 1
    return "".join(out)


@dataclass
class EdgeRule:
    frm: List[str]
    to: List[str]


@dataclass
class TextRule:
    scope: List[str]
    pattern: str


@dataclass
class CountRule:
    pattern: str
    count: int


KNOWN_FORK_KEYS = frozenset({
    "horizon", "weight", "claim", "owner", "scope",
    "require_present", "require_absent", "prefer_path",
    "forbid_edge", "require_edge", "prefer_symbol", "avoid_symbol",
    "text_absent", "text_present", "min_matches", "max_matches",
    "realize_at",
})

CATALOG_VERSION_CURRENT = 1


@dataclass
class Fork:
    id: str
    line: int = 0
    horizon: str = ""
    weight: float = 1.0
    claim: str = ""
    owner: str = ""
    scope: List[str] = field(default_factory=list)  # empty / ** = whole tree
    require_present: List[str] = field(default_factory=list)
    require_absent: List[str] = field(default_factory=list)
    prefer_path: List[str] = field(default_factory=list)
    forbid_edge: List[EdgeRule] = field(default_factory=list)
    require_edge: List[EdgeRule] = field(default_factory=list)
    prefer_symbol: List[str] = field(default_factory=list)
    avoid_symbol: List[str] = field(default_factory=list)
    text_absent: List[TextRule] = field(default_factory=list)
    text_present: List[TextRule] = field(default_factory=list)
    min_matches: List[CountRule] = field(default_factory=list)
    max_matches: List[CountRule] = field(default_factory=list)
    realize_at: float = 80.0

    def to_dict(self) -> Dict[str, Any]:
        return {
            "id": self.id, "horizon": self.horizon, "weight": self.weight,
            "claim": self.claim, "owner": self.owner, "scope": list(self.scope),
            "require_present": self.require_present,
            "require_absent": self.require_absent,
            "prefer_path": self.prefer_path,
            "forbid_edge": [{"from": e.frm, "to": e.to} for e in self.forbid_edge],
            "require_edge": [{"from": e.frm, "to": e.to} for e in self.require_edge],
            "prefer_symbol": self.prefer_symbol,
            "avoid_symbol": self.avoid_symbol,
            "text_absent": [{"scope": t.scope, "pattern": t.pattern} for t in self.text_absent],
            "text_present": [{"scope": t.scope, "pattern": t.pattern} for t in self.text_present],
            "min_matches": [{"pattern": c.pattern, "count": c.count} for c in self.min_matches],
            "max_matches": [{"pattern": c.pattern, "count": c.count} for c in self.max_matches],
            "realize_at": self.realize_at,
        }


@dataclass
class Catalog:
    name: str = "unnamed"
    path: str = "<forkcast>"
    catalog_version: int = CATALOG_VERSION_CURRENT
    forks: List[Fork] = field(default_factory=list)
    settings: Dict[str, Any] = field(default_factory=dict)
    sources: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)

    def fork(self, fid: str) -> Optional[Fork]:
        for f in self.forks:
            if f.id == fid:
                return f
        return None

    def setting(self, key: str, default: Any = None) -> Any:
        return self.settings.get(key, default)

    def merge(self, other: "Catalog") -> None:
        if other.name and (not self.name or self.name == "unnamed"):
            self.name = other.name
        if other.catalog_version:
            self.catalog_version = max(self.catalog_version, other.catalog_version)
        for key, val in other.settings.items():
            self.settings[key] = val
        seen = {f.id for f in self.forks}
        for f in other.forks:
            if f.id in seen:
                raise ForkError(f"duplicate fork '{f.id}' across catalog files", f.line, other.path)
            self.forks.append(f)
            seen.add(f.id)
        self.sources.extend(other.sources or ([other.path] if other.path else []))
        self.warnings.extend(other.warnings)


class _Parser:
    def __init__(self, tokens: List[Token], path: str):
        self.toks = tokens
        self.i = 0
        self.path = path

    def peek(self) -> Token:
        return self.toks[self.i]

    def next(self) -> Token:
        tok = self.toks[self.i]
        self.i += 1
        return tok

    def error(self, msg: str, tok: Optional[Token] = None) -> ForkError:
        tok = tok or self.peek()
        return ForkError(msg, tok.line, self.path)

    def expect(self, kind: str, value: Optional[str] = None) -> Token:
        tok = self.peek()
        if tok.kind != kind or (value is not None and tok.value != value):
            raise self.error(f"expected {value or kind!r}, got {tok.value!r}")
        return self.next()

    def accept(self, kind: str, value: Optional[str] = None) -> Optional[Token]:
        tok = self.peek()
        if tok.kind == kind and (value is None or tok.value == value):
            return self.next()
        return None

    def name(self) -> str:
        tok = self.peek()
        if tok.kind in ("ident", "string"):
            self.next()
            return _unescape(tok.value) if tok.kind == "string" else tok.value
        raise self.error("expected identifier")

    def value(self) -> Any:
        tok = self.next()
        if tok.kind == "string":
            return _unescape(tok.value)
        if tok.kind == "number":
            return float(tok.value) if "." in tok.value else int(tok.value)
        if tok.kind == "ident":
            if tok.value in ("true", "false"):
                return tok.value == "true"
            return tok.value
        if tok.kind == "punct" and tok.value == "[":
            items: List[Any] = []
            while not self.accept("punct", "]"):
                items.append(self.value())
                if not self.accept("punct", ","):
                    self.expect("punct", "]")
                    break
            return items
        if tok.kind == "punct" and tok.value == "{":
            obj: Dict[str, Any] = {}
            while not self.accept("punct", "}"):
                key = self.name()
                if not (self.accept("punct", ":") or self.accept("punct", "=")):
                    raise self.error(f"expected ':' after '{key}'")
                obj[key] = self.value()
                self.accept("punct", ",")
            return obj
        raise self.error(f"unexpected value {tok.value!r}", tok)

    def body(self) -> Dict[str, Any]:
        self.expect("punct", "{")
        out: Dict[str, Any] = {}
        while not self.accept("punct", "}"):
            if self.peek().kind == "eof":
                raise self.error("unterminated block")
            key = self.name()
            if not (self.accept("punct", ":") or self.accept("punct", "=")):
                raise self.error(f"expected ':' after '{key}'")
            repeatable = {
                "forbid_edge", "require_edge", "text_absent", "text_present",
                "min_matches", "max_matches",
            }
            if key in out and key not in repeatable:
                raise self.error(f"duplicate key '{key}'")
            val = self.value()
            if key in repeatable:
                out.setdefault(key, [])
                out[key].append(val)
            else:
                out[key] = val
            self.accept("punct", ",")
        return out


def _as_str_list(value: Any) -> List[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [str(x) for x in value]
    raise ForkError(f"expected string list, got {value!r}")


def _edge_rule(raw: Any, label: str = "edge") -> EdgeRule:
    if not isinstance(raw, dict):
        raise ForkError(f"{label} must be {{ from: [...], to: [...] }}")
    frm = raw.get("from") or raw.get("frm")
    to = raw.get("to")
    if frm is None or to is None:
        raise ForkError(f"{label} needs 'from' and 'to'")
    return EdgeRule(_as_str_list(frm), _as_str_list(to))


def _text_rule(raw: Any, label: str = "text") -> TextRule:
    if not isinstance(raw, dict):
        raise ForkError(f"{label} must be {{ scope: [...], pattern: \"...\" }}")
    scope = raw.get("scope")
    pattern = raw.get("pattern")
    if scope is None or not isinstance(pattern, str) or not pattern:
        raise ForkError(f"{label} needs scope and pattern string")
    try:
        re.compile(pattern)
    except re.error as exc:
        raise ForkError(f"{label} invalid regex: {exc}")
    return TextRule(_as_str_list(scope), pattern)


def _count_rule(raw: Any, label: str = "count") -> CountRule:
    if not isinstance(raw, dict):
        raise ForkError(f"{label} must be {{ pattern: \"...\", count: N }}")
    pattern = raw.get("pattern")
    count = raw.get("count")
    if not isinstance(pattern, str) or not pattern:
        raise ForkError(f"{label} needs pattern string")
    if isinstance(count, float) and count.is_integer():
        count = int(count)
    if not isinstance(count, int) or count < 0:
        raise ForkError(f"{label} count must be a non-negative integer")
    return CountRule(pattern, count)


def _as_rule_list(raw: Any) -> List[Any]:
    if raw is None:
        return []
    if isinstance(raw, list):
        return raw
    return [raw]


def parse(src: str, path: str = "<forkcast>") -> Catalog:
    parser = _Parser(tokenize(src, path), path)
    cat = Catalog(path=path)
    seen = set()
    while parser.peek().kind != "eof":
        tok = parser.next()
        if tok.kind != "ident":
            raise parser.error(f"expected statement, got {tok.value!r}", tok)
        if tok.value == "catalog":
            cat.name = parser.name()
        elif tok.value == "catalog_version":
            if parser.accept("punct", ":") or parser.accept("punct", "="):
                pass
            ver = parser.value()
            if isinstance(ver, float) and ver.is_integer():
                ver = int(ver)
            if not isinstance(ver, int) or ver < 1:
                raise ForkError("catalog_version must be a positive integer", tok.line, path)
            if ver > CATALOG_VERSION_CURRENT:
                cat.warnings.append(
                    f"{path}:{tok.line}: catalog_version {ver} newer than parser "
                    f"{CATALOG_VERSION_CURRENT} — unknown features may be ignored"
                )
            cat.catalog_version = ver
        elif tok.value == "setting":
            key = parser.name()
            if not parser.accept("punct", "="):
                pass
            cat.settings[key] = parser.value()
            if key == "catalog_version":
                ver = cat.settings[key]
                if isinstance(ver, float) and float(ver).is_integer():
                    ver = int(ver)
                if isinstance(ver, int) and ver >= 1:
                    cat.catalog_version = ver
        elif tok.value == "fork":
            fid = parser.name()
            if fid in seen:
                raise ForkError(f"duplicate fork '{fid}'", tok.line, path)
            seen.add(fid)
            opts = parser.body()
            forbid = [_edge_rule(e, "forbid_edge") for e in _as_rule_list(opts.pop("forbid_edge", []))]
            require_e = [_edge_rule(e, "require_edge") for e in _as_rule_list(opts.pop("require_edge", []))]
            t_abs = [_text_rule(e, "text_absent") for e in _as_rule_list(opts.pop("text_absent", []))]
            t_pre = [_text_rule(e, "text_present") for e in _as_rule_list(opts.pop("text_present", []))]
            mins = [_count_rule(e, "min_matches") for e in _as_rule_list(opts.pop("min_matches", []))]
            maxs = [_count_rule(e, "max_matches") for e in _as_rule_list(opts.pop("max_matches", []))]
            weight = opts.pop("weight", 1.0)
            realize = opts.pop("realize_at", 80)
            scope = _as_str_list(opts.pop("scope", []))
            fork = Fork(
                id=fid,
                line=tok.line,
                horizon=str(opts.pop("horizon", "")),
                weight=float(weight),
                claim=str(opts.pop("claim", "")),
                owner=str(opts.pop("owner", "")),
                scope=scope,
                require_present=_as_str_list(opts.pop("require_present", [])),
                require_absent=_as_str_list(opts.pop("require_absent", [])),
                prefer_path=_as_str_list(opts.pop("prefer_path", [])),
                forbid_edge=forbid,
                require_edge=require_e,
                prefer_symbol=_as_str_list(opts.pop("prefer_symbol", [])),
                avoid_symbol=_as_str_list(opts.pop("avoid_symbol", [])),
                text_absent=t_abs,
                text_present=t_pre,
                min_matches=mins,
                max_matches=maxs,
                realize_at=float(realize),
            )
            if opts:
                raise ForkError(f"unknown keys in fork '{fid}': {sorted(opts)}", tok.line, path)
            cat.forks.append(fork)
        else:
            raise parser.error(f"unknown statement '{tok.value}'", tok)
    cat.sources = [path]
    return cat


def load(path: str) -> Catalog:
    with open(path, "r", encoding="utf-8") as fh:
        return parse(fh.read(), path)


def _load_dir(dirpath: str) -> Catalog:
    import os
    files = sorted(
        os.path.join(dirpath, name)
        for name in os.listdir(dirpath)
        if name.endswith(".forkcast") and os.path.isfile(os.path.join(dirpath, name))
    )
    if not files:
        raise ForkError(f"no .forkcast files in {dirpath}")
    cat = Catalog(path=dirpath, sources=[])
    for path in files:
        cat.merge(load(path))
    if not cat.name or cat.name == "unnamed":
        cat.name = os.path.basename(dirpath.rstrip("\\/")) or "catalog"
    return cat


def load_catalog(root: str, catalog: Optional[str] = None) -> Tuple[Catalog, str]:
    """Locate and load a catalog file or directory of *.forkcast. Returns (catalog, path)."""
    import os
    candidates: List[str] = []
    if catalog:
        candidates.append(catalog if os.path.isabs(catalog) else os.path.join(root, catalog))
    else:
        for name in ("forks.forkcast", "catalog.forkcast", "forkcast.forkcast",
                     "forks", os.path.join(".forkcast", "catalog.forkcast"),
                     os.path.join(".forkcast", "forks")):
            candidates.append(os.path.join(root, name))
    for path in candidates:
        if os.path.isdir(path):
            return _load_dir(path), path
        if os.path.isfile(path):
            return load(path), path
    raise ForkError("no catalog found — run `forkcast init`")


def validate_catalog(cat: Catalog, *, strict: bool = False) -> Dict[str, Any]:
    """Type-check + semantic warnings. strict=True promotes warnings to errors."""
    errors: List[str] = []
    warnings: List[str] = list(cat.warnings)
    codes: List[str] = []
    if cat.catalog_version > CATALOG_VERSION_CURRENT:
        warnings.append(
            f"catalog_version {cat.catalog_version} > parser {CATALOG_VERSION_CURRENT}"
        )
        codes.append("W_CATALOG_VERSION_NEWER")
    if not cat.forks:
        errors.append("catalog has no forks")
        codes.append("E_NO_FORKS")
    seen_ids = set()
    for fork in cat.forks:
        if not fork.id:
            errors.append("fork with empty id")
            codes.append("E_EMPTY_ID")
        elif fork.id in seen_ids:
            errors.append(f"duplicate fork id '{fork.id}'")
            codes.append("E_DUP_FORK")
        seen_ids.add(fork.id)
        if fork.weight < 0:
            errors.append(f"fork '{fork.id}': weight must be >= 0")
            codes.append("E_WEIGHT")
        if fork.weight == 0:
            warnings.append(f"fork '{fork.id}': zero weight (never ranks)")
            codes.append("W_ZERO_WEIGHT")
        if fork.realize_at < 0 or fork.realize_at > 100:
            errors.append(f"fork '{fork.id}': realize_at must be 0..100")
            codes.append("E_REALIZE")
        if fork.horizon:
            if not re.match(r"^\d{4}-\d{2}-\d{2}$", fork.horizon):
                errors.append(f"fork '{fork.id}': horizon must be YYYY-MM-DD")
                codes.append("E_HORIZON")
        clause_n = (
            len(fork.require_present) + len(fork.require_absent) + len(fork.prefer_path)
            + len(fork.forbid_edge) + len(fork.require_edge)
            + len(fork.prefer_symbol) + len(fork.avoid_symbol)
            + len(fork.text_absent) + len(fork.text_present)
            + len(fork.min_matches) + len(fork.max_matches)
        )
        if clause_n == 0:
            warnings.append(f"fork '{fork.id}': no scorable clauses")
            codes.append("W_EMPTY_CLAUSES")
        if not fork.claim:
            warnings.append(f"fork '{fork.id}': missing claim")
            codes.append("W_NO_CLAIM")
        for rule in fork.text_absent + fork.text_present:
            try:
                re.compile(rule.pattern)
            except re.error as exc:
                errors.append(f"fork '{fork.id}': bad regex {rule.pattern!r}: {exc}")
                codes.append("E_REGEX")
        for edge in fork.forbid_edge + fork.require_edge:
            if not edge.frm or not edge.to:
                errors.append(f"fork '{fork.id}': edge needs non-empty from/to")
                codes.append("E_EDGE")
    # overlapping scopes among forks (soft)
    scoped = [(f.id, tuple(f.scope or ["**"])) for f in cat.forks if f.scope]
    if len(scoped) >= 2:
        for i, (a, sa) in enumerate(scoped):
            for b, sb in scoped[i + 1:]:
                if sa == sb:
                    warnings.append(
                        f"forks '{a}' and '{b}' share identical scope {list(sa)} "
                        "(attribution may look ambiguous)"
                    )
                    codes.append("W_SCOPE_OVERLAP")
    if strict and warnings:
        errors.extend(f"[strict] {w}" for w in warnings)
    return {
        "ok": not errors,
        "catalog": cat.name,
        "catalog_version": cat.catalog_version,
        "parser_version": CATALOG_VERSION_CURRENT,
        "forks": len(cat.forks),
        "errors": errors,
        "warnings": warnings,
        "codes": sorted(set(codes)),
        "sources": list(cat.sources),
        "strict": strict,
        "note": "Validate checks catalog shape/semantics — not audit PASS.",
    }
